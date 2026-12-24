"""Moderation policies, verdicts and blocklists in Postgres.

The reads the governor needs are wired (the policies of a stage, and blocklist
matching); the other methods still raise ``NotWired`` with the class's option
id. A read that fails raises, and the governor denies.
"""

from __future__ import annotations

import re

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.text import fold
from kazsocial.modules.moderation.ports import (
    Blocklist,
    BlocklistEntry,
    BlocklistHit,
    BlocklistId,
    BlocklistKind,
    Check,
    CheckRule,
    ModerationAction,
    ModerationPolicy,
    ModerationPolicyId,
    ModerationRecord,
    ModerationResultId,
    ModerationStage,
    ModerationStorePort,
)


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _rule(item: dict) -> CheckRule:
    """One stored rule. An unknown check or action raises, so the governor denies."""
    return CheckRule(
        check=Check(str(item["check"])),
        threshold=float(item.get("threshold", 0.0)),
        action=ModerationAction(str(item.get("action", ModerationAction.FLAG.value))),
        provider_option=item.get("provider_option"),
    )


def _policy(row: dict) -> ModerationPolicy:
    return ModerationPolicy(
        id=row["id"], stage=ModerationStage(str(row["stage"])),
        rules=tuple(_rule(item) for item in row["rules"] or ()),
        workspace_id=row["workspace_id"], account_id=row["account_id"],
        languages=tuple(row["languages"] or ()),
    )


#: The match kinds the table allows (``blocklist_entries.match_kind``).
_MATCH_KINDS = ("exact", "whole_word")


def _hit_span(text: str, value: str, match_kind: str) -> tuple[int, int] | None:
    """Where *value* matches *text*, by the entry's match kind.

    An unknown kind raises, so the governor denies; it never falls back to
    another kind and silently lets the block not apply. The table allows only
    the two literal kinds, so stored text is matched as data and is never run
    as a regular expression.
    """
    if match_kind not in _MATCH_KINDS:
        raise ConfigError(
            f"Unknown blocklist match kind: {match_kind!r}. "
            f"نوع مطابقة غير معروف في قائمة الحظر: {match_kind!r}."
        )
    if not value:
        return None
    if match_kind == "exact":
        return (0, len(text)) if text == value else None
    match = re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text)
    return None if match is None else match.span()


def _hits(rows, text: str, external_user_id, domains) -> tuple[BlocklistHit, ...]:
    user = fold(str(external_user_id)) if external_user_id else ""
    folded_domains = tuple(fold(str(domain)) for domain in domains or ())
    found = []
    for row in rows:
        kind = str(row["kind"])
        value = str(row["value_folded"])
        if kind in ("users", "handles"):
            if user and value == user:
                found.append(BlocklistHit(row["id"], BlocklistKind.USERS, value))
        elif kind == "domains":
            if value in folded_domains:
                found.append(BlocklistHit(row["id"], BlocklistKind.DOMAINS, value))
        else:
            span = _hit_span(text, value, str(row["match_kind"]))
            if span is not None:
                found.append(BlocklistHit(row["id"], BlocklistKind.WORDS, value, span))
    return tuple(found)


class PostgresModerationStore(Adapter, ModerationStorePort):
    """Moderation records in Postgres.

    moderation_policies, moderation_results, blocklists and blocklist_entries,
    through the platform's DatabasePort.
    """

    option_id = "moderation.store.postgres"

    async def policies(self, ctx: Context, stage: ModerationStage | None) -> tuple[ModerationPolicy, ...]:
        stage_value = None if stage is None else stage.value

        async def work(session):
            rows = await session.fetch_all(
                "select id, stage, rules, workspace_id, account_id, languages "
                "from moderation_policies where active and stage = coalesce(%s, stage) "
                "order by created_at, id",
                (stage_value,),
            )
            return tuple(_policy(row) for row in rows)

        return await _db(self).transaction(ctx, work)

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
        async def work(session):
            return await session.fetch_all(
                "select b.id, b.kind, e.value_folded, e.match_kind from blocklists b "
                "join blocklist_entries e on e.tenant_id = b.tenant_id "
                "and e.blocklist_id = b.id where b.active "
                "order by b.created_at, b.id, e.created_at, e.id",
            )

        rows = await _db(self).transaction(ctx, work)
        return _hits(rows, folded_text or "", external_user_id, domains)
