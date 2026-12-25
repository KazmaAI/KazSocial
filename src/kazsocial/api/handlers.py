"""One handler for each route that is built. Each asks a service, or a read with
its own right check (``api/reads.py``); no rule is decided here."""

from __future__ import annotations

import html
import inspect
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.api.common import shown, tag
from kazsocial.api.http import (
    CLEAR_COOKIE, ApiError, Request, Response, reply, session_cookie,
)
from kazsocial.api.reads import Reads
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.conversations.ports import DraftState, DraftVersion
from kazsocial.modules.governor.ports import DecisionKind, DecisionSurface, KillScope, RequestQuery
from kazsocial.modules.identity.ports import DeviceInfo, SecondFactor, SignInOutcome
from kazsocial.modules.security.ports import SecretValue, parse_secret_uri


@dataclass(frozen=True)
class Deps:
    """What the application is given. A part left None makes its routes answer 501."""

    #: ``https://host`` as browsers send it in ``Origin``.
    public_origin: str
    limiter: object
    sessions: object
    members: object
    #: ``(ctx, member_id, permission, workspace_id) -> bool``, the governor's answer.
    may: Callable[..., Awaitable[bool]]
    idempotency: object
    sign_in: object = None
    accounts: object = None
    member_service: object = None
    machine: object = None
    channel_service: object = None
    channel_store: object = None
    channel_links: object = None
    secrets: object = None
    notifications: object = None
    conversations: object = None
    #: Network id to the services that network declares: accounts, sign_in, records.
    network_services: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    session_service: object = None
    #: Connects a network account: sign-in with the network, or keys.
    account_connect: object = None
    #: ``open_answer()``: ready or not, in one word.
    health: object = None
    inbox: object = None
    metrics: object = None
    #: ``(ctx)``, may be a coroutine: look for new work now. None is fine.
    wake: Callable[..., object] | None = None
    knowledge_store: object = None
    collections: object = None
    ingest: object = None
    search: object = None
    answers: object = None
    tool_policies: object = None
    objects: object = None
    memory_store: object = None
    writer: object = None
    forget: object = None
    privacy_store: object = None
    subjects: object = None
    consent: object = None
    holds: object = None
    retention: object = None
    behaviour_store: object = None
    occasions: object = None
    #: The answer the agent would give, sent to nobody.
    trying: object = None
    behaviour: object = None
    stances: object = None
    audit: object = None
    model_store: object = None
    gateway: object = None
    moderation_store: object = None
    moderation_policies: object = None
    blocklists: object = None
    web_risk: object = None
    approval_policies: object = None
    governor: object = None
    policy_store: object = None
    timing: object = None
    engagement: object = None
    escalations: object = None
    crisis: object = None
    tenants: object = None
    tenant_store: object = None
    org: object = None
    org_store: object = None
    settings: object = None
    access: object = None
    role_store: object = None
    machine_access: object = None
    account_connect: object = None
    model_admin: object = None
    knowledge_admin: object = None
    subject_policies: object = None
    draft_moderation: object = None
    audience: object = None
    threads: object = None
    drafts: object = None
    flows: object = None
    metrics: object = None
    health: object = None
    alerts: object = None

    def __post_init__(self) -> None:
        # The composition hands the three desk services over together, under ``inbox``.
        if isinstance(self.inbox, Mapping):
            desk = self.inbox
            for name, key in (("inbox", "items"), ("threads", "threads"), ("drafts", "drafts"),
                              ("audience", "audience")):
                object.__setattr__(self, name, desk.get(key))
    approvals: object = None
    effects: object = None
    effect_journal: object = None
    flow_store: object = None
    agent_records: object = None
    agent_reasons: object = None
    kill_switch: object = None
    host: object = None
    #: ``(key, method, query, headers, body)``: a delivery signed for an app, or
    #: None when the key is not an app's.
    app_events: Callable[..., Awaitable[object]] | None = None
    #: Addresses of the proxies whose ``X-Forwarded-For`` is believed.
    trusted_proxies: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Handler:
    run: Callable[[Deps, Request], Awaitable[Response]]
    #: The resource's ETag, when changing it needs ``If-Match``.
    version: Callable[[Deps, Request], Awaitable[str]] | None = None
    secret_body: bool = False
    #: A larger body than usual, read only after the caller is known and allowed.
    body_limit: int = 0
    #: Rights the service behind the handler asks of ``ctx`` itself; those held are set.
    asks: tuple[str, ...] = ()
    #: ``If-Match`` names what was read; the service itself compares it.
    seen: bool = False


