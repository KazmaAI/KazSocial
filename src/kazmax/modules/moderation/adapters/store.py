"""Moderation policies, verdicts and blocklists in Postgres.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.ids import MemberId
from kazmax.kernel.base import Adapter
from kazmax.modules.moderation.ports import (
    Blocklist,
    BlocklistEntry,
    BlocklistHit,
    BlocklistId,
    ModerationPolicy,
    ModerationPolicyId,
    ModerationRecord,
    ModerationResultId,
    ModerationStage,
    ModerationStorePort,
)


class PostgresModerationStore(Adapter, ModerationStorePort):
    """Moderation records in Postgres. Stub: every method raises NotWired.

    moderation_policies, moderation_results, blocklists and blocklist_entries, through the
    platform's DatabasePort.
    """

    option_id = "moderation.store.postgres"

    async def policies(self, ctx: Context, stage: ModerationStage | None) -> tuple[ModerationPolicy, ...]:
        self._not_wired()

    async def save_policy(self, ctx: Context, policy: ModerationPolicy) -> ModerationPolicyId:
        self._not_wired()

    async def record_result(self, ctx: Context, record: ModerationRecord) -> ModerationResultId:
        self._not_wired()

    async def results(self, ctx: Context, subject_ref: str) -> tuple[ModerationRecord, ...]:
        self._not_wired()

    async def override_result(
        self, ctx: Context, result_id: ModerationResultId, by: MemberId, note: str
    ) -> None:
        self._not_wired()

    async def blocklists(self, ctx: Context) -> tuple[Blocklist, ...]:
        self._not_wired()

    async def save_blocklist(self, ctx: Context, blocklist: Blocklist) -> BlocklistId:
        self._not_wired()

    async def add_entries(self, ctx: Context, entries: tuple[BlocklistEntry, ...]) -> int:
        self._not_wired()

    async def remove_entries(self, ctx: Context, list_id: BlocklistId, values: tuple[str, ...]) -> int:
        self._not_wired()

    async def match_blocklists(
        self, ctx: Context, folded_text: str, external_user_id: str | None, domains: tuple[str, ...]
    ) -> tuple[BlocklistHit, ...]:
        self._not_wired()
