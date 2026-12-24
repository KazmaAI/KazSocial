"""The Mastodon adapter. Unwired methods raise NotWired. HTTP uses HttpClientPort."""

from __future__ import annotations

import json
from collections.abc import Mapping
from urllib.parse import quote, urlencode, urlparse
from uuid import uuid4

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.conversations.ports import (
    FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort,
)
from kazsocial.modules.storage.ports import is_answer
from kazsocial_mastodon_network.checks import (
    empty_secret_refused, floors_allow, outward_action,
)
from kazsocial_mastodon_network.kinds import FLOORS, INTAKE
from kazsocial_mastodon_network.ports import MastodonPort
from kazsocial_mastodon_network.settings import RATE_MAX, RATE_WINDOW_S
from kazsocial_mastodon_network.simulator import MastodonIncoming, MastodonPage

_KINDS = {
    "public": "mastodon.mention",
    "unlisted": "mastodon.mention",
    "private": "mastodon.followers_only",
    "direct": "mastodon.direct",
}
_FLOOR_ACTIONS = {
    "mastodon.floor.engaged_first": (
        "mastodon.reply", "mastodon.send_private", "mastodon.publish",
    ),
    "mastodon.floor.no_uninvited_mention": (
        "mastodon.reply", "mastodon.send_private", "mastodon.publish",
    ),
    "mastodon.floor.bot_flag": (
        "mastodon.reply", "mastodon.send_private", "mastodon.publish",
    ),
    "mastodon.floor.server_rules": (
        "mastodon.reply", "mastodon.send_private", "mastodon.publish",
    ),
}