HANDLERS: dict[tuple[str, str], Handler] = {}
logger = logging.getLogger(__name__)


def route(method: str, path: str, *, secret_body: bool = False, version=None, body_limit: int = 0,
          asks: tuple[str, ...] = (), seen: bool = False):
    def register(run):
        HANDLERS[(method, f"/v1/{path}")] = Handler(run, version, secret_body, body_limit, asks, seen)
        return run

    return register


def _need(deps: Deps, r: Request, *names: str):
    found = [getattr(deps, name) for name in names]
    if any(item is None for item in found):
        raise NotWired(r.route.option_id)
    return found[0] if len(found) == 1 else found


_DEDICATED: str | None = None
_DEDICATED_READ = False


def dedicated_network_id() -> str | None:
    """The network that declares its own account service, from that module."""
    global _DEDICATED, _DEDICATED_READ
    if _DEDICATED_READ:
        return _DEDICATED
    import importlib

    from kazsocial.kernel.loader import find_builtin

    found = None
    for module in find_builtin():
        try:
            kinds = importlib.import_module(f"{module.package}.kinds")
        except ImportError:
            continue
        if getattr(kinds, "DEDICATED_ACCOUNTS", False) is not True:
            continue
        declared = getattr(kinds, "NETWORKS", ())
        if len(declared) == 1:
            found = declared[0].id
            break
    _DEDICATED, _DEDICATED_READ = found, True
    return found


def network_desk(deps: Deps, r: Request) -> tuple[str, Mapping[str, object]]:
    """That network's services. A missing account service is not wired."""
    network_id = dedicated_network_id()
    services = deps.network_services.get(network_id) if network_id else None
    if network_id is None or not services or services.get("accounts") is None:
        raise NotWired(r.route.option_id)
    return network_id, services


def _reads(deps: Deps, r: Request, *names: str) -> Reads:
    _need(deps, r, *names)
    return Reads(deps.may, deps.members, deps.channel_store, deps.conversations, deps.drafts)


def _device(r: Request) -> DeviceInfo:
    return DeviceInfo(ip=r.ip, user_agent=r.headers.get("user-agent", "")[:512])


def _system(tenant_id, r: Request) -> Context:
    return Context(tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id=r.request_id)


@route("GET", "health")
async def health(deps, r):
    return reply({"status": "ok"} if deps.health is None else await deps.health.open_answer())


# --- signing in -------------------------------------------------------------


def _step(step) -> Response:
    body = {"outcome": step.outcome.value}
    if step.outcome is SignInOutcome.NEEDS_SECOND_FACTOR:
        body |= {"challenge_id": step.challenge_id, "factors": list(step.factors)}
        return reply(body)
    if step.outcome is not SignInOutcome.SUCCEEDED or step.session is None:
        raise ApiError(429 if step.outcome is SignInOutcome.LOCKED else 401,
                       f"sign_in.{step.outcome.value}")
    body["organisations"] = list(step.tenants)
    return reply(body, headers=[session_cookie(step.session.token, step.session.expires_at)])


@route("POST", "auth/password")
async def sign_in(deps, r):
    service = _need(deps, r, "sign_in")
    return _step(await service.sign_in_password(
        r.text("email", 320), r.text("password", 1024), _device(r)))


@route("POST", "auth/second-factor")
async def second_factor(deps, r):
    service = _need(deps, r, "sign_in")
    try:
        factor = SecondFactor(r.text("factor", 40))
    except ValueError:
        raise ApiError(400, "field.factor") from None
    return _step(await service.second_factor(
        r.text("challenge_id", 200), factor, r.text("response", 100), _device(r)))


@route("POST", "auth/password/forgot")
async def forgot(deps, r):
    service = _need(deps, r, "sign_in")
    if service.mail is None:
        raise NotWired("identity.mail.smtp")
    email = r.text("email", 320)

    async def later() -> None:
        await service.forgot_password(email)

    return Response(202, b"{}", after=later)


@route("POST", "auth/password/reset")
async def reset(deps, r):
    service = _need(deps, r, "sign_in")
    if not await service.reset_password(r.text("token", 200), r.text("password", 1024)):
        raise ApiError(409, "link_not_usable")
    return reply()


