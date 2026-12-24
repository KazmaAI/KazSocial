"""The network adapter. Stub methods raise NotWired. HTTP uses HttpClientPort.

Bluesky does not call this process. Intake is polling (``fetch_new``).
``fetch_new`` and ``reply`` post to ``base_url`` from configuration. There is
no documented inbound webhook header and no subscription handshake.
"""

from __future__ import annotations

import logging

from kazsocial.kernel.base import Adapter
from kazsocial.modules.conversations.ports import (
    FloorVerdict, NetworkCapabilities, NetworkFloor, NetworkId, NetworkPort, ProposedAction,
)
from kazsocial_bluesky_network.kinds import FLOORS, INTAKE
from kazsocial_bluesky_network.ports import BlueskyPort

logger = logging.getLogger(__name__)


class BlueskyNetwork(Adapter, NetworkPort, BlueskyPort):
    """A stub network. Replace NotWired in one method when you wire that call."""

    option_id = "bluesky.network"

    async def verify_webhook(self, headers, body):
        """Bluesky does not call this process. Every request is false.

        There is no documented inbound signature. An empty request and a
        request that carries a header both return false. This does not call
        Bluesky.
        """
        del headers, body
        return False

    async def publish(self, ctx, permit, account_id, content):
        del ctx, permit, account_id, content
        self._not_wired()

    async def read_note(self, ctx, note_id):
        del ctx, note_id
        self._not_wired()

    async def accept_challenge(self, query):
        """No subscription handshake is documented. The answer is closed."""
        del query
        return None

    async def capabilities(self, ctx, account_id):
        """What this network allows. No outside call. reply_window is not stated."""
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("bluesky.network"),
            public_posts=True,
            public_replies=True,
            private_messages=True,
            deletes=True,
            # TERMS.md records no page that states there is no reply window.
            reply_window=None,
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
        from kazsocial.kernel.i18n import Bilingual

        from kazsocial_bluesky_network.checks import proposal_verdicts, runtime_proposal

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
        payload = await _call(
            self, ctx, "GET", "/notifications", None, cursor, account_id=account_id,
        )
        if payload is None:
            self._not_wired()
        from datetime import datetime, timezone

        from kazsocial.modules.conversations.ports import FetchResult, ReceivedInteraction, Visibility

        items = []
        rows = payload.get("items")
        for row in rows if isinstance(rows, list) else ():
            if not _readable(row):
                continue
            items.append(ReceivedInteraction(
                network=NetworkId("bluesky.network"),
                external_account_id=row["external_account_id"],
                kind=row.get("kind") or "bluesky.mention",
                external_id=row["external_id"],
                external_user_id=row["external_user_id"],
                occurred_at=datetime.now(timezone.utc),
                visibility=Visibility.PUBLIC,
                text=row["text"],
                handle=row.get("handle") or "",
            ))
        found = payload.get("cursor")
        if not isinstance(found, str | int) or isinstance(found, bool) or found == "":
            return FetchResult(tuple(items), None)
        return FetchResult(tuple(items), str(found))

    async def finish_connect(self, ctx, state, code):
        del ctx, state, code
        self._not_wired()

    async def floors(self, ctx):
        """One NetworkFloor per declared floor. No outside call."""
        del ctx
        return tuple(NetworkFloor(item.id, item.title, ()) for item in FLOORS)

    async def lookup_person(self, ctx, account_id, external_user_id):
        del ctx, account_id, external_user_id
        self._not_wired()

    async def receive(self, headers, body):
        """Bluesky does not deliver webhooks here. Nothing is parsed."""
        del headers, body
        return ()

    async def reconcile(self, ctx, account_id, effect_id):
        del ctx, account_id, effect_id
        self._not_wired()

    async def reply(self, ctx, permit, account_id, in_reply_to_external_id, content):
        """Reply through the simulator. A permit that does not cover this raises first."""
        if ctx is None or content is None or account_id is None or not _covers(ctx, permit, account_id):
            self._not_wired()
        import json

        from kazsocial.kernel.effects import EffectResult, Outcome

        body = json.dumps({
            "text": getattr(content, "text", ""),
            "in_reply_to": str(in_reply_to_external_id or ""),
        }).encode()
        payload = await _call(
            self, ctx, "POST", "/reply", body, None, account_id=account_id, points=3,
            permit=permit,
        )
        if payload is None or not payload.get("external_id"):
            self._not_wired()
        external = str(payload["external_id"])
        try:
            await _keep_note(self, ctx, account_id, external)
        except Exception as exc:
            # The platform confirmed the reply: losing the note does not unsend it.
            logger.warning("A sent reply's note was not kept: %s", type(exc).__name__)
        effect_id = getattr(content, "extras", {}).get("effect_id")
        return EffectResult(Outcome.DONE, effect_id, external_id=external)

    async def send_private(self, ctx, permit, account_id, conversation_external_id, content):
        del ctx, permit, account_id, conversation_external_id, content
        self._not_wired()

    async def start_connect(self, ctx, workspace_id, redirect_uri):
        del ctx, workspace_id, redirect_uri
        self._not_wired()


