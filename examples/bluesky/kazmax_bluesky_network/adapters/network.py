"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort.

Bluesky does not call this process. Intake is polling (``fetch_new``), which
stays unwired so this package does not call Bluesky. There is no documented
inbound webhook header and no subscription handshake.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.modules.conversations.ports import (
    FloorVerdict, NetworkCapabilities, NetworkId, NetworkPort, ProposedAction,
)
from kazmax_bluesky_network.checks import empty_secret_refused, outward_action
from kazmax_bluesky_network.kinds import FLOORS, INTAKE
from kazmax_bluesky_network.http_call import post_json
from kazmax_bluesky_network.ports import BlueskyPort


class BlueskyNetwork(Adapter, NetworkPort, BlueskyPort):
    """A stub network. Replace NotWired in one method when you wire that call."""

    option_id = "bluesky.network"

    async def verify_webhook(self, headers, body):
        """Refuse an empty secret. Do not invent a Bluesky header name.

        No header at all is absence, not an empty secret, so it raises NotWired.
        An empty or blank value is an empty secret and returns false.
        A non-empty value is not a documented signature, so it stays unwired.
        """
        del body
        if not isinstance(headers, Mapping) or len(headers) == 0:
            self._not_wired()
        for value in headers.values():
            if not isinstance(value, str) or empty_secret_refused(value):
                return False
        self._not_wired()

    async def publish(self, ctx, permit, account_id, content):
        del account_id
        if outward_action(permit) == "refused":
            self._not_wired()
        if ctx is None or content is None:
            self._not_wired()
        client = self.config.get("http")
        if client is None:
            self._not_wired()
        text = getattr(content, "text", "")
        if not isinstance(text, str):
            text = ""
        await post_json(ctx, client, "https://127.0.0.1/bluesky", text.encode())
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        """No subscription handshake is documented. This stays unwired."""
        del query
        self._not_wired()

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call. reply_window is false."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("bluesky.network"),
            public_posts=True,
            public_replies=True,
            private_messages=True,
            deletes=True,
            reply_window=False,
            extras={"intake": INTAKE},
        )

    async def check(self, ctx, proposed):
        """One FloorVerdict per declared floor. A missing proposal is not a pass.

        A port proposal is judged by this network's floors. A refusal word in
        the text, or a reply the person did not start, is refused.
        """
        del ctx
        if not isinstance(proposed, ProposedAction):
            return tuple(FloorVerdict(item.id, False) for item in FLOORS)
        from kazmax.kernel.i18n import Bilingual

        from kazmax_bluesky_network.checks import proposal_verdicts, runtime_proposal

        denied = Bilingual("This network forbids it.", "هذه الشبكة تمنع هذا.")
        return tuple(
            FloorVerdict(row.id, row.allowed, None if row.allowed else denied)
            for row in proposal_verdicts(runtime_proposal(proposed))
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
        """Poll the simulator at ``base_url``. No simulator means this stays unwired."""
        if ctx is None or account_id is None:
            self._not_wired()
        payload = await _call(self, ctx, "GET", "/notifications", None, cursor)
        if payload is None:
            self._not_wired()
        from datetime import datetime, timezone

        from kazmax.modules.conversations.ports import FetchResult, ReceivedInteraction, Visibility

        items = []
        for row in payload.get("items") or ():
            if not isinstance(row, dict):
                continue
            items.append(ReceivedInteraction(
                network=NetworkId("bluesky.network"),
                external_account_id=str(row.get("external_account_id", "")),
                kind=str(row.get("kind") or "bluesky.mention"),
                external_id=str(row.get("external_id", "")),
                external_user_id=str(row.get("external_user_id", "")),
                occurred_at=datetime.now(timezone.utc),
                visibility=Visibility.PUBLIC,
                text=str(row.get("text", "")),
                handle=str(row.get("handle", "")),
            ))
        found = payload.get("cursor")
        return FetchResult(tuple(items), None if found in (None, "") else str(found))

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def floors(self, ctx):
        """One FloorVerdict per declared floor. No outside call."""
        del ctx
        return tuple(FloorVerdict(item.id, True) for item in FLOORS)

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def receive(self, headers, body):
        del headers, body
        self._not_wired()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        """Reply through the simulator. A permit that does not cover this raises first."""
        if ctx is None or content is None or account_id is None or not _covers(ctx, permit, account_id):
            self._not_wired()
        import json

        from kazmax.kernel.effects import EffectResult, Outcome

        body = json.dumps({
            "text": getattr(content, "text", ""),
            "in_reply_to": str(in_reply_to_external_id or ""),
        }).encode()
        payload = await _call(self, ctx, "POST", "/reply", body, None)
        if payload is None or not payload.get("external_id"):
            self._not_wired()
        external = str(payload["external_id"])
        await _keep_note(self, ctx, account_id, external, getattr(content, "text", ""))
        effect_id = getattr(content, "extras", {}).get("effect_id")
        return EffectResult(Outcome.DONE, effect_id, external_id=external)

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        del ctx, permit, account_id, conversation_external_id, content
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()


def _covers(ctx, permit, account_id) -> bool:
    """True when the permit covers this reply. This does not construct a permit."""
    from datetime import datetime, timezone

    from kazmax.kernel.permit import Permit

    if not isinstance(permit, Permit):
        return False
    return permit.allows(
        ctx.tenant_id, "conversations.reply", "bluesky.network", str(account_id),
        datetime.now(timezone.utc),
    )


async def _call(adapter, ctx, method: str, path: str, body: bytes | None, cursor):
    """One request to the simulator. None when this adapter has no address."""
    import json
    from urllib.parse import urlsplit

    from kazmax.modules.security.ports import OutboundRequest

    client = adapter.config.get("http")
    base = str(adapter.config.get("base_url") or "").rstrip("/")
    if client is None or not base:
        return None
    parsed = urlsplit(base)
    url = f"{base}{path}"
    if cursor:
        url = f"{url}?cursor={cursor}"
    response = await client.request(ctx, OutboundRequest(
        method=method, url=url, body=body, timeout_s=10.0,
        allow_http=parsed.scheme == "http",
        allow_private=bool(adapter.config.get("allow_private", False)),
    ))
    try:
        payload = json.loads(response.body.decode())
    except (AttributeError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or getattr(response, "status", 200) >= 400:
        return None
    return payload


async def _keep_note(adapter, ctx, account_id, external_id: str, text: str) -> None:
    """Store the reply's copy. The deletion trigger clears it. No database, no row."""
    database = adapter.config.get("database")
    if database is None:
        return
    from kazmax.kernel.ids import new_id

    async def work(session):
        await session.execute(
            "insert into bluesky_notes (id, tenant_id, account_id, external_id, body) "
            "values (%s, %s, %s, %s, %s)",
            (new_id(), ctx.tenant_id, account_id, external_id, text),
        )

    await database.transaction(ctx, work)
