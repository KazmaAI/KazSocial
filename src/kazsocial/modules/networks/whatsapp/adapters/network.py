"""WhatsApp as a network. The official Cloud API over the pinned HTTP client. No SDK.

Config keys: ``database``, ``secrets``, ``http``, ``settings`` and ``store``
from the runtime; ``base_url`` (default the Graph API) and ``allow_private``
from ``module_config``. The webhook secret is the app secret and the challenge
secret is the verify token, both per account in the vault.

An account is saved by an operator: ``store.save_account`` with the phone number
id as ``external_id`` and a ``timed`` reply window, then
:meth:`WhatsAppNetwork.save_account_details`. Embedded Signup is a browser SDK
flow with no redirect address, so ``start_connect`` is not wired.

Read 25 December 2026, developers.facebook.com/documentation/business-messaging/
whatsapp/: messages/send-messages, messages/text-messages,
templates/utility-templates, business-scoped-user-ids, support/error-codes,
webhooks/create-webhook-endpoint.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, DeliveryNotStarted, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    SEND_PRIVATE,
    ConnectField,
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
    require_open,
    challenge_secret,
    webhook_secret,
)
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.security.ports import (
    OutboundRequest, SecretRef, SecretRefId, SecretValue, SignatureEncoding, SignatureScheme,
    verify_signed_request,
)
from kazsocial.modules.storage.ports import is_answer

from ..kinds import EVENT_EFFECTS, FLOORS, INTAKE, UNBLOCKING_KINDS
from ..ports import WhatsAppPort
from .floors import verdicts
from .inbound import reports

_NETWORK = "whatsapp.network"
_SEND = SEND_PRIVATE
HOST = "https://graph.facebook.com/v27.0"
#: messages/text-messages: the body's maximum. Counted in UTF-16 units, the stricter way.
MAX_TEXT = 4096
#: Meta names no time to wait after a rate limit; this is the module's choice.
RATE_WAIT_S = 60
#: support/error-codes.
_SIGNED_OUT = frozenset({0, 190})
_RATE_LIMITED = frozenset({4, 80007, 130429, 131056})
#: "Temporary downtime", "Unknown error", "Service temporarily unavailable":
#: none says the message did not go.
_UNSURE = frozenset({2, 131000, 131016})
#: business-scoped-user-ids: country, a period, up to 128 alphanumerics.
_USER_ID = re.compile(r"[A-Z]{2}\.(ENT\.)?[A-Za-z0-9]{1,128}")
_PHONE = re.compile(r"[1-9][0-9]{6,14}")
_KEYS = ("external_id", "messaging_account_id", "access_token", "app_secret", "verify_token")

SCHEME = SignatureScheme(
    signature_header="x-hub-signature-256",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="sha256=",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)


def hub_signature_matches(secret: bytes, body: bytes, header: str) -> bool:
    """True when *header* is ``sha256=`` plus the hex HMAC-SHA256 of *body*."""
    if not secret or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    presented = header.removeprefix("sha256=")
    if len(presented) != len(digest):
        return False
    return hmac.compare_digest(digest, presented)


# Messaging only. No public feed.
CAPABILITIES = NetworkCapabilities(
    network=NetworkId(_NETWORK),
    public_posts=False,
    private_messages=True,
    reply_window=True,
    approved_templates=True,
    max_text_length=MAX_TEXT,
    extras={"intake": INTAKE},
)


class WhatsAppNetwork(Adapter, NetworkPort, WhatsAppPort):
    """WhatsApp, behind NetworkPort. A method with no documented call raises NotWired."""

    option_id = _NETWORK
    CONNECT = ConnectForm(keys=(
        ConnectField("external_id", Bilingual("Phone number id", "معرّف رقم الهاتف")),
        ConnectField("messaging_account_id", Bilingual("Business account id", "معرّف حساب الأعمال")),
        ConnectField("access_token", Bilingual("Access token", "رمز الوصول"), secret=True),
        ConnectField("app_secret", Bilingual("App secret", "سرّ التطبيق"), secret=True),
    ))
    EVENT_EFFECTS = EVENT_EFFECTS
    UNBLOCKING_KINDS = UNBLOCKING_KINDS
    runtime_needs = {"store": ("get_account", "save_account", "template_name")}

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        del ctx, account_id
        return CAPABILITIES

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, (_SEND,), item.notes) for item in FLOORS)

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        reader = self.config.get("settings")
        contact = stated = None
        # A setting that cannot be read raises, and the governor refuses.
        if reader is not None and isinstance(proposed, ProposedAction):
            contact = await reader.value(ctx, "whatsapp.contact.email")
            stated = await reader.value(ctx, "whatsapp.policy.acknowledged")
        return verdicts(proposed, contact, stated)

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        """HMAC-SHA256 of the raw body with the app secret, in X-Hub-Signature-256."""
        if not isinstance(headers, Mapping):
            return False
        lowered = {str(key).lower(): value for key, value in headers.items()}
        return verify_signed_request(
            SCHEME, webhook_secret(self.config), lowered, body, now=0, tolerance_s=0)

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        """Echo ``hub.challenge`` when ``hub.verify_token`` is the account's."""
        if not isinstance(query, Mapping) or query.get("hub.mode") != "subscribe":
            return None
        expected, given = challenge_secret(self.config), query.get("hub.verify_token")
        challenge = query.get("hub.challenge")
        if not expected or not isinstance(given, str) or not isinstance(challenge, str):
            return None
        if not hmac.compare_digest(given.encode("utf-8", "replace"), expected.encode("utf-8")):
            return None
        return challenge

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        del headers
        return reports(body) if isinstance(body, bytes | bytearray) else ()

    async def save_account_details(
        self, ctx: Context, account_id: ConnectedAccountId, messaging_account_id: str,
        token: SecretRef,
    ) -> None:
        database = self.config.get("database")
        if database is None:
            raise ConfigError("No database is configured. قاعدة البيانات غير مهيأة.")
        if not str(messaging_account_id).isdigit():
            raise ConfigError("The Messaging account id is digits. معرف حساب المراسلة أرقام.")

        async def work(session):
            await session.execute(
                "insert into whatsapp_account_details "
                "(id, tenant_id, messaging_account_id, access_token_ref) "
                "values (%s, %s, %s, %s) on conflict (id) do update set "
                "messaging_account_id = excluded.messaging_account_id, "
                "access_token_ref = excluded.access_token_ref, disconnected_at = null",
                (account_id, ctx.tenant_id, messaging_account_id, token.id),
            )

        await database.transaction(ctx, work)

    async def _token_ref(self, ctx: Context, account_id: ConnectedAccountId) -> SecretRef | None:
        async def work(session):
            return await session.fetch_one(
                "select access_token_ref from whatsapp_account_details "
                "where tenant_id = %s and id = %s", (ctx.tenant_id, account_id))

        row = await self.config["database"].transaction(ctx, work)
        if row is None or row["access_token_ref"] is None:
            return None
        return SecretRef(SecretRefId(row["access_token_ref"]))

    async def connect_with_keys(
        self, ctx: Context, workspace_id: WorkspaceId, keys: Mapping[str, str]
    ) -> ConnectedAccount:
        """``external_id`` (the phone number id), ``messaging_account_id``,
        ``access_token``, ``app_secret`` and ``verify_token``."""
        given = {name: str(keys.get(name) or "").strip() for name in _KEYS}
        if not all(given.values()):
            raise ConfigError(
                "Give every value: " + ", ".join(_KEYS) + ". أدخل كل القيم المطلوبة.")
        number, holder = given["external_id"], given["messaging_account_id"]
        if not number.isdigit() or not holder.isdigit():
            raise ConfigError("Both ids are digits. المعرفان أرقام.")
        name = await self._checked_number(ctx, holder, number, given["access_token"])
        secrets = self.config["secrets"]
        refs: list[SecretRef] = []
        saved = None
        try:
            for key in ("app_secret", "verify_token", "access_token"):
                refs.append(await secrets.put(
                    ctx, f"whatsapp-{key}", SecretValue(given[key]), purpose=f"whatsapp.{key}"))
            account = ConnectedAccount(
                id=ConnectedAccountId(new_id()), workspace_id=workspace_id,
                network=NetworkId(_NETWORK), external_id=number, handle=name,
                status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
                display_name=name, reply_window=ReplyWindow.TIMED,
                webhook_secret_ref=refs[0].id, webhook_challenge_ref=refs[1].id,
            )
            saved = await self.config["store"].save_account(ctx, account)
            await self.save_account_details(ctx, saved, holder, refs[2])
        except Exception:
            if saved is not None:
                await self.config["store"].save_account(
                    ctx, replace(account, id=saved, status=AccountStatus.DISCONNECTED))
            for ref in refs:
                await secrets.delete(ctx, ref)
            raise
        return replace(account, id=saved)

    async def renew_token(self, ctx: Context, account_id: ConnectedAccountId, token: str) -> None:
        """Check the new token with Meta, store it, then destroy the old one."""
        store = self.config["store"]
        account = await store.get_account(ctx, account_id)
        if account.network != _NETWORK:
            raise ConfigError("Not a WhatsApp account. ليس حساب واتساب.")
        require_open(account)

        async def work(session):
            return await session.fetch_one(
                "select messaging_account_id, access_token_ref from whatsapp_account_details "
                "where tenant_id = %s and id = %s", (ctx.tenant_id, account_id))

        row = await self.config["database"].transaction(ctx, work)
        if row is None or not str(token).strip():
            raise ConfigError("Connect the account first and give the token. اربط الحساب أولًا.")
        holder = str(row["messaging_account_id"])
        await self._checked_number(ctx, holder, account.external_id, str(token).strip())
        secrets = self.config["secrets"]
        ref = await secrets.put(
            ctx, "whatsapp-access_token", SecretValue(str(token).strip()),
            purpose="whatsapp.access_token")
        try:
            await self.save_account_details(ctx, account_id, holder, ref)
        except Exception:
            await secrets.delete(ctx, ref)
            raise
        if row["access_token_ref"] is not None:
            await secrets.delete(ctx, SecretRef(SecretRefId(row["access_token_ref"])))
        await store.save_account(ctx, replace(
            account, status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc)))

    async def _checked_number(self, ctx: Context, holder: str, number: str, token: str) -> str:
        """The number's display form, when the token lists it under *holder*. A read."""
        base = str(self.config.get("base_url") or HOST).rstrip("/")
        request = OutboundRequest(
            method="GET", url=f"{base}/{holder}/phone_numbers",
            headers={"Authorization": f"Bearer {token}"},
            allow_http=base.startswith("http://127.0.0.1"),
            allow_private=bool(self.config.get("allow_private")),
        )
        refused = ConfigError(
            "Meta did not confirm this number and token. لم تؤكد ميتا هذا الرقم والرمز.")
        try:
            response = await self.config["http"].request(ctx, request)
            listed = json.loads(response.body)["data"] if response.status == 200 else []
            for item in listed:
                if str(item.get("id")) == number:
                    return str(item.get("display_phone_number") or number)
        except Exception:
            raise refused from None
        raise refused

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        """Stop the account and destroy its token here.

        The pages read name no call that revokes one account's token, so the
        operator revokes it at Meta.
        """
        store = self.config["store"]
        account = await store.get_account(ctx, account_id)
        if account.network != _NETWORK:
            raise ConfigError("Not a WhatsApp account. ليس حساب واتساب.")
        if not account.closed:  # a closed one is already disconnected
            await store.save_account(ctx, replace(account, status=AccountStatus.DISCONNECTED))
        ref = await self._token_ref(ctx, account_id)
        if ref is None:
            return
        await self.config["secrets"].delete(ctx, ref)

        async def work(session):
            await session.execute(
                "update whatsapp_account_details set access_token_ref = null, "
                "disconnected_at = now() where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id))

        await self.config["database"].transaction(ctx, work)

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """One request: the approved text, or an approved template. Never a retry."""
        extras = getattr(content, "extras", None) or {}
        effect = extras.get("effect_id") or uuid4()

        def answer(outcome: Outcome, detail: str = "", external: str | None = None) -> EffectResult:
            return EffectResult(
                outcome=outcome, effect_id=effect, external_id=external, detail=detail)

        def covered() -> bool:
            return isinstance(permit, Permit) and ctx is not None and permit.allows(
                ctx.tenant_id, _SEND, _NETWORK, str(account_id), datetime.now(timezone.utc))

        if not covered():
            return answer(Outcome.REFUSED, "no permit covers this send")
        user = str(conversation_external_id or "")
        if _USER_ID.fullmatch(user):
            target = {"recipient": user}
        elif _PHONE.fullmatch(user):
            target = {"to": f"+{user}"}
        else:
            return answer(Outcome.REFUSED, "no recipient")
        template_id = content.template_id
        text = content.text if isinstance(content.text, str) else ""
        if content.media:
            return answer(Outcome.REFUSED, "media is not sent")
        if template_id is None and not 0 < len(text.encode("utf-16-le", "surrogatepass")) // 2 <= MAX_TEXT:
            return answer(Outcome.REFUSED, f"text outside 1..{MAX_TEXT}")
        try:
            account = await self.config["store"].get_account(ctx, account_id)
            if (
                account.network != _NETWORK or account.closed
                or account.status is not AccountStatus.CONNECTED
                or not str(account.external_id).isdigit()
            ):
                return answer(Outcome.REFUSED, "the account is not connected")
            ref = await self._token_ref(ctx, account_id)
            if ref is None:
                return answer(Outcome.REFUSED, "no access token is stored for this account")
            token = (await self.config["secrets"].resolve(ctx, ref)).reveal()
            template = None if template_id is None else await self.config["store"].template_name(
                ctx, account_id, template_id)
        except Exception as exc:
            if is_answer(exc):
                return answer(Outcome.REFUSED, "the account, token or template cannot be used")
            raise RefusedBeforeEffect(
                "The send could not be prepared. تعذّر تحضير الإرسال.", reason="could_not_tell",
            ) from exc
        payload: dict[str, object] = {
            "messaging_product": "whatsapp", "recipient_type": "individual", **target}
        if template_id is None:
            payload.update(type="text", text={"body": text})
        elif template is None:
            return answer(Outcome.REFUSED, "the template is not approved")
        else:
            payload.update(type="template", template={
                "name": template.name, "language": {"code": template.language}})
        # Looked again: the permit may have ended during the reads.
        if not covered():
            raise RefusedBeforeEffect(
                "The permit ran out before the send. انتهى التصريح قبل الإرسال.",
                reason="could_not_tell",
            )
        base = str(self.config.get("base_url") or HOST).rstrip("/")
        request = OutboundRequest(
            method="POST", url=f"{base}/{account.external_id}/messages",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            allow_http=base.startswith("http://127.0.0.1"),
            allow_private=bool(self.config.get("allow_private")),
        )
        try:
            response = await self.config["http"].request(ctx, request)
        except DeliveryNotStarted:
            raise
        except (ConfigError, TimeoutError, OSError) as exc:
            return answer(Outcome.UNKNOWN, type(exc).__name__)
        return _read(response, answer)

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        """The pages read name no call that looks a send up, so it cannot tell."""
        del ctx, account_id
        return EffectResult(
            outcome=Outcome.UNKNOWN, effect_id=effect_id, detail="WhatsApp cannot be asked")

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        self._not_wired()

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        self._not_wired()

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        self._not_wired()

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        self._not_wired()

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        self._not_wired()

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        self._not_wired()

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        self._not_wired()


def _read(response: object, answer) -> EffectResult:
    """One answer of ``POST /<phone number id>/messages`` as a shared outcome."""
    status = getattr(response, "status", 0)
    try:
        data = json.loads(response.body)  # type: ignore[attr-defined]
    except (ValueError, TypeError, AttributeError, RecursionError):
        data = {}
    data = data if isinstance(data, dict) else {}
    if 200 <= status < 300:
        try:
            sent = str(data["messages"][0]["id"])
        except (KeyError, IndexError, TypeError):
            sent = None
        return answer(Outcome.DONE, "sent", sent)
    error = data.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    code = code if type(code) is int else None
    detail = f"status {status}, code {code}"
    if not 400 <= status < 500 or code in _UNSURE:
        return answer(Outcome.UNKNOWN, detail)
    if status == 401 or code in _SIGNED_OUT:
        raise CredentialsRefused("WhatsApp refused the access token. رفض واتساب رمز الوصول.")
    if status == 429 or code in _RATE_LIMITED:
        raise RefusedBeforeEffect(
            "WhatsApp's rate limit. حد الإرسال في واتساب.", reason="rate_limited",
            not_before=datetime.now(timezone.utc) + timedelta(seconds=RATE_WAIT_S),
        )
    return answer(Outcome.REFUSED, detail)
