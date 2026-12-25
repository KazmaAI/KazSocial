"""Messenger as a network, over Meta's official Graph API. No SDK.

Private messages of a Page. There is no public post, public reply, delete or
deletion list, so those methods stay unwired. Webhooks bring messages in.

Config: ``database``, ``secrets`` and ``http`` from the runtime. To connect an
account, ``module_config`` gives ``app_id``, ``app_secret_ref`` and
``verify_token_ref`` (``secret://`` references).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID, uuid4

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    ConnectForm,
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    FetchResult,
    FloorVerdict,
    NetworkCapabilities,
    NetworkDeletion,
    NetworkFloor,
    NetworkId,
    NetworkPort,
    OutgoingContent,
    PersonProfile,
    ProposedAction,
    ReceivedInteraction,
    ReplyWindow,
    Visibility,
    challenge_secret,
    require_open,
    webhook_secret,
)
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue, parse_secret_uri

from ..kinds import FLOORS, INTAKE, SEND_ACTIONS, STANDARD_WINDOW
from . import graph

logger = logging.getLogger(__name__)
_NETWORK = "messenger.network"
_SCOPES = "pages_show_list,pages_messaging,pages_manage_metadata,pages_read_engagement"
_STATE_LIFE = timedelta(minutes=10)
_STATE = "messenger-connect"
#: The Conversations API gives details of the 20 newest messages only.
_THREAD = 20


def hub_signature_matches(secret: bytes, body: bytes, header: str) -> bool:
    """True when *header* is ``sha256=`` plus the hex HMAC-SHA256 of *body*."""
    if not secret or not header.startswith("sha256=") or not header.isascii():
        return False
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    presented = header.removeprefix("sha256=")
    if len(presented) != len(digest):
        return False
    return hmac.compare_digest(digest, presented)


# Messaging only. No public feed. Meta states no length limit for a text message.
CAPABILITIES = NetworkCapabilities(
    network=NetworkId(_NETWORK),
    public_posts=False,
    private_messages=True,
    reply_window=True,
    extras={"intake": INTAKE},
)


def _message(page: str, item: dict, standby: bool) -> ReceivedInteraction | None:
    """One message or edit a person sent the Page. A wrong field gives nothing."""
    user = graph.text_of(graph.inner(item, "sender").get("id"))
    at = graph.when(item.get("timestamp"))
    if not user or user == page or at is None:
        return None
    message, edit = graph.inner(item, "message"), graph.inner(item, "message_edit")
    found = edit or message
    external, text = graph.text_of(found.get("mid")), found.get("text")
    attached = bool(graph.objects(found.get("attachments")))
    if text is None and attached:
        text = ""
    if not external or not isinstance(text, str) or message.get("is_echo"):
        return None
    return ReceivedInteraction(
        network=NetworkId(_NETWORK), external_account_id=page, kind="messenger.message",
        external_id=external, external_user_id=user, occurred_at=at,
        visibility=Visibility.PRIVATE, text=text,
        has_attachment=attached, unreadable=attached and not text,
        conversation_external_id=None if standby else user,
        reply_window_ends_at=None if standby else at + STANDARD_WINDOW,
        edited_at=at if edit else None, withdrawals_only=standby,
    )


def _floor_answers(proposed: ProposedAction) -> dict[str, FloorVerdict]:
    """What each floor says. A fact that is not stored refuses."""
    action = getattr(proposed, "action", "")
    sends = action in SEND_ACTIONS
    answered = getattr(proposed, "answered_at", None)
    engaged = (
        sends and getattr(proposed, "interaction_id", None) is not None
        and getattr(proposed, "person_id", None) is not None
        and getattr(proposed, "answered_kind", "") == "messenger.message"
    )
    inside = (
        sends and isinstance(answered, datetime) and answered.tzinfo is not None
        and datetime.now(timezone.utc) - answered < STANDARD_WINDOW
        and getattr(proposed, "reply_window_open", None) is True
    )

    def verdict(floor_id: str, allowed: bool, en: str, ar: str) -> FloorVerdict:
        return FloorVerdict(floor_id, allowed, None if allowed else B(en, ar))

    def person(floor_id: str, en: str, ar: str, check: str = "") -> FloorVerdict:
        return FloorVerdict(
            floor_id, False, B(en, ar), needs_person=sends, check=check if sends else "")

    answers = (
        verdict("messenger.floor.engaged_first", engaged,
                "Only an answer to a person who wrote.", "الرد فقط على من كتب."),
        verdict("messenger.floor.standard_window", inside,
                "The 24-hour window is closed or unknown.",
                "نافذة 24 ساعة مغلقة أو غير معروفة."),
        verdict("messenger.floor.human_agent", sends,
                "The human-agent tag is not sent.", "لا يُرسل وسم الوكيل البشري."),
        person("messenger.floor.disclosure",
               "A person checks that an automated reply says so.",
               "يتحقق شخص من أن الرد الآلي يصرح بذلك.",
               "automation_undisclosed"),
        person("messenger.floor.respond_quickly",
               "Replies wait for a person, so this is not an automated-only bot.",
               "تنتظر الردود شخصا، فليس هذا روبوتا آليا بالكامل."),
        verdict("messenger.floor.one_private_reply", sends,
                "A private reply to a comment is not wired.",
                "الرد الخاص على التعليق غير موصول."),
        verdict("messenger.floor.one_time_notice", sends,
                "A one-time notification is not sent.", "لا يُرسل إشعار لمرة واحدة."),
    )
    return {item.floor_id: item for item in answers}


def _refusal(en: str, ar: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason=reason)


class MessengerNetwork(Adapter, NetworkPort):
    """Messenger, behind NetworkPort."""

    #: Meta asks that an automated experience says it is one. Every message here is
    #: private, so there is no post to read: the exchange comes from the record.
    asks_disclosure = True

    option_id = _NETWORK
    CONNECT = ConnectForm(sign_in=True)
    runtime_needs = {"store": ("get_account", "save_account")}

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """The module's simulator stands in for Meta in the module check."""
        from ..simulator import check_doubles

        return check_doubles()

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        del ctx, account_id
        return CAPABILITIES

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, SEND_ACTIONS, item.notes) for item in FLOORS)

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        del ctx
        answers = _floor_answers(proposed)
        return tuple(answers[item.id] for item in FLOORS)

    # -- the webhook ------------------------------------------------------------

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        if not isinstance(headers, Mapping) or not isinstance(body, bytes | bytearray):
            return False
        found = [value for key, value in headers.items()
                 if str(key).lower() == "x-hub-signature-256"]
        if len(found) != 1 or not isinstance(found[0], str):
            return False
        secret = webhook_secret(self.config).encode("utf-8")
        return hub_signature_matches(secret, bytes(body), found[0])

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        if not isinstance(query, Mapping) or query.get("hub.mode") != "subscribe":
            return None
        expected = challenge_secret(self.config)
        given, echo = query.get("hub.verify_token"), query.get("hub.challenge")
        if not expected or not isinstance(given, str) or not isinstance(echo, str):
            return None
        if not hmac.compare_digest(given.encode("utf-8", "replace"), expected.encode("utf-8")):
            return None
        return echo

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        del headers
        found = (
            _message(entry["id"], item, key == "standby")
            for entry in graph.entries(body, "page")
            for key in ("messaging", "standby")
            for item in graph.objects(entry.get(key))
        )
        return tuple(item for item in found if item is not None)

    # -- connecting -------------------------------------------------------------

    def _app(self) -> tuple[str, SecretRef, SecretRef]:
        app_id = graph.text_of(self.config.get("app_id"))
        try:
            secret = parse_secret_uri(graph.text_of(self.config.get("app_secret_ref")))
            token = parse_secret_uri(graph.text_of(self.config.get("verify_token_ref")))
        except Exception as exc:
            raise ConfigError(
                "Give app_id, app_secret_ref and verify_token_ref. "
                "أعط app_id وapp_secret_ref وverify_token_ref.") from exc
        if not app_id:
            raise ConfigError("Give app_id. أعط app_id.")
        return app_id, secret, token

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        app_id = self._app()[0]
        if not str(redirect_uri).startswith("https://"):
            raise ConfigError("The return address must be https. يجب أن يكون عنوان العودة https.")
        expires = datetime.now(timezone.utc) + _STATE_LIFE
        kept = json.dumps({
            "kind": _STATE, "workspace": str(workspace_id), "redirect": redirect_uri,
            "expires": expires.isoformat(),
        })
        ref = await self.config["secrets"].put(ctx, _STATE, SecretValue(kept), purpose=_STATE)
        state = str(ref.id)
        query = urlencode({
            "client_id": app_id, "redirect_uri": redirect_uri, "state": state,
            "response_type": "code", "scope": _SCOPES,
        })
        return ConnectStart(
            f"https://www.facebook.com/{graph.VERSION}/dialog/oauth?{query}", state, expires)

    async def _take_state(self, ctx: Context, state: str) -> tuple[WorkspaceId, str]:
        """What ``start_connect`` kept, once."""
        unknown = _refusal(
            "The connect request is unknown or over.", "طلب الربط غير معروف أو منتهٍ.",
            "connect_state")
        try:
            ref = SecretRef(SecretRefId(UUID(str(state))))
            kept = json.loads((await self.config["secrets"].resolve(ctx, ref)).reveal())
            workspace = WorkspaceId(UUID(kept["workspace"]))
            redirect, expires = kept["redirect"], datetime.fromisoformat(kept["expires"])
            if kept["kind"] != _STATE or expires <= datetime.now(timezone.utc):
                raise unknown
        except RefusedBeforeEffect:
            raise
        except Exception as exc:
            raise unknown from exc
        await self.config["secrets"].delete(ctx, ref)
        return workspace, redirect

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        app_id, secret_ref, verify_ref = self._app()
        workspace, redirect = await self._take_state(ctx, state)
        secret = (await self.config["secrets"].resolve(ctx, secret_ref)).reveal()

        async def get(path: str, params: dict[str, str]) -> dict:
            return graph.read(*await graph.call(self.config, ctx, "GET", path, params))

        client = {"client_id": app_id, "client_secret": secret}
        short = await get("oauth/access_token", {**client, "redirect_uri": redirect, "code": code})
        long = await get("oauth/access_token", {
            **client, "grant_type": "fb_exchange_token",
            "fb_exchange_token": graph.text_of(short.get("access_token")),
        })
        listed = await get("me/accounts", {"access_token": graph.text_of(long.get("access_token"))})
        pages = graph.objects(listed.get("data"))
        # Which of several Pages was meant cannot be known.
        if len(pages) != 1 or graph.inner(listed, "paging").get("next"):
            raise _refusal(
                "Grant exactly one Page.", "امنح صفحة واحدة بالضبط.", "one_page")
        page = graph.text_of(pages[0].get("id"))
        token = graph.text_of(pages[0].get("access_token"))
        name = graph.text_of(pages[0].get("name"))
        if not page or not token:
            raise _refusal(
                "Meta gave no Page token.", "لم تعط ميتا رمز الصفحة.", "connect_refused")
        graph.read(*await graph.call(
            self.config, ctx, "POST", f"{page}/subscribed_apps",
            {"subscribed_fields": "messages,message_edits", "access_token": token}))
        ref = await self.config["secrets"].put(
            ctx, "messenger-page-token", SecretValue(token), purpose="messenger.token")
        account = ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace,
            network=NetworkId(_NETWORK), external_id=page, handle=name or page,
            status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
            display_name=name, reply_window=ReplyWindow.TIMED,
            webhook_secret_ref=secret_ref.id, webhook_challenge_ref=verify_ref.id,
        )
        saved = await self.config["store"].save_account(ctx, account)

        async def keep(session):
            old = await session.fetch_value(
                "select token_ref from messenger_account_details "
                "where tenant_id = %s and id = %s for update", (ctx.tenant_id, saved))
            await session.execute(
                "insert into messenger_account_details (id, tenant_id, token_ref) "
                "values (%s, %s, %s) on conflict (id) do update "
                "set token_ref = excluded.token_ref, disconnected_at = null",
                (saved, ctx.tenant_id, ref.id))
            return old

        old = await self.config["database"].transaction(ctx, keep)
        # Only now is the new one stored. A commit whose outcome is unknown raised
        # above, and keeps both.
        if old is not None and old != ref.id:
            try:
                await self.config["secrets"].delete(ctx, SecretRef(SecretRefId(old)))
            except Exception:
                logger.warning("A replaced access token could not be destroyed.")
        return replace(account, id=saved)

    async def _token(self, ctx: Context, account_id: ConnectedAccountId) -> tuple[str, SecretRef] | None:
        """The Page access token and its reference, or None when there is none."""

        async def work(session):
            return await session.fetch_one(
                "select token_ref from messenger_account_details "
                "where tenant_id = %s and id = %s", (ctx.tenant_id, account_id))

        try:
            row = await self.config["database"].transaction(ctx, work)
            if row is None or row["token_ref"] is None:
                return None
            ref = SecretRef(SecretRefId(row["token_ref"]))
            return (await self.config["secrets"].resolve(ctx, ref)).reveal(), ref
        except Exception as exc:
            raise _refusal(
                "The access token could not be read.", "تعذّرت قراءة رمز الوصول.",
                "could_not_tell") from exc

    async def _signed_in(self, ctx: Context, account_id: ConnectedAccountId) -> tuple[str, str]:
        """The Page id and token of an open account, for a read."""
        account = await self.config["store"].get_account(ctx, account_id)
        require_open(account)
        held = await self._token(ctx, account_id)
        if held is None:
            raise _refusal(
                "No access token is stored.", "لا رمز وصول محفوظ.", "no_token")
        return account.external_id, held[0]

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        account = await self.config["store"].get_account(ctx, account_id)
        # A closed connection is not saved again and its platform is not asked.
        if not account.closed:
            await self.config["store"].save_account(
                ctx, replace(account, status=AccountStatus.DISCONNECTED))
        held = await self._token(ctx, account_id)
        if held is None:
            return
        if not account.closed:
            # The token goes whatever Meta answers.
            try:
                graph.read(*await graph.call(
                    self.config, ctx, "DELETE", f"{account.external_id}/subscribed_apps",
                    {"access_token": held[0]}))
            except (RefusedBeforeEffect, ConfigError):
                logger.warning("A Page was not unsubscribed when it was disconnected.")

        async def clear(session):
            await session.execute(
                "update messenger_account_details set token_ref = null, "
                "disconnected_at = now() where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id))

        await self.config["database"].transaction(ctx, clear)
        await self.config["secrets"].delete(ctx, held[1])

    # -- reading ----------------------------------------------------------------

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        self._not_wired()

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        """What the person with this id wrote, among the 20 newest messages."""
        page, token = await self._signed_in(ctx, account_id)

        async def get(path: str, **params: str) -> dict:
            return graph.read(*await graph.call(
                self.config, ctx, "GET", path, {**params, "access_token": token}))

        threads = graph.objects((await get(
            f"{page}/conversations", platform="messenger", user_id=str(external_id))).get("data"))
        if not threads or not graph.text_of(threads[0].get("id")):
            return ()
        listed = await get(threads[0]["id"], fields="messages")
        found = []
        for item in graph.objects(graph.inner(listed, "messages").get("data"))[:_THREAD]:
            if not graph.text_of(item.get("id")):
                continue
            one = await get(item["id"], fields="id,created_time,from,message")
            if graph.text_of(graph.inner(one, "from").get("id")) != str(external_id):
                continue
            try:
                at = datetime.fromisoformat(graph.text_of(one.get("created_time")))
            except ValueError:
                continue
            if at.tzinfo is None:
                continue
            found.append(ReceivedInteraction(
                network=NetworkId(_NETWORK), external_account_id=page, kind="messenger.message",
                external_id=item["id"], external_user_id=str(external_id), occurred_at=at,
                visibility=Visibility.PRIVATE, text=graph.text_of(one.get("message")),
                conversation_external_id=str(external_id)))
        return tuple(sorted(found, key=lambda entry: entry.occurred_at))

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        """Never None: no page read says how Meta reports a person who is gone."""
        _page, token = await self._signed_in(ctx, account_id)
        status, data = await graph.call(
            self.config, ctx, "GET", str(external_user_id),
            {"fields": "first_name,last_name", "access_token": token})
        # 2018218: no profile to show, as for an account made with a phone number.
        if graph.inner(data, "error").get("error_subcode") != 2018218:
            data = graph.read(status, data)
        name = " ".join(filter(None, (
            graph.text_of(data.get("first_name")), graph.text_of(data.get("last_name")))))
        return PersonProfile(str(external_user_id), "", display_name=name)

    # -- sending ----------------------------------------------------------------

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """One message inside the window. The conversation id is the person's PSID."""
        effect = (getattr(content, "extras", None) or {}).get("effect_id") or uuid4()

        def answer(outcome: Outcome, detail: str = "", external: str | None = None) -> EffectResult:
            return EffectResult(
                outcome=outcome, effect_id=effect, external_id=external, detail=detail)

        def covered() -> bool:
            return isinstance(permit, Permit) and ctx is not None and any(
                permit.allows(ctx.tenant_id, action, _NETWORK, str(account_id),
                              datetime.now(timezone.utc))
                for action in SEND_ACTIONS)

        if not covered():
            return answer(Outcome.REFUSED, "no permit covers this send")
        person, text = str(conversation_external_id or ""), graph.text_of(content.text)
        if not person or not text.strip() or content.media or content.template_id:
            return answer(Outcome.REFUSED, "a recipient and plain text only")
        held = await self._token(ctx, account_id)
        if held is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        account = await self.config["store"].get_account(ctx, account_id)
        require_open(account)
        # Looked again: the permit may have ended while the token was read.
        if not covered():
            raise _refusal(
                "The permit ran out before the send.", "انتهى التصريح قبل الإرسال.",
                "could_not_tell")
        status, data = await graph.call(
            self.config, ctx, "POST", f"{account.external_id}/messages",
            {"access_token": held[0]},
            {"recipient": {"id": person}, "messaging_type": "RESPONSE",
             "message": {"text": text}})
        outcome, detail = graph.sent(status, data)
        return answer(outcome, detail, graph.text_of(data.get("message_id")) or None)

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        self._not_wired()

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        """Meta takes no idempotency key and offers no lookup of one send."""
        del ctx, account_id
        return EffectResult(
            outcome=Outcome.UNKNOWN, effect_id=effect_id,
            detail="Messenger has no way to look a send up")

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        self._not_wired()
