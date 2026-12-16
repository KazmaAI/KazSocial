"""Direct messages: receive, read, reply and send, within the DM policy."""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.kernel.paging import PageOf, PageRequest
from kazmax.modules.governor.ports import KillSwitchPort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.storage.ports import MalwareScannerPort, ObjectStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XDmConversationId, XDmEvent, XDmEventId, XDmEventRecord,
    XDmMessage, XDraftId, XDraftRecord, XUserRef,
)
from kazmax.modules.networks.x.services.drafting import XDraftingService


class XDirectMessageService:
    """Reads and answers X direct messages. Incoming messages are outside text."""

    def __init__(
        self, api: XApiPort, records: XContentRecordsPort, journal: EffectJournalPort,
        kill_switches: KillSwitchPort, objects: ObjectStorePort, scanner: MalwareScannerPort,
        drafting: XDraftingService, outbox: OutboxPort,
    ) -> None:
        self._api = api
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches
        self._objects = objects
        self._scanner = scanner
        self._drafting = drafting
        self._outbox = outbox

    async def poll(self, ctx: Context, account_id: XAccountId) -> int:
        """Read new DM events; the number new."""
        not_wired("x.workflow.dm.poll")

    async def ingest(self, ctx: Context, account_id: XAccountId, event: XDmEvent) -> XDmEventRecord | None:
        """Keep a DM event once and write dm.received; None for a repeat."""
        not_wired("x.workflow.dm.ingest")

    async def conversation(
        self, ctx: Context, conversation_id: XDmConversationId, page: PageRequest,
    ) -> PageOf[XDmEventRecord]:
        """A conversation's messages."""
        not_wired("x.workflow.dm.conversation")

    async def draft_reply(self, ctx: Context, conversation_id: XDmConversationId) -> XDraftRecord:
        """The agent drafts a reply."""
        not_wired("x.workflow.dm.draft_reply")

    async def reply(
        self, ctx: Context, conversation_id: XDmConversationId, message: XDmMessage, *,
        draft_id: XDraftId | None = None,
    ) -> EffectResult:
        """Send a reply through the effect journal."""
        not_wired("x.workflow.dm.reply")

    async def send(
        self, ctx: Context, account_id: XAccountId, recipient: XUserRef, message: XDmMessage,
    ) -> EffectResult:
        """Send a DM, only where the DM policy allows starting a conversation."""
        not_wired("x.workflow.dm.send")

    async def start_group(
        self, ctx: Context, account_id: XAccountId, participants: Sequence[XUserRef], message: XDmMessage,
    ) -> EffectResult:
        """Start a group conversation."""
        not_wired("x.workflow.dm.group")

    async def delete(self, ctx: Context, event_id: XDmEventId) -> EffectResult:
        """Delete a DM the account sent."""
        not_wired("x.workflow.dm.delete")

    async def download_media(self, ctx: Context, event_id: XDmEventId) -> bytes:
        """The media of a DM, bounded in size, for scanning and storage."""
        not_wired("x.workflow.dm.media")

    async def opt_out(self, ctx: Context, account_id: XAccountId, x_user: XUserRef) -> None:
        """Never message this person again unless they write first."""
        not_wired("x.workflow.dm.opt_out")

    async def block_sender(
        self, ctx: Context, account_id: XAccountId, x_user: XUserRef, blocked: bool = True,
    ) -> EffectResult:
        """Block or unblock a person's DMs."""
        not_wired("x.workflow.dm.block")