@route("POST", "auth/sign-out")
async def sign_out(deps, r):
    service = _need(deps, r, "sign_in")
    await service.sign_out(r.token)
    return reply(headers=[CLEAR_COOKIE])


@route("POST", "auth/switch-organisation")
async def switch(deps, r):
    service = _need(deps, r, "sign_in")
    grant = await service.switch_organisation(r.token, r.uuid_field("organisation_id"))
    return reply({"expires_at": grant.expires_at},
                 headers=[session_cookie(grant.token, grant.expires_at)])


@route("POST", "invitations/accept")
async def accept(deps, r):
    service = _need(deps, r, "member_service")
    member = await service.accept_invitation(r.text("token", 200), r.session.user_id)
    return reply({"member_id": member.id})


# --- my account -------------------------------------------------------------


async def _me(deps, r) -> dict:
    """The member, and their own name, address and language."""
    member = await deps.members.get_member(r.ctx, r.ctx.actor.id)
    found = {name: getattr(member, name) for name in member.__dataclass_fields__}
    if deps.accounts is not None:
        user = await deps.accounts.profile(r.ctx)
        found.update(email=user.email, display_name=user.display_name, locale=user.locale)
        found["second_step"] = await deps.accounts.second_step_on(r.ctx)
    return found


@route("GET", "me")
async def me(deps, r):
    return shown(await _me(deps, r))


async def _me_version(deps, r) -> str:
    return tag(await _me(deps, r))


@route("PATCH", "me", version=_me_version)
async def change_me(deps, r):
    service = _need(deps, r, "accounts")
    given = r.json()
    if not given or set(given) - {"display_name", "locale"}:
        raise ApiError(400, "field.unknown")
    changes = {}
    if "display_name" in given:
        changes["display_name"] = r.text("display_name", 200).strip()
        if not changes["display_name"]:
            raise ApiError(400, "field.display_name")
    if "locale" in given:
        if given["locale"] not in {item.value for item in Locale}:
            raise ApiError(400, "field.locale")
        changes["locale"] = given["locale"]
    await service.update_profile(r.ctx, changes)
    return reply()


@route("DELETE", "me/totp", secret_body=True)
async def remove_totp(deps, r):
    service = _need(deps, r, "accounts")
    policies = getattr(deps.sign_in, "policies", None)
    if policies is not None and (await policies.get_policies(r.ctx)).mfa.required:
        raise ApiError(409, "second_step_required")
    await service.remove_totp(r.ctx, r.text("password", 1024), r.text("code", 10))
    return reply()


def _own_session(r: Request):
    if r.session is None:
        raise NotPermitted("identity.session")
    return r.session


@route("POST", "me/password", secret_body=True)
async def password(deps, r):
    service = _need(deps, r, "accounts")
    await service.change_password(r.ctx, r.text("current", 1024), r.text("new", 1024))
    return reply(headers=[CLEAR_COOKIE])


@route("POST", "me/totp", secret_body=True)
async def enrol(deps, r):
    service = _need(deps, r, "accounts")
    found = await service.enrol_totp(r.ctx)
    return reply(found, secret=True)


@route("POST", "me/totp/confirm", secret_body=True)
async def confirm(deps, r):
    service = _need(deps, r, "accounts")
    if not await service.confirm_totp(r.ctx, r.text("code", 10)):
        raise ApiError(409, "wrong_code")
    return reply()


@route("POST", "me/recovery-codes")
async def recovery(deps, r):
    service = _need(deps, r, "accounts")
    return reply({"codes": await service.new_recovery_codes(r.ctx)}, secret=True)


@route("GET", "me/sessions")
async def sessions(deps, r):
    service = _need(deps, r, "session_service")
    current = _own_session(r).id
    return reply({"items": [
        {"id": s.id, "created_at": s.created_at, "last_seen_at": s.last_seen_at,
         "expires_at": s.expires_at, "ip": s.ip, "user_agent": s.user_agent,
         "current": s.id == current}
        for s in await service.my_sessions(r.ctx)
    ], "next_cursor": None})


@route("DELETE", "me/sessions/{id}")
async def end_session(deps, r):
    await _need(deps, r, "session_service").revoke_session(r.ctx, r.id())
    return reply()


