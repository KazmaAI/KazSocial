"""The send's side of a reply token: take it once, unsealed by the vault."""

from __future__ import annotations

from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.errors import ConfigError
from kazmax.modules.conversations.ports import (
    ConnectedAccountId,
    ConversationStorePort,
    InteractionId,
    ReplyToken,
    reply_token_aad,
)


async def take_reply_token(
    store: ConversationStorePort, vault: object, ctx: Context,
    account_id: ConnectedAccountId, interaction_id: InteractionId,
) -> ReplyToken:
    """The token of the message a send answers. *vault* is the SecretStorePort.

    Call it once, at the send, and put the result on ``OutgoingContent``. It
    raises when it cannot be read or unsealed, and then the token stays.
    """

    async def opened(token_id: UUID, sealed: bytes) -> str:
        if vault is None:
            raise ConfigError("No vault is configured. لا خزنة مهيأة.")
        value = await vault.open_value(  # type: ignore[attr-defined]
            ctx, sealed, aad=reply_token_aad(ctx.tenant_id, token_id),
        )
        return value.reveal()

    return await store.take_reply_token(ctx, account_id, interaction_id, opened)
