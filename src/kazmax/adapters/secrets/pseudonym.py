"""Keyed pseudonyms for the audience."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from kazmax.core.context import Context
from kazmax.ports.base import Adapter
from kazmax.ports.privacy import DataSubject, PseudonymiserPort


class HmacPseudonymiser(Adapter, PseudonymiserPort):
    """Keyed pseudonyms (HMAC-SHA256). Stub: every method raises NotWired.

    HMAC-SHA256 of the X user id under the tenant's pseudonym key from key management, encoded in base32.
    """

    option_id = "privacy.pseudonymise.hmac"

    async def pseudonym(self, ctx: Context, subject: DataSubject) -> str:
        self._not_wired()

    async def matches(self, ctx: Context, pseudonym: str, subject: DataSubject) -> bool:
        self._not_wired()

    async def rotate_key(self, ctx: Context) -> int:
        self._not_wired()

    async def pseudonymise_rows(
        self, ctx: Context, rows: Sequence[Mapping[str, object]]
    ) -> list[dict[str, object]]:
        self._not_wired()