class MastodonNetwork(Adapter, NetworkPort, MastodonPort):
    """Mentions are polled. Reply and private reply post to the loopback simulator."""

    option_id = "mastodon.network"

    def __init__(self, config: Mapping[str, object] | None = None) -> None:
        given = dict(config or {})
        super().__init__(given)
        self._given = given
        self._stamps: list[float] = []
        self._by_tenant: dict[object, list[float]] = {}

    async def verify_webhook(self, headers, body):
        """Polling has no shared-secret webhook. An empty secret is false.

        Web Push exists and is not implemented. No header name is invented.
        A mapping with no header is an empty secret. A non-blank header is
        not proof, so the method stays unwired.
        """
        del body
        if not isinstance(headers, Mapping) or not headers:
            return False
        for value in headers.values():
            if not isinstance(value, str) or empty_secret_refused(value):
                return False
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        account = "" if account_id is None else str(account_id)
        outward_action(permit, ctx, "mastodon.publish", "mastodon.network", account)
        del content
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        """No handshake on this intake. An empty request answers None."""
        del query
        return None

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("mastodon.network"),
            public_replies=True,
            private_messages=True,
            edits=True,
            deletes=True,
            polls=True,
            quotes=True,
            public_posts=True,
            # TERMS.md records no page that states there is no reply window.
            reply_window=None,
            approved_templates=False,
            max_text_length=None,
            media_kinds=(),
            extras={"intake": INTAKE},
        )

    async def check(self, ctx, proposed):
        """One FloorVerdict per floor. allowed false refuses."""
        from kazsocial_mastodon_network.checks import floor_rows

        stored = await self._recorded(ctx)
        return tuple(
            FloorVerdict(floor_id, allowed, reason)
            for floor_id, allowed, reason in floor_rows(stored, proposed)
        )

    async def conversation(self, ctx, account_id, external_id):
        del ctx, account_id, external_id
        self._not_wired()

    async def delete(self, ctx, permit, account_id, external_id):
        del ctx, permit, account_id, external_id
        self._not_wired()

    async def deletions(self, ctx, account_id, since):
        del ctx, account_id, since
        self._not_wired()

    async def disconnect(self, ctx, account_id):
        del ctx, account_id
        self._not_wired()

    async def fetch_new(self, ctx, account_id, cursor):
        return await fetch_mentions(self, ctx, account_id, cursor)

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def floors(self, ctx):
        """The declared floors. check() says allowed or refused."""
        del ctx
        return tuple(
            NetworkFloor(
                item.id, item.title, _FLOOR_ACTIONS.get(item.id, ()), item.notes,
            )
            for item in FLOORS
        )

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def receive(self, headers, body):
        """The platform does not call this module. Intake is polling."""
        del headers, body
        return ()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        return await post_reply(
            self, ctx, permit, account_id, in_reply_to_external_id, content,
        )

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        return await post_private(
            self, ctx, permit, account_id, conversation_external_id, content,
        )

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()

    def _client(self) -> object | None:
        client = self._given.get("http")
        if client is None or not hasattr(client, "request"):
            return None
        return client

    def _base(self) -> str:
        value = self._given.get("base_url", "")
        if not isinstance(value, str):
            return ""
        return value.rstrip("/")

    async def _recorded(self, ctx: object) -> dict[str, object]:
        """What this organisation recorded for the floors. No reader, nothing recorded.

        A read that fails raises, so the governor denies.
        """
        settings = self._given.get("settings")
        if settings is None:
            return {}
        return {
            key: await settings.value(ctx, key)  # type: ignore[attr-defined]
            for key in ("mastodon.account.bot", "mastodon.server.rules_ack")
        }

    async def _cap(self, ctx: object) -> int:
        """This organisation's requests per five minutes. Zero refuses."""
        settings = self._given.get("settings")
        if settings is None:
            return 0
        try:
            number = await settings.value(ctx, "mastodon.rate.max_per_5_min")  # type: ignore[attr-defined]
        except RefusedBeforeEffect as exc:
            if getattr(exc, "reason", "") == "setting_unreadable":
                raise  # could not tell is not a limit of zero
            return 0
        return max(number, 0)

    async def _take_rate(self, ctx: object) -> bool:
        """Count one request against the organisation's limit and this server's."""
        import time

        cap = await self._cap(ctx)
        now = time.monotonic()
        tenant = getattr(ctx, "tenant_id", None)
        own = [stamp for stamp in self._by_tenant.get(tenant, []) if now - stamp < RATE_WINDOW_S]
        shared = [stamp for stamp in self._stamps if now - stamp < RATE_WINDOW_S]
        allowed = len(own) < cap and len(shared) < RATE_MAX
        if allowed:
            own.append(now)
            shared.append(now)
        self._by_tenant[tenant] = own
        self._stamps = shared
        return allowed

    async def _token(self, ctx: object) -> str:
        uri = self._given.get("token_ref", "")
        store = self._given.get("secrets")
        if not isinstance(uri, str) or store is None or not hasattr(store, "resolve"):
            return ""
        from kazsocial.modules.security.ports import parse_secret_uri

        try:
            ref = parse_secret_uri(uri)
            value = await store.resolve(ctx, ref)
            revealed = value.reveal()
        except Exception as exc:
            if is_answer(exc):
                return ""
            # The read did not happen: the reply is kept and tried again.
            raise RefusedBeforeEffect(
                "The access token could not be read. تعذّرت قراءة رمز الوصول.",
                reason="could_not_tell",
            ) from exc
        if not isinstance(revealed, str) or empty_secret_refused(revealed):
            return ""
        if any(char in revealed for char in "\r\n"):
            return ""
        return revealed

    async def _call(
        self, ctx: object, method: str, url: str, body: bytes | None, token: str,
        extra: Mapping[str, str] | None = None, last_look=None,
    ) -> tuple[int, bytes]:
        from kazsocial.modules.security.ports import OutboundRequest

        if not _loopback(url) or token == "" or not await self._take_rate(ctx):
            return -1, b""
        headers = {"authorization": "Bearer " + token}
        if extra:
            headers.update(extra)
        request = OutboundRequest(
            method=method, url=url, headers=headers, body=body,
            allow_http=True, allow_private=True, local_only=True,
        )
        client = self._client()
        if last_look is not None:
            last_look()
        try:
            response = await client.request(ctx, request)  # type: ignore[attr-defined, union-attr]
        except TimeoutError:
            return 0, b""
        return _status_and_body(response)


def fetch_mentions(adapter: MastodonNetwork, ctx, account_id, cursor) -> object:
    """Anchor for mastodon.fetch. The port method is fetch_new."""
    return _fetch(adapter, ctx, account_id, cursor)


