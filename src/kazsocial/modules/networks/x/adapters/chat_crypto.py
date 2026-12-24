"""End-to-end encryption for X Chat."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XChatConversationRef, XChatCryptoPort, XChatEvent, XChatMessage,
)


class XChatEndToEnd(Adapter, XChatCryptoPort):
    """X Chat end-to-end encryption. Stub: every method raises NotWired.

    X Chat's key scheme, through /2/users/public_keys and
    /2/chat/conversations/{id}/keys. Private keys stay in the vault.
    """

    option_id = "x.api.chat.e2ee"

    # -- XChatCryptoPort ---------------------------------------------------

    async def ensure_identity_key(self, ctx: Context, account_id: XAccountId) -> str:
        self._not_wired()

    async def encrypt_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        message: XChatMessage,
    ) -> Mapping[str, object]:
        self._not_wired()

    async def decrypt_event(
        self, ctx: Context, account_id: XAccountId, event: XChatEvent,
    ) -> XChatEvent:
        self._not_wired()

    async def rotate_conversation_key(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        self._not_wired()