@route("POST", "me/sessions/revoke-all")
async def end_others(deps, r):
    service = _need(deps, r, "session_service")
    return reply({"ended": await service.revoke_other_sessions(r.ctx, _own_session(r).id)})


@route("GET", "me/notifications")
async def inbox(deps, r):
    service = _need(deps, r, "notifications")
    return reply(await service.inbox(r.ctx, r.ctx.actor.id, r.page()))


@route("POST", "me/notifications/{id}/read")
async def read_one(deps, r):
    service = _need(deps, r, "notifications")
    return reply({"read": await service.mark_read(r.ctx, r.ctx.actor.id, (r.id(),))})


@route("POST", "me/notifications/read-all")
async def read_all(deps, r):
    service = _need(deps, r, "notifications")
    return reply({"read": await service.mark_read(r.ctx, r.ctx.actor.id, ())})


@route("GET", "me/channel-links")
async def links(deps, r):
    store = _need(deps, r, "channel_links")
    found = await _reads(deps, r).of(r.ctx, "profile.self", store.links_of, r.ctx.actor.id)
    return reply({"items": found, "next_cursor": None})


@route("POST", "me/channel-links/code")
async def link_code(deps, r):
    service = _need(deps, r, "channel_service")
    code = await service.issue_link_code(r.ctx, r.ctx.actor.id, r.text("kind", 40))
    return reply(code, secret=True)


@route("DELETE", "me/channel-links/{id}")
async def unlink(deps, r):
    service, store = _need(deps, r, "channel_service", "channel_links")
    wanted = r.id()
    if not any(item.id == wanted for item in await store.links_of(r.ctx, r.ctx.actor.id)):
        raise ApiError(404, "not_found")
    await service.unlink(r.ctx, wanted)
    return reply()


# --- members and invitations ------------------------------------------------


@route("GET", "members")
async def members(deps, r):
    return reply(await _reads(deps, r, "members").members_page(r.ctx, r.page()))


@route("GET", "members/{id}")
async def member(deps, r):
    return shown(await _reads(deps, r, "members").member(r.ctx, r.id()))


async def _member_version(deps, r) -> str:
    return tag(await _reads(deps, r, "members").member(r.ctx, r.id()))


@route("PATCH", "members/{id}", version=_member_version)
async def change_member(deps, r):
    """Name or kind."""
    data = r.json()
    if not data or not all(isinstance(v, str) and len(v) <= 200 for v in data.values()):
        raise ApiError(400, "field.invalid")
    service = _need(deps, r, "member_service")
    return reply(await service.change_member(r.ctx, r.id(), data))


@route("POST", "invitations/{id}/resend")
async def resend(deps, r):
    return reply(await _need(deps, r, "member_service").resend_invitation(r.ctx, r.id()))


@route("POST", "members/{id}/suspend")
async def suspend(deps, r):
    service = _need(deps, r, "member_service")
    return reply(await service.suspend(r.ctx, r.id(), r.text("reason", 500)))


@route("POST", "members/{id}/reactivate")
async def reactivate(deps, r):
    service = _need(deps, r, "member_service")
    return reply(await service.reactivate(r.ctx, r.id()))


@route("POST", "members/{id}/offboard")
@route("DELETE", "members/{id}")
async def offboard(deps, r):
    service = _need(deps, r, "member_service")
    await service.offboard(r.ctx, r.id(), r.uuid_field("hand_over_to", required=False))
    return reply()


@route("GET", "invitations")
async def invitations(deps, r):
    return reply(await _reads(deps, r, "members").invitations_page(r.ctx, r.page()))


@route("POST", "invitations")
async def invite(deps, r):
    service = _need(deps, r, "member_service")
    try:
        locale = Locale(r.text("locale", 5, required=False) or r.locale.value)
    except ValueError:
        raise ApiError(400, "field.locale") from None
    found = await service.invite_by_email(
        r.ctx, r.text("email", 320), r.texts("role_keys"),
        r.uuid_field("workspace_id", required=False), r.text("message", 1000, required=False),
        locale=locale,
    )
    return reply(found, 201)


@route("DELETE", "invitations/{id}")
async def revoke(deps, r):
    service = _need(deps, r, "member_service")
    await service.revoke_invitation(r.ctx, r.id())
    return reply()


