"""WhatsApp Cloud API: signed webhook in, private reply out. HTTP only through HttpClientPort."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone

from kazmax.kernel.base import Adapter
from kazmax.kernel.effects import EffectResult, Outcome
from kazmax.kernel.errors import ConfigError, RefusedBeforeEffect
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.permit import Permit
from kazmax.modules.conversations.ports import (
    EventEffect, FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
    ReceivedInteraction, Visibility, is_opt_out, verifying_with, webhook_secret,
)
from kazmax.modules.security.ports import (
    OutboundRequest, SignatureEncoding, SignatureScheme, parse_secret_uri, verify_signed_request,
)
from kazmax_whatsapp_network.kinds import (
    DELETED, FLOORS, INTAKE, MESSAGE, NETWORK, OPT_IN, OPT_OUT, SEND,
)
from kazmax_whatsapp_network.ports import WhatsappDelivery, WhatsappPort

WINDOW = timedelta(hours=24)
#: Words that lift an earlier opt-out. Only a whole message counts.
OPT_IN_WORDS = frozenset({"start", "ابدأ", "ابدا"})
#: Meta's throttling codes: nothing was sent, try later.
THROTTLED = frozenset({80007, 130429, 131056})
STATUSES = frozenset({"sent", "delivered", "read", "failed"})

SIGNATURE = SignatureScheme(
    signature_header="x-hub-signature-256",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="sha256=",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)
#: The verify token of the subscription challenge, compared by the security port.
VERIFY_TOKEN = SignatureScheme(
    signature_header="x-verify-token",
    timestamp_header=None,
    message_id_header=None,
    signed="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
    signature_prefix="",
    shared_token=True,
)


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _values(body: bytes) -> list[dict]:
    """Every ``messages`` change of every entry. A body of another shape gives none."""
    try:
        document = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError, AttributeError):
        return []
    if _dict(document).get("object") != "whatsapp_business_account":
        return []
    return [
        _dict(change.get("value"))
        for entry in _list(document.get("entry"))
        for change in _list(_dict(entry).get("changes"))
        if isinstance(change, dict) and change.get("field") == "messages"
    ]


def _time(value: object) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(_text(value)), timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _parse(value: dict) -> list[ReceivedInteraction]:
    account = _text(_dict(value.get("metadata")).get("phone_number_id"))
    names = {}
    for contact in _list(value.get("contacts")):
        name = _text(_dict(_dict(contact).get("profile")).get("name"))
        for key in ("wa_id", "user_id"):
            names[_text(_dict(contact).get(key))] = name
    found = []
    for message in _list(value.get("messages")):
        message = _dict(message)
        phone, scoped = _text(message.get("from")), _text(message.get("from_user_id"))
        person, identifier = scoped or phone, _text(message.get("id"))
        when = _time(message.get("timestamp"))
        if not account or not person or not identifier or when is None:
            continue

        def item(kind: str, external_id: str, text: str = "") -> ReceivedInteraction:
            return ReceivedInteraction(
                network=NetworkId(NETWORK), external_account_id=account, kind=kind,
                external_id=external_id, external_user_id=person, occurred_at=when,
                visibility=Visibility.PRIVATE, text=text, handle=phone or person,
                display_name=names.get(phone) or names.get(scoped) or "",
                conversation_external_id=phone or scoped,
                reply_window_ends_at=when + WINDOW,
            )

        kind = message.get("type")
        if kind == "revoke":
            original = _text(_dict(message.get("revoke")).get("original_message_id"))
            if original:
                found.append(item(DELETED, original))
            continue
        if kind == "edit":
            edit = _dict(message.get("edit"))
            original = _text(edit.get("original_message_id"))
            if original:
                found.append(item(DELETED, original))
            message = _dict(edit.get("message"))
            kind = message.get("type")
        if kind != "text":
            continue
        text = _text(_dict(message.get("text")).get("body"))
        if not text:
            continue
        if is_opt_out(text):
            found.append(item(OPT_OUT, identifier))
        elif text.strip().casefold() in OPT_IN_WORDS:
            found.append(item(OPT_IN, identifier))
        else:
            found.append(item(MESSAGE, identifier, text))
    return found


class WhatsappNetwork(Adapter, NetworkPort, WhatsappPort):
    """One business phone number is one connected account."""

    option_id = NETWORK
    runtime_needs = {"store": ("get_account",)}
    EVENT_EFFECTS = {
        OPT_OUT: EventEffect.BLOCKS,
        OPT_IN: EventEffect.UNBLOCKS,
        DELETED: EventEffect.DELETES,
    }

    @classmethod
    def for_check(cls):
        """Stand-ins for the module check, under this module's own keys."""
        from kazmax_whatsapp_network.stand_ins import stand_ins

        return stand_ins()

    def _dep(self, name: str):
        """A runtime service, or the module check's stand-in for it."""
        return self.config.get(name) or self.config.get(f"wacloud.{name}")

    # -- pure ---------------------------------------------------------------

    async def verify_webhook(self, headers, body):
        return verify_signed_request(
            SIGNATURE, webhook_secret(self.config), headers, body, now=0, tolerance_s=0,
        )

    async def accept_challenge(self, query):
        if not isinstance(query, Mapping) or query.get("hub.mode") != "subscribe":
            return None
        given, challenge = query.get("hub.verify_token"), query.get("hub.challenge")
        if not isinstance(given, str) or not isinstance(challenge, str):
            return None
        expected = str(self.config.get("verify_token", "") or "")
        ok = verify_signed_request(
            VERIFY_TOKEN, expected, {"x-verify-token": given}, b"", now=0, tolerance_s=0,
        )
        return challenge if ok else None

    async def receive(self, headers, body):
        del headers
        return tuple(item for value in _values(body) for item in _parse(value))

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId(NETWORK), private_messages=True, reply_window=True,
            approved_templates=False, max_text_length=4096, extras={"intake": INTAKE},
        )

    async def floors(self, ctx):
        del ctx
        return tuple(
            NetworkFloor(item.id, item.title, (SEND,), item.notes) for item in FLOORS
        )

    async def check(self, ctx, proposed):
        allowed = {
            "wacloud.floor.reply_only": getattr(proposed, "answered_kind", "") == MESSAGE,
            "wacloud.floor.service_window": getattr(proposed, "reply_window_open", None) is True,
            "wacloud.floor.opt_out": getattr(proposed, "person_blocked", None) is False,
            "wacloud.floor.human_path": await self._has_contact(ctx),
        }
        return tuple(
            FloorVerdict(item.id, allowed[item.id], None if allowed[item.id] else item.title)
            for item in FLOORS
        )

    async def _has_contact(self, ctx) -> bool:
        settings = self.config.get("settings")
        if settings is None:
            return False
        return bool(await settings.value(ctx, "wacloud.contact.email"))

    # -- this module's own rows ----------------------------------------------

    async def save_token_ref(self, ctx, account_id, secret_ref):
        database = self._dep("database")
        try:
            ref = parse_secret_uri(secret_ref) if isinstance(secret_ref, str) else None
        except ConfigError:
            ref = None
        if database is None or ref is None:
            self._not_wired()

        async def work(session):
            await session.execute(
                "insert into wacloud_tokens (id, tenant_id, account_id, secret_ref) "
                "values (%s, %s, %s, %s) on conflict (tenant_id, account_id) "
                "do update set secret_ref = excluded.secret_ref",
                (uuid.uuid4(), ctx.tenant_id, account_id,
                 uuid.UUID(secret_ref.removeprefix("secret://"))),
            )

        await database.transaction(ctx, work)

    async def record_statuses(self, ctx, account_id, headers, body):
        database, store = self._dep("database"), self._dep("store")
        vault = self._dep("secrets")
        if database is None or store is None or vault is None:
            self._not_wired()
        account = await store.get_account(ctx, account_id)
        if account.webhook_secret_ref is None:
            return 0
        secret = await vault.resolve(
            ctx, parse_secret_uri(f"secret://{account.webhook_secret_ref}"),
        )
        with verifying_with(secret.reveal()):
            if not await self.verify_webhook(headers, body):
                return 0
        rows = []
        for value in _values(body):
            if _text(_dict(value.get("metadata")).get("phone_number_id")) != account.external_id:
                continue
            for status in _list(value.get("statuses")):
                status = _dict(status)
                state, external = status.get("status"), _text(status.get("id"))
                if not isinstance(state, str) or state not in STATUSES or not external:
                    continue
                try:
                    effect = uuid.UUID(_text(status.get("biz_opaque_callback_data")))
                except ValueError:
                    effect = None
                errors = _list(status.get("errors"))
                code = _dict(errors[0]).get("code") if errors else None
                rows.append((external, state, effect, code if type(code) is int else None))

        async def work(session):
            for external, state, effect, code in rows:
                await session.execute(
                    "insert into wacloud_deliveries (id, tenant_id, account_id, external_id, "
                    "status, effect_id, error_code) values (%s, %s, %s, %s, %s, %s, %s) "
                    "on conflict do nothing",
                    (uuid.uuid4(), ctx.tenant_id, account_id, external, state, effect, code),
                )

        if rows:
            await database.transaction(ctx, work)
        return len(rows)

    async def failed_deliveries(self, ctx, account_id):
        database = self._dep("database")
        if database is None:
            self._not_wired()

        async def work(session):
            return await session.fetch_all(
                "select id, tenant_id, account_id, external_id, status, recorded_at, "
                "effect_id, error_code from wacloud_deliveries "
                "where tenant_id = %s and account_id = %s and status = 'failed' "
                "order by recorded_at",
                (ctx.tenant_id, account_id),
            )

        return tuple(
            WhatsappDelivery(**dict(row)) for row in await database.read(ctx, work)
        )

    # -- outward --------------------------------------------------------------

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        effect_id = getattr(content, "extras", {}).get("effect_id") or uuid.uuid4()
        tenant = getattr(ctx, "tenant_id", None)
        if not isinstance(permit, Permit) or tenant is None or not permit.allows(
            tenant, SEND, NETWORK, str(account_id), datetime.now(timezone.utc),
        ):
            return EffectResult(Outcome.REFUSED, effect_id, detail="no permit")
        if content.template_id is not None:
            raise RefusedBeforeEffect(
                "Template messages are not supported. رسائل القوالب غير مدعومة.",
                reason="templates_unsupported",
            )
        await self._within_limit(ctx, content.text)
        database, store = self._dep("database"), self._dep("store")
        vault = self._dep("secrets")
        http = self.config.get("wacloud.http") or self.config.get("http")
        if None in (database, store, vault, http):
            self._not_wired()
        account = await store.get_account(ctx, account_id)

        async def work(session):
            return await session.fetch_value(
                "select secret_ref from wacloud_tokens where tenant_id = %s and account_id = %s",
                (ctx.tenant_id, account_id),
            )

        stored = await database.read(ctx, work)
        if stored is None:
            raise RefusedBeforeEffect(
                "This account has no access token. لا رمز وصول لهذا الحساب.", reason="no_token",
            )
        token = await vault.resolve(ctx, parse_secret_uri(f"secret://{stored}"))
        address = str(conversation_external_id)
        document = {
            "messaging_product": "whatsapp", "recipient_type": "individual",
            # A phone number goes in "to", a business-scoped user id in "recipient".
            ("to" if address.lstrip("+").isdigit() else "recipient"): address,
            "type": "text", "text": {"body": content.text},
            "biz_opaque_callback_data": str(effect_id),
        }
        base = str(self.config.get("base_url") or "https://graph.facebook.com").rstrip("/")
        version = str(self.config.get("api_version") or "v27.0")
        local = self.config.get("allow_private") is True
        request = OutboundRequest(
            method="POST", url=f"{base}/{version}/{account.external_id}/messages",
            headers={"authorization": f"Bearer {token.reveal()}",
                     "content-type": "application/json"},
            body=json.dumps(document).encode(),
            timeout_s=float(self.config.get("timeout_s") or 30.0),
            allow_private=local, allow_http=local,
        )
        try:
            response = await http.request(ctx, request)
        except ConfigError:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail="no answer")
        return self._result(response, effect_id)

    def _result(self, response, effect_id) -> EffectResult:
        try:
            answer = _dict(json.loads(response.body.decode("utf-8")))
        except (ValueError, RecursionError):
            answer = {}
        if 200 <= response.status < 300:
            messages = _list(answer.get("messages"))
            external = _text(_dict(messages[0]).get("id")) if messages else ""
            if external:
                return EffectResult(Outcome.DONE, effect_id, external_id=external)
            return EffectResult(Outcome.UNKNOWN, effect_id, detail="no message id")
        code = _dict(answer.get("error")).get("code")
        if type(code) is int and code in THROTTLED:
            raise RefusedBeforeEffect(
                "WhatsApp asked us to slow down. طلب واتساب الإبطاء.",
                reason="rate_limited",
                not_before=datetime.now(timezone.utc) + timedelta(seconds=60),
            )
        if 400 <= response.status < 500:
            return EffectResult(Outcome.REFUSED, effect_id, detail=f"refused: {code}")
        return EffectResult(Outcome.UNKNOWN, effect_id, detail=f"status {response.status}")

    async def _within_limit(self, ctx, text: str) -> None:
        settings = self.config.get("settings")
        if settings is None:
            self._not_wired()
        if len(text) > await settings.value(ctx, "wacloud.reply.max_chars"):
            raise RefusedBeforeEffect(
                "The message is longer than your organisation allows. الرسالة أطول من المسموح.",
                reason="reply_too_long",
            )

    async def reconcile(self, ctx, account_id, effect_id):
        """Answer from the statuses Meta sent. Reads only."""
        database = self._dep("database")
        if database is None:
            self._not_wired()

        async def work(session):
            return await session.fetch_all(
                "select external_id, status from wacloud_deliveries "
                "where tenant_id = %s and account_id = %s and effect_id = %s",
                (ctx.tenant_id, account_id, effect_id),
            )

        rows = [dict(row) for row in await database.read(ctx, work)]
        for row in rows:
            if row["status"] != "failed":
                return EffectResult(Outcome.DONE, effect_id, external_id=row["external_id"])
        if rows:
            return EffectResult(Outcome.REFUSED, effect_id, detail="delivery failed")
        return EffectResult(Outcome.UNKNOWN, effect_id, detail="no status yet")

    # -- no call for these ------------------------------------------------------

    async def publish(self, ctx, permit, account_id, content):
        del ctx, permit, account_id, content
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        del ctx, permit, account_id, in_reply_to_external_id, content
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()