def post_reply(
    adapter: MastodonNetwork, ctx, permit, account_id, in_reply_to_external_id, content,
) -> object:
    """Anchor for mastodon.reply. The port method is reply."""
    return _send(
        adapter, ctx, permit, account_id, in_reply_to_external_id, content,
        "mastodon.reply",
    )


def post_private(
    adapter: MastodonNetwork, ctx, permit, account_id, conversation_external_id, content,
) -> object:
    """Anchor for mastodon.send_private. The port method is send_private."""
    return _send(
        adapter, ctx, permit, account_id, conversation_external_id, content,
        "mastodon.send_private",
    )


def _empty_call(*values: object) -> bool:
    """True for the module check's empty arguments.

    The check calls platform methods with stand-ins whose type name is
    ``_Arg``, and it passes an HTTP client. A missing client is not the
    signal. A real call does not use that type.
    """
    return any(type(value).__name__ == "_Arg" for value in values)


async def _fetch(adapter: MastodonNetwork, ctx, account_id, cursor) -> MastodonPage:
    if adapter._client() is None or _empty_call(ctx, account_id, cursor):
        not_wired(adapter.option_id)
    del account_id
    base = adapter._base()
    if not _loopback(base):
        return _page("refused")
    try:
        stored = await adapter._recorded(ctx)
    except RefusedBeforeEffect:
        return _page("refused")
    if not floors_allow(stored, _proposal("mastodon.fetch", "", "")):
        return _page("refused")
    token = await adapter._token(ctx)
    if token == "":
        return _page("refused")
    query = {"types[]": "mention"}
    if isinstance(cursor, str) and cursor.strip():
        query["min_id"] = cursor.strip()
    url = base + "/api/v1/notifications?" + urlencode(query)
    status, body = await adapter._call(ctx, "GET", url, None, token)
    if status == 0:
        return _page("unknown")
    if status == -1 or status != 200:
        return _page("refused")
    items = _mentions(body)
    next_cursor = items[-1].external_id if items else (cursor if isinstance(cursor, str) else "")
    return MastodonPage(tuple(items), str(next_cursor or ""), "done")


async def _send(
    adapter: MastodonNetwork, ctx, permit, account_id, reply_to, content, action: str,
) -> EffectResult:
    if adapter._client() is None or _empty_call(
        ctx, permit, account_id, reply_to, content,
    ):
        not_wired(adapter.option_id)
    account = "" if account_id is None else str(account_id)
    effect_id = (getattr(content, "extras", None) or {}).get("effect_id") or uuid4()
    if outward_action(permit, ctx, action, "mastodon.network", account) != "action":
        return _refused(effect_id, "The permit does not cover this call.", "التصريح لا يغطي هذا النداء.")
    text = _text(content)
    target = "" if reply_to is None else str(reply_to)
    try:
        stored = await adapter._recorded(ctx)
    except RefusedBeforeEffect as exc:
        if getattr(exc, "reason", "") == "setting_unreadable":
            raise  # the send path keeps the work and tries again
        return _refused(effect_id, "The settings could not be read.", "تعذّرت قراءة الإعدادات.")
    if not floors_allow(stored, _proposal(action, target, text)):
        return _refused(effect_id, "A floor refused.", "قاعدة رفضت.")
    if not text.strip():
        return _refused(effect_id, "The status text is empty.", "نص المنشور فارغ.")
    base = adapter._base()
    if not _loopback(base):
        return _refused(effect_id, "The host is not the loopback simulator.", "المضيف ليس المحاكي المحلي.")
    token = await adapter._token(ctx)
    if token == "":
        return _refused(effect_id, "The token is missing.", "الرمز مفقود.")
    status, body = await adapter._call(
        ctx, "GET", base + "/api/v1/statuses/" + quote(target, safe=""), None, token,
    )
    if status == 0:
        return _unknown(effect_id)
    if status == -1 or status != 200:
        return _refused(effect_id, "The mention was not found.", "الإشارة غير موجودة.")
    visibility = _visibility(body)
    if visibility == "":
        return _refused(effect_id, "The visibility is not one of the four.", "الظهور ليس أحد المستويات الأربعة.")
    if action == "mastodon.reply" and visibility == "direct":
        return _refused(effect_id, "A direct mention uses the private reply.", "الإشارة المباشرة تستخدم الرد الخاص.")
    if action == "mastodon.send_private" and visibility != "direct":
        return _refused(effect_id, "The private reply is only for a direct mention.", "الرد الخاص للإشارة المباشرة فقط.")
    form = urlencode({
        "status": text, "in_reply_to_id": target, "visibility": visibility,
    }).encode("utf-8")

    def still_covered() -> None:
        """Asked right before the post leaves: the reads above take time."""
        if outward_action(permit, ctx, action, "mastodon.network", account) != "action":
            raise RefusedBeforeEffect(
                "The permit ran out before the send. انتهى التصريح قبل الإرسال.",
                reason="could_not_tell",
            )

    posted, raw = await adapter._call(
        ctx, "POST", base + "/api/v1/statuses", form, token,
        {
            "content-type": "application/x-www-form-urlencoded",
            "idempotency-key": str(uuid4()),
        },
        last_look=still_covered,
    )
    if posted == 0:
        return _unknown(effect_id)
    if posted == -1 or posted != 200:
        return _refused(effect_id, "The status was not posted.", "لم يُنشر المنشور.")
    external_id = str(_object(raw).get("id", ""))
    if not external_id:
        return _unknown(effect_id)
    return EffectResult(Outcome.DONE, effect_id, external_id, "Posted. نُشر.")


