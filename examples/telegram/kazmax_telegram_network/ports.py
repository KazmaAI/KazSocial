"""The one record this network stores, and the port it belongs to."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazmax.kernel.base import Port
from kazmax.kernel.context import Context


@dataclass(frozen=True, slots=True)
class TelegramBot:
    """``telegram_bots``: the vault reference of one connected bot's token."""

    id: str
    tenant_id: str
    account_id: str
    token_ref: str


class TelegramPort(Port):
    """Where a bot's token reference is kept. Neither method calls Telegram."""

    @abstractmethod
    async def save_token_ref(self, ctx: Context, account_id: str, token_ref: str) -> None:
        """Keep the vault id of the token of one connected bot."""

    @abstractmethod
    async def read_token_ref(self, ctx: Context, account_id: str) -> str | None:
        """The vault id of that bot's token, or None when none is kept."""