# --- chat apps --------------------------------------------------------------


def _connection(c) -> dict:
    """Without its settings and secret references."""
    return {
        "id": c.id, "kind": c.kind, "name": c.name, "adapter": c.adapter,
        "workspace_id": c.workspace_id, "bot_identity": c.bot_identity, "enabled": c.enabled,
        "default_locale": c.default_locale,
    }


@route("GET", "channels")
async def channels(deps, r):
    found = await _reads(deps, r, "channel_store").connections(r.ctx)
    return reply({"items": [_connection(c) for c in found], "next_cursor": None})


@route("GET", "channels/{id}")
async def channel(deps, r):
    reads = _reads(deps, r, "channel_store")
    return reply(_connection(await reads.connection(r.ctx, r.id())))


@route("POST", "channels", secret_body=True)
async def connect(deps, r):
    service, vault = _need(deps, r, "channel_service", "secrets")
    given = r.json().get("secrets", {})
    if not isinstance(given, dict) or len(given) > 8 or not all(
        isinstance(k, str) and k.isidentifier() and isinstance(v, str) and 0 < len(v) <= 4096
        for k, v in given.items()
    ):
        raise ApiError(400, "field.secrets")
    draft = ChannelConnection(
        id=new_id(), kind=r.text("kind", 40), name=r.text("name", 100),
        adapter=r.text("adapter", 100), workspace_id=r.uuid_field("workspace_id", required=False),
    )
    refs = {}
    for name, value in given.items():
        ref = await vault.put(
            r.ctx, f"channel/{draft.id}/{name}/{new_id()}", SecretValue(value),
            purpose=f"channel.{name}")
        refs[name] = ref.uri()
    try:
        check = await service.connect(r.ctx, replace(draft, secret_refs=refs))
    except PolicyRefused as refused:
        if refused.policy_id == "channel.manage":  # nothing was saved: keep no secret
            for ref in refs.values():
                await vault.delete(r.ctx, parse_secret_uri(ref))
        raise
    return reply({"id": draft.id, "ok": check.ok, "bot_identity": check.bot_identity,
                  "problems": check.problems}, 201 if check.ok else 409)


@route("POST", "channels/{id}/test")
async def test_channel(deps, r):
    service = _need(deps, r, "channel_service")
    return reply(await service.check_health(r.ctx, r.id()))


@route("DELETE", "channels/{id}")
async def disconnect(deps, r):
    service = _need(deps, r, "channel_service")
    await service.disconnect(r.ctx, r.id())
    return reply()


# --- X accounts -------------------------------------------------------------


async def _account(deps, r, record) -> dict:
    shared = None
    if deps.conversations is not None:
        shared = await _reads(deps, r).account(r.ctx, record.id)
    return {"id": record.id, "status": shared and shared.status,
            "handle": shared and shared.handle, "display_name": shared and shared.display_name,
            "restriction": record.restriction, "scopes": record.scopes,
            "disconnected_at": record.disconnected_at}


@route("GET", "x-accounts")
async def x_accounts(deps, r):
    _network, services = network_desk(deps, r)
    service = services["accounts"]
    found = await service.accounts(r.ctx)
    return reply({"items": [await _account(deps, r, a) for a in found], "next_cursor": None})


@route("GET", "x-accounts/{id}")
async def x_account(deps, r):
    _network, services = network_desk(deps, r)
    service = services["accounts"]
    return reply(await _account(deps, r, await service.account(r.ctx, r.id())))


@route("POST", "x-accounts/connect")
async def x_connect(deps, r):
    _network, services = network_desk(deps, r)
    service = services["accounts"]
    scopes = frozenset(r.texts("scopes")) if "scopes" in r.json() else frozenset()
    start = await service.start_connection(
        r.ctx, r.uuid_field("workspace_id"), app_id=r.uuid_field("app_id"), scopes=scopes,
        redirect_uri=r.text("redirect_uri", 500))
    return reply({"url": start.authorize_url, "expires_at": start.expires_at}, secret=True)