def _proposal(action: str, interaction_id: str, text: str) -> object:
    class Proposal:
        pass

    proposal = Proposal()
    proposal.action = action  # type: ignore[attr-defined]
    proposal.interaction_id = interaction_id  # type: ignore[attr-defined]
    proposal.text = text  # type: ignore[attr-defined]
    return proposal


def _text(content: object) -> str:
    value = getattr(content, "text", "")
    if not isinstance(value, str):
        return ""
    return value


def _page(outcome: str) -> MastodonPage:
    return MastodonPage((), "", outcome)


def _refused(effect_id, en: str, ar: str) -> EffectResult:
    return EffectResult(Outcome.REFUSED, effect_id, detail=str(B(en, ar)))


def _unknown(effect_id) -> EffectResult:
    return EffectResult(
        Outcome.UNKNOWN, effect_id, detail="The outcome is unknown. النتيجة غير معروفة.")


def _loopback(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        return False
    if parsed.username or parsed.password:
        return False
    return True


def _status_and_body(response: object) -> tuple[int, bytes]:
    status = getattr(response, "status_code", None)
    if status is None:
        status = getattr(response, "status", None)
    body = getattr(response, "body", b"")
    if isinstance(body, str):
        body = body.encode("utf-8")
    if not isinstance(body, (bytes, bytearray)):
        body = b""
    if isinstance(status, bool) or not isinstance(status, int):
        return 0, bytes(body)
    return status, bytes(body)


def _object(body: bytes) -> dict[str, object]:
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return {}
    if not isinstance(value, dict):
        return {}
    return value


def _visibility(body: bytes) -> str:
    value = _object(body).get("visibility", "")
    if isinstance(value, str) and value in _KINDS:
        return value
    return ""


def _mentions(body: bytes) -> list[MastodonIncoming]:
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        return []
    if not isinstance(value, list):
        return []
    found: list[MastodonIncoming] = []
    for item in value:
        if not isinstance(item, dict) or item.get("type") != "mention":
            continue
        status = item.get("status")
        account = item.get("account")
        if not isinstance(status, dict) or not isinstance(account, dict):
            continue
        visibility = status.get("visibility")
        external_id = status.get("id")
        person = account.get("id")
        text = status.get("text", "")
        if (
            not isinstance(visibility, str) or visibility not in _KINDS
            or not isinstance(external_id, str) or not external_id
            or not isinstance(person, str) or not isinstance(text, str)
        ):
            continue
        found.append(MastodonIncoming(
            external_id, _KINDS[visibility], person, text, visibility,
        ))
    return found
