"""Direct messages: receive, read, reply and send, within the DM policy."""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from datetime import datetime, timedelta, timezone

from kazmax.kernel.ids import new_id
from kazmax.modules.conversations.ports import (
    ConversationStorePort,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    NetworkPerson,
    PublicationId,
    Visibility,
    is_opt_out,
)
from kazmax.modules.governor.ports import KillSwitchPort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.storage.ports import MalwareScannerPort, ObjectStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XDmEvent, XDmMessage, XMediaId, XPostRef,
    XReadOptions, XUserRef,
)
from kazmax.modules.networks.x.services.drafting import XDraftingService


class XDirectMessageService:
    """Reads and answers X direct messages. Incoming messages are outside text."""

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort, objects: ObjectStorePort, scanner: MalwareScannerPort,
        drafting: XDraftingService, outbox: OutboxPort,
        conversations: ConversationStorePort | None = None,
    ) -> None:
        self._api = api
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches
        self._objects = objects
        self._scanner = scanner
        self._drafting = drafting
        self._outbox = outbox
        self._conversations = conversations

    async def poll(self, ctx: Context, account_id: XAccountId) -> int:
        """Read new DM events; the number new."""
        store = self._conversations
        account = await store.get_account(ctx, account_id)
        current = await store.intake_cursor(ctx, account.id, "direct_messages")
        since = None if current is None or not current.cursor else XPostRef(current.cursor)
        page = await self._api.dm_events(ctx, account_id, opts=XReadOptions(since_id=since))
        interactions = []
        last = None if current is None else current.cursor
        now = datetime.now(timezone.utc)
        for event in page.items:
            if event.kind != "MessageCreate" or event.sender is None:
                continue
            handle = str(event.raw.get("handle", ""))
            tags = ()
            found = await store.find_person(ctx, account.id, str(event.sender))
            if found is not None:
                tags = found.tags
            if is_opt_out(event.text) and "never_reply" not in tags:
                tags = (*tags, "never_reply")
            person = NetworkPerson(
                id=found.id if found else new_id(), account_id=account.id, network=account.network,
                external_user_id=str(event.sender), handle=handle or str(event.sender),
                first_seen=found.first_seen if found else now, last_seen=now, tags=tags,
            )
            person_id = await store.upsert_person(ctx, person)
            interactions.append(Interaction(
                id=InteractionId(new_id()), account_id=account.id, network=account.network,
                kind="conversations.private_message", external_id=str(event.id),
                visibility=Visibility.PRIVATE, occurred_at=event.created_at or now, received_at=now,
                person_id=person_id, text=event.text, text_expires_at=now + timedelta(days=7),
            ))
            last = str(event.id)
        cursor = IntakeCursor(
            id=current.id if current else new_id(), account_id=account.id, stream="direct_messages",
            receive_via=IntakeReceive.POLLING, cursor=last, last_polled_at=now,
        )
        await store.advance_intake(ctx, cursor, tuple(interactions))
        return len(interactions)

    async def ingest(self, ctx: Context, account_id: XAccountId, event: XDmEvent) -> InteractionId | None:
        """Keep one inbound message as an interaction; None for a repeat."""
        not_wired("x.workflow.dm.ingest")

    async def start_group(
        self, ctx: Context, account_id: XAccountId, participants: Sequence[XUserRef], message: XDmMessage,
    ) -> EffectResult:
        """Start a group conversation."""
        not_wired("x.workflow.dm.group")

    async def delete(self, ctx: Context, publication_id: PublicationId) -> EffectResult:
        """Delete a private message the account sent. The row is the publication."""
        not_wired("x.workflow.dm.delete")

    async def download_media(self, ctx: Context, media_id: XMediaId) -> bytes:
        """The media of a direct message, bounded in size, for scanning and storage."""
        not_wired("x.workflow.dm.media")

    async def block_sender(
        self, ctx: Context, account_id: XAccountId, x_user: XUserRef, blocked: bool = True,
    ) -> EffectResult:
        """Block or unblock a person's DMs."""
        not_wired("x.workflow.dm.block")