async def _complete_sign_in(deps, r, query) -> None:
    """The member's own session, the attempt's organisation, their right to connect."""
    _network, services = network_desk(deps, r)
    auth, service = services.get("sign_in"), services["accounts"]
    if auth is None:
        raise NotWired(r.route.option_id)
    callback = await auth.parse_callback(query)
    if callback.error or not callback.state or not callback.code:
        raise ApiError(400, "x.refused")
    tenant = await auth.attempt_tenant(callback.state)
    session = r.session
    if tenant is None or tenant != session.tenant_id:
        raise ApiError(403, "x.other_organisation")
    member = await deps.members.member_for_user(_system(tenant, r), session.user_id)
    if member is None:
        raise ApiError(403, "not_a_member")
    ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.MEMBER, member.id),
                  trace_id=r.request_id, locale=r.locale)
    if not await deps.may(ctx, member.id, "network_account.connect", None):
        raise NotPermitted("network_account.connect")
    await service.complete_connection(ctx, callback)


@route("GET", "x-accounts/callback")
async def x_callback(deps, r):
    """The browser arrives here from X: a page that leads back to the accounts."""
    await _complete_sign_in(deps, r, r.query)
    back = html.escape(deps.public_origin + "/network-accounts", quote=True)
    page = (
        "<!doctype html><html><head><meta charset=utf-8>"
        f'<meta http-equiv="refresh" content="3;url={back}"><title>KazSocial</title></head>'
        f'<body><p>The account is connected. <a href="{back}">Go back to your accounts</a>.</p>'
        '<p dir="rtl" lang="ar">تم ربط الحساب. '
        f'<a href="{back}">العودة إلى حساباتكم</a>.</p>'
        "</body></html>")
    return Response(200, page.encode(), "text/html; charset=utf-8", [])


@route("POST", "x-accounts/{id}/refresh-token")
async def x_refresh(deps, r):
    """An unknown outcome is not retried: the service then asks to sign in again."""
    _network, services = network_desk(deps, r)
    token = await services["accounts"].refresh_tokens(r.ctx, r.id())
    return reply({"expires_at": token.expires_at, "refreshed_at": token.refreshed_at})


@route("DELETE", "x-accounts/{id}")
@route("POST", "x-accounts/{id}/disconnect")
async def x_disconnect(deps, r):
    _network, services = network_desk(deps, r)
    return reply(await services["accounts"].disconnect(r.ctx, r.id()))


# --- approvals --------------------------------------------------------------


def _request(found) -> dict:
    """Without the risk, which the table does not keep."""
    return {
        "id": found.id, "action": found.action, "status": found.status, "summary": found.summary,
        "workspace_id": found.workspace_id, "account_id": found.account_id,
        "requested_by": found.requested_by, "created_at": found.created_at,
        "expires_at": found.expires_at, "draft_id": found.subject_id,
    }


def _given_id(r: Request, name: str):
    value = r.query.get(name)
    if not value:
        return None
    try:
        return UUID(value)
    except ValueError:
        raise ApiError(400, f"field.{name}") from None


@route("GET", "approval-requests")
async def approval_requests(deps, r):
    service = _need(deps, r, "approvals")
    page = await service.queue(r.ctx, r.page(), RequestQuery(
        workspace_id=_given_id(r, "workspace_id"), account_id=_given_id(r, "account_id")))
    return reply({"items": [_request(item) for item in page.items],
                  "next_cursor": page.next_cursor})


@route("GET", "approval-requests/{id}")
async def approval_request(deps, r):
    service = _need(deps, r, "approvals")
    view = await service.read(r.ctx, r.id())
    return reply({
        "request": _request(view.request), "asked_version": view.asked_version,
        "current_version": view.current_version, "versions": view.versions,
        "can_decide": view.can_decide, "can_edit": view.can_edit, "why": view.why,
        "own_words": view.own_words,
    }, headers=[("etag", f'"{view.current_version}"')])


async def _approval_version(deps, r) -> str:
    service = _need(deps, r, "approvals")
    return f'"{(await service.read(r.ctx, r.id())).current_version}"'


async def _wake(deps, r) -> None:
    """After the commit. Missing or failing, the worker's own round finds the work."""
    if deps.wake is None:
        return
    try:
        result = deps.wake(r.ctx)
        if inspect.isawaitable(result):
            await result
    except Exception as exc:  # the decision stands
        logger.warning("The worker was not woken: %s", type(exc).__name__)