def _readable(row: object) -> bool:
    """A notification with its ids and text as strings. Any other shape gives no item."""
    if not isinstance(row, dict):
        return False
    ids = ("external_account_id", "external_id", "external_user_id")
    if not all(isinstance(row.get(name), str) and row[name] for name in ids):
        return False
    if not isinstance(row.get("text"), str):
        return False
    return all(isinstance(row.get(name), str | None) for name in ("kind", "handle"))


def _covers(ctx, permit, account_id) -> bool:
    """True when the permit covers this reply. This does not construct a permit."""
    from datetime import datetime, timezone

    from kazsocial.kernel.permit import Permit

    if not isinstance(permit, Permit):
        return False
    return permit.allows(
        ctx.tenant_id, "conversations.reply", "bluesky.network", str(account_id),
        datetime.now(timezone.utc),
    )


async def _call(
    adapter, ctx, method: str, path: str, body: bytes | None, cursor,
    *, account_id=None, points: int = 0, permit=None,
):
    """One request to the simulator. None when this adapter has no address.

    With an account and a database, the request is counted against the
    platform's rate limits before it leaves, and the platform's own headers
    are recorded after it. A count that cannot be read refuses the send.
    """
    import json
    from urllib.parse import urlsplit

    from kazsocial.modules.security.ports import OutboundRequest
    from kazsocial_bluesky_network import limits

    client = adapter.config.get("http")
    base = str(adapter.config.get("base_url") or "").rstrip("/")
    if client is None or not base:
        return None
    if account_id is not None:
        await limits.claim(adapter, ctx, account_id, points)
    # Looked again: the permit may have ended while the send was counted.
    if permit is not None and not _covers(ctx, permit, account_id):
        from kazsocial.kernel.errors import RefusedBeforeEffect

        raise RefusedBeforeEffect(
            "The permit ran out before the send. انتهى التصريح قبل الإرسال.",
            reason="could_not_tell",
        )
    parsed = urlsplit(base)
    url = f"{base}{path}"
    if cursor:
        url = f"{url}?cursor={cursor}"
    response = await client.request(ctx, OutboundRequest(
        method=method, url=url, body=body, timeout_s=10.0,
        allow_http=parsed.scheme == "http",
        allow_private=bool(adapter.config.get("allow_private", False)),
    ))
    blocked = None
    if account_id is not None:
        blocked = await limits.absorb(adapter, ctx, account_id, getattr(response, "headers", {}))
    status = getattr(response, "status", 200)
    if status == 429:
        from kazsocial_bluesky_network.ports import RateLimited

        retry = blocked or limits.now_of(adapter) + limits.WINDOWS["requests_5_min"]
        raise RateLimited(retry)
    try:
        payload = json.loads(response.body.decode())
    except (AttributeError, UnicodeError, ValueError, RecursionError):
        return None
    if not isinstance(payload, dict) or status >= 400:
        return None
    return payload


async def _keep_note(adapter, ctx, account_id, external_id: str) -> None:
    """Note which post was ours, and none of its words. No database, no row.

    A copy of the words here would outlive them: KazSocial clears a draft when
    the message it answers is deleted or erased, and cannot clear a copy it
    does not know.
    """
    database = adapter.config.get("database")
    if database is None:
        return
    from kazsocial.kernel.ids import new_id

    async def work(session):
        await session.execute(
            "insert into bluesky_notes (id, tenant_id, account_id, external_id) "
            "values (%s, %s, %s, %s)",
            (new_id(), ctx.tenant_id, account_id, external_id),
        )

    await database.transaction(ctx, work)
