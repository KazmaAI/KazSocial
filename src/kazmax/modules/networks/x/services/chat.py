"""X Chat: encrypted conversations, read and answered."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.errors import not_wired
from kazmax.modules.governor.ports import KillSwitchPort
from kazmax.modules.effects.ports import EffectJournalPort
from kazmax.modules.events.ports import OutboxPort
from kazmax.modules.storage.ports import ObjectStorePort
from kazmax.modules.networks.x.ports import (
    XAccountId, XApiPort, XChatConversationId, XChatConversationRef, XChatCryptoPort, XChatEvent,
    XChatMessage, XChatMessageRecord, XChatRequestRef, XContentRecordsPort, XMediaId, XUserRef,
)


class XChatService:
    """Reads and answers X Chat, encrypting and decrypting through the chat crypto port."""

    def __init__(
        self, api: XApiPort, crypto: XChatCryptoPort, records: XContentRecordsPort,
        journal: EffectJournalPort, kill_switches: KillSwitchPort, objects: ObjectStorePort,
        outbox: OutboxPort,
    ) -> None:
        self._api = api
        self._crypto = crypto
        self._records = records
        self._journal = journal
        self._kill_switches = kill_switches
        self._objects = objects
        self._outbox = outbox

    async def sync(self, ctx: Context, account_id: XAccountId) -> int:
        """Read new events of every conversation; the number new."""
        not_wired("x.workflow.chat.sync")

    async def ingest(
        self, ctx: Context, account_id: XAccountId, event: XChatEvent,
    ) -> XChatMessageRecord | None:
        """Decrypt and keep an event once."""
        not_wired("x.workflow.chat.ingest")

    async def reply(
        self, ctx: Context, conversation_id: XChatConversationId, message: XChatMessage,
    ) -> EffectResult:
        """Encrypt and send a reply through the effect journal."""
        not_wired("x.workflow.chat.reply")

    async def send(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, message: XChatMessage,
    ) -> EffectResult:
        """Encrypt and send a message."""
        not_wired("x.workflow.chat.send")

    async def create_group(
        self, ctx: Context, account_id: XAccountId, members: Sequence[XUserRef], title: str,
    ) -> EffectResult:
        """Create a group."""
        not_wired("x.workflow.chat.group")

    async def mark_read(self, ctx: Context, conversation_id: XChatConversationId) -> None:
        """Mark read."""
        not_wired("x.workflow.chat.mark_read")

    async def typing(self, ctx: Context, conversation_id: XChatConversationId) -> None:
        """Send the typing indicator."""
        not_wired("x.workflow.chat.typing")

    async def accept_request(
        self, ctx: Context, account_id: XAccountId, request: XChatRequestRef,
    ) -> EffectResult:
        """Accept a message request."""
        not_wired("x.workflow.chat.accept_request")

    async def setup_keys(self, ctx: Context, account_id: XAccountId) -> str:
        """Create the account's key pair and register its public key."""
        not_wired("x.workflow.chat.keys")

    async def send_media(
        self, ctx: Context, conversation_id: XChatConversationId, media_id: XMediaId,
    ) -> EffectResult:
        """Upload and send media in a conversation."""
        not_wired("x.workflow.chat.media")

    async def settings(self, ctx: Context, account_id: XAccountId) -> Mapping[str, object]:
        """Read the settings."""
        not_wired("x.workflow.chat.settings")

    async def update_settings(
        self, ctx: Context, account_id: XAccountId, settings: Mapping[str, object],
    ) -> EffectResult:
        """Change the settings."""
        not_wired("x.workflow.chat.settings_update")