async def _decide(deps, r, kind: DecisionKind):
    service = _need(deps, r, "approvals")
    # If-Match was compared with the draft's version before this ran; the
    # database compares it again with the version the request asks about.
    found = await service.decide(
        r.ctx, r.id(), kind, DecisionSurface.WEB,
        r.text("comment", 1000, required=False),
        seen_version=int(r.headers["if-match"].strip('"')),
        own_words=r.text("own_words", 25000, required=False),
    )
    await _wake(deps, r)
    return reply(_request(found))


@route("POST", "approval-requests/{id}/approve", version=_approval_version)
async def approve(deps, r):
    return await _decide(deps, r, DecisionKind.APPROVE)


@route("POST", "approval-requests/{id}/reject", version=_approval_version)
async def reject(deps, r):
    return await _decide(deps, r, DecisionKind.REJECT)


# --- drafts and the stop-all switch -----------------------------------------


def _draft_tag(found) -> str:
    return f'"{found.current_version}-{found.state.value}"'


@route("GET", "drafts/{id}")
async def draft(deps, r):
    found, versions = await _reads(deps, r, "drafts").draft(r.ctx, r.id())
    return reply({"draft": found, "versions": versions}, headers=[("etag", _draft_tag(found))])


async def _draft_version(deps, r) -> str:
    return _draft_tag(await _reads(deps, r, "drafts").draft_head(r.ctx, r.id()))


@route("PATCH", "drafts/{id}", version=_draft_version)
async def edit_draft(deps, r):
    """New words. A draft that waits for approval is asked about again."""
    text = r.text("text", 25000)
    seen = int(r.headers["if-match"].strip('"').split("-")[0])
    found = await _reads(deps, r, "drafts").draft_head(r.ctx, r.id())
    if found.state is DraftState.SUBMITTED:
        service = _need(deps, r, "approvals")
        number = await service.revise(r.ctx, r.id(), text, expected_version=seen)
    else:
        service = _need(deps, r, "drafts")
        stored = await service.edit(r.ctx, DraftVersion(
            id=new_id(), draft_id=r.id(), number=seen + 1, text=text,
            language=r.text("language", 10), written_at=datetime.now(timezone.utc)))
        number = stored.number
    await _wake(deps, r)
    return reply({"version": number})


@route("GET", "kill-switches")
async def stopped(deps, r):
    switches = _need(deps, r, "kill_switch")
    return reply({"items": await switches.status(r.ctx), "next_cursor": None})


@route("POST", "kill-switches/engage")
async def engage(deps, r):
    switches = _need(deps, r, "kill_switch")
    try:
        scope = KillScope(r.text("scope", 20, required=False) or KillScope.TENANT.value)
    except ValueError:
        raise ApiError(400, "field.scope") from None
    return reply(await switches.engage(
        r.ctx, scope, r.text("reason", 500), scope_id=r.uuid_field("scope_id", required=False),
        action=r.text("action", 100, required=False) or None,
    ), 201)


@route("POST", "kill-switches/{id}/release")
async def release(deps, r):
    switches = _need(deps, r, "kill_switch")
    return reply(await switches.release(r.ctx, r.id(), r.text("reason", 500)))


# --- webhooks: the raw bytes and headers, as they came ----------------------


@route("GET", "hooks/networks/{subscription_key}")
@route("POST", "hooks/networks/{subscription_key}")
async def network_hook(deps, r):
    found = None
    if deps.app_events is not None:
        found = await deps.app_events(
            r.params["subscription_key"], r.method, r.query, r.headers, r.body)
    if found is None:
        host = _need(deps, r, "host")
        found = await host.receive_webhook(
            r.params["subscription_key"], r.method, r.query, r.headers, r.body)
    return _hook(found)


@route("GET", "hooks/channels/{webhook_key}")
@route("POST", "hooks/channels/{webhook_key}")
async def channel_hook(deps, r):
    service = _need(deps, r, "channel_service")
    return _hook(await service.receive_webhook(
        r.params["webhook_key"], r.headers, r.query, r.body))


def _hook(found) -> Response:
    headers = {str(k).lower(): str(v) for k, v in found.headers.items()}
    kind = headers.pop("content-type", "text/plain; charset=utf-8")
    return Response(found.status, found.body, kind, list(headers.items()))


# Each registers its handlers with ``route`` above.
from kazsocial.api import (  # noqa: E402,F401
    admin, audience, connect as _connect_routes, desk, governance, library,
    organisation, oversight, publishing, rules, setup, watch,
)
