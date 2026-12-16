"""Direct messages: receive, read, reply and send, within the DM policy."""

from __future__ import annotations

from collections.abc import Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.modules.conversations.ports import InteractionId, PublicationId
from kazmax.modules.governor.ports import KillSwitchPort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.storage.ports import MalwareScannerPort, ObjectStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XContentRecordsPort, XDmEvent, XDmMessage, XMediaId, XUserRef,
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
