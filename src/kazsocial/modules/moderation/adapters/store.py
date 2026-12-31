"""Moderation policies, verdicts and blocklists in Postgres.

A read that fails raises, and the governor denies. A stored verdict names each
finding's check and place, never the text.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.kernel.ids import MemberId
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.moderation.ports import (
    Blocklist,
    BlocklistEntry,
    BlocklistHit,
    BlocklistId,
    BlocklistKind,
    BotSignals,
    Check,
    CheckResult,
    CheckRule,
    LinkKey,
    ModerationAction,
    ModerationPolicy,
    ModerationPolicyId,
    ModerationRecord,
    ModerationResultId,
    ModerationStage,
    ModerationStorePort,
    ModerationVerdict,
    Severity,
)
from kazsocial.modules.profiles.ports import option_off_in

_WEB_RISK_OPTION = "moderation.links.google_web_risk"
_WEB_RISK = "google_web_risk"


def _changed() -> RefusedBeforeEffect:
    return RefusedBeforeEffect(
        "Somebody else changed this first. Read it again. غيّره عضو آخر قبلك. اقرأه من جديد.",
        reason="changed")


async def _audit(session, ctx: Context, action: str, row_id, kind: str = "link_key") -> None:
    """One audit line in the caller's transaction. No words and no key."""
    await session.execute(
        "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
        (ctx.tenant_id, ctx.actor.kind.value, ctx.actor.id, None, action, kind,
         str(row_id), "{}", ctx.trace_id))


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


#: The subject types the table allows (``moderation_results.subject_type``).
_SUBJECTS = ("draft_version", "network_post", "private_message", "chat_message", "kb_chunk", "note")
#: The table's one word for each action. The action itself is kept beside it.
_VERDICTS = {
    ModerationAction.ALLOW: "allow", ModerationAction.BLOCK: "block",
    ModerationAction.IGNORE: "block",
}
#: The kinds and actions ``blocklists`` can hold.
_LIST_KINDS = {
    BlocklistKind.WORDS: "words", BlocklistKind.USERS: "users", BlocklistKind.DOMAINS: "domains",
}
_LIST_ACTIONS = {
    ModerationAction.BLOCK: "block", ModerationAction.REQUIRE_APPROVAL: "review",
    ModerationAction.IGNORE: "ignore",
    #: Allowed sites: a domains list alone may say this.
    ModerationAction.ALLOW: "allow",
}
#: The period the bot check counts over.
_BOT_PERIOD = timedelta(hours=24)


def _refused(en: str, ar: str) -> ConfigError:
    return ConfigError(f"{en} {ar}")


def _subject(subject_ref: str) -> tuple[str, UUID]:
    kind, _, value = subject_ref.partition(":")
    try:
        if kind in _SUBJECTS:
            return kind, UUID(value)
    except ValueError:
        pass
    raise _refused(
        "A verdict's subject is <subject type>:<id>.", "موضوع الحكم هو <نوع الموضوع>:<المعرّف>.")


def _record(row: dict) -> ModerationRecord:
    kept = row["categories"]
    verdict = ModerationVerdict(
        action=ModerationAction(kept["action"]),
        results=tuple(
            CheckResult(
                Check(item["check"]), float(item["score"]), Severity(item["severity"]),
                item["provider"], tuple((int(a), int(b)) for a, b in item["spans"]),
                item["explanation"],
            )
            for item in kept["results"]
        ),
        policy_id=row["policy_id"],
        reasons=tuple(Bilingual(en, ar) for en, ar in kept["reasons"]),
    )
    return ModerationRecord(
        id=row["id"], stage=ModerationStage(str(row["stage"])), verdict=verdict,
        at=row["created_at"], subject_ref=f"{row['subject_type']}:{row['subject_id']}",
        overridden_by=row["reviewed_by"], override_note=str(row["override_note"] or ""),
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
    spelled_domains = tuple(str(domain).casefold() for domain in domains or ())
    found = []
    for row in rows:
        kind = str(row["kind"])
        value = str(row["value_folded"])
        if kind in ("users", "handles"):
            if user and value == user:
                found.append(BlocklistHit(row["id"], BlocklistKind.USERS, value))
        elif kind == "domains":
            # An allowed site is matched as it is spelled: folding joins letters
            # that two different names differ by. A refusal folds, and catches both.
            if dict(row).get("action") == "allow":
                matched = str(row["value"]).casefold() in spelled_domains
            else:
                matched = value in folded_domains
            if matched:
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
        if any(not 0 <= rule.threshold <= 1 for rule in policy.rules):
            raise _refused("A threshold is between 0 and 1.", "العتبة بين 0 و1.")
        rules = json.dumps([
            {"check": rule.check.value, "threshold": rule.threshold, "action": rule.action.value,
             "provider_option": rule.provider_option}
            for rule in policy.rules
        ])

        async def work(session):
            row = await session.fetch_one(
                "insert into moderation_policies (id, tenant_id, workspace_id, name, stage, rules, "
                "account_id, languages) values (%s, %s, %s, %s, %s, %s::jsonb, %s, %s) "
                "on conflict (id) do update set workspace_id = excluded.workspace_id, "
                "stage = excluded.stage, rules = excluded.rules, account_id = excluded.account_id, "
                "languages = excluded.languages "
                "where moderation_policies.tenant_id = excluded.tenant_id returning id",
                (policy.id, ctx.tenant_id, policy.workspace_id, policy.stage.value,
                 policy.stage.value, rules, policy.account_id, list(policy.languages)),
            )
            if row is not None:
                await _audit(session, ctx, "moderation_policy.saved", policy.id, "moderation_policy")
            return row

        if await _db(self).transaction(ctx, work) is None:
            raise _refused("The policy was not saved.", "لم تُحفظ السياسة.")
        return policy.id

    async def record_result(self, ctx: Context, record: ModerationRecord) -> ModerationResultId:
        kind, subject = _subject(record.subject_ref)
        verdict = record.verdict
        kept = json.dumps({
            "action": verdict.action.value,
            "results": [
                {"check": item.check.value, "score": item.score, "severity": item.severity.value,
                 "provider": item.provider, "spans": item.spans, "explanation": item.explanation}
                for item in verdict.results
            ],
            "reasons": [[reason.en, reason.ar] for reason in verdict.reasons],
        }, ensure_ascii=False)
        scores = json.dumps({item.check.value: item.score for item in verdict.results})

        async def work(session):
            await session.execute(
                "insert into moderation_results (id, tenant_id, policy_id, subject_type, "
                "subject_id, stage, verdict, categories, scores, created_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)",
                (record.id, ctx.tenant_id, verdict.policy_id, kind, subject, record.stage.value,
                 _VERDICTS.get(verdict.action, "flag"), kept, scores, record.at),
            )
            if verdict.action is ModerationAction.ALLOW:
                return
            # What needs attention, in the same transaction. Never the text.
            await session.execute(
                "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb)",
                (ctx.tenant_id, new_id(), "moderation.flagged", "moderation_result",
                 str(record.id), json.dumps({
                     "result_id": str(record.id), "stage": record.stage.value,
                     "action": verdict.action.value,
                     "checks": [item.check.value for item in verdict.results
                                if item.severity is not Severity.NONE],
                     "subject_type": kind, "subject_id": str(subject),
                 })),
            )

        await _db(self).transaction(ctx, work)
        return record.id

    async def results(self, ctx: Context, subject_ref: str) -> tuple[ModerationRecord, ...]:
        kind, subject = _subject(subject_ref)

        async def work(session):
            return await session.fetch_all(
                "select id, policy_id, subject_type, subject_id, stage, categories, reviewed_by, "
                "override_note, created_at from moderation_results "
                "where subject_type = %s and subject_id = %s order by created_at, id",
                (kind, subject),
            )

        return tuple(_record(row) for row in await _db(self).transaction(ctx, work))

    async def override_result(
        self, ctx: Context, result_id: ModerationResultId, by: MemberId, note: str
    ) -> None:
        async def work(session):
            return await session.execute(
                "update moderation_results set reviewed_by = %s, reviewed_at = now(), "
                "override = case when verdict = 'allow' then 'block' else 'allow' end, "
                "override_note = %s where id = %s",
                (by, note, result_id),
            )

        if await _db(self).transaction(ctx, work) != 1:
            raise _refused("There is no such verdict.", "لا يوجد حكم كهذا.")

    async def blocklists(self, ctx: Context) -> tuple[Blocklist, ...]:
        async def work(session):
            return await session.fetch_all(
                "select id, name, kind, action, workspace_id, updated_at from blocklists where active "
                "order by created_at, id",
            )

        actions = {value: key for key, value in _LIST_ACTIONS.items()}
        kinds = {"words": BlocklistKind.WORDS, "users": BlocklistKind.USERS,
                 "handles": BlocklistKind.USERS, "domains": BlocklistKind.DOMAINS}
        return tuple(
            Blocklist(
                id=row["id"], name=str(row["name"]), kind=kinds[str(row["kind"])],
                workspace_id=row["workspace_id"], action=actions[str(row["action"])],
                version=row["updated_at"].isoformat() if row.get("updated_at") else "",
            )
            for row in await _db(self).transaction(ctx, work)
        )

    async def save_blocklist(self, ctx: Context, blocklist: Blocklist) -> BlocklistId:
        kind = _LIST_KINDS.get(blocklist.kind)
        action = _LIST_ACTIONS.get(blocklist.action)
        if action == "allow" and kind != "domains":
            raise _refused("Only a list of domains can allow.", "قائمة النطاقات وحدها تسمح.")
        if kind is None:
            raise _refused(
                "Put phrases and hashtags in a words list.", "ضع العبارات والوسوم في قائمة كلمات.")
        if action is None:
            raise _refused(
                "A blocklist blocks, asks for review or ignores.",
                "قائمة الحظر تحظر أو تطلب المراجعة أو تتجاهل.")

        async def work(session):
            if not blocklist.version:
                row = await session.fetch_one(
                    "insert into blocklists (id, tenant_id, workspace_id, name, kind, action) "
                    "values (%s, %s, %s, %s, %s, %s) on conflict (id) do nothing returning id",
                    (blocklist.id, ctx.tenant_id, blocklist.workspace_id, blocklist.name, kind,
                     action),
                )
            else:
                row = await session.fetch_one(
                    "update blocklists set workspace_id = %s, name = %s, action = %s "
                    "where tenant_id = %s and id = %s and kind = %s "
                    "and updated_at = %s::timestamptz returning id",
                    (blocklist.workspace_id, blocklist.name, action, ctx.tenant_id, blocklist.id,
                     kind, blocklist.version),
                )
            if row is not None:
                await _audit(session, ctx, "blocklist.saved", blocklist.id, "blocklist")
            return row

        if await _db(self).transaction(ctx, work) is None:
            raise _refused(
                "The list was not saved. It changed since you read it, or its kind differs.",
                "لم تُحفظ القائمة. تغيّرت بعد أن قرأتها، أو اختلف نوعها.")
        return blocklist.id

    async def add_entries(self, ctx: Context, entries: tuple[BlocklistEntry, ...]) -> int:
        if any(entry.expires_at is not None for entry in entries):
            raise _refused(
                "An entry cannot expire yet: remove it when it should end.",
                "لا تنتهي العناصر تلقائيًا بعد: احذف العنصر عند انتهائه.")
        if any(not fold(entry.value) for entry in entries):
            raise _refused("An entry is empty.", "عنصر فارغ.")

        async def work(session):
            added = 0
            for entry in entries:
                added += await session.execute(
                    "insert into blocklist_entries (id, tenant_id, blocklist_id, value, "
                    "value_folded, note, added_by) values (%s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (tenant_id, blocklist_id, value_folded) do nothing",
                    (new_id(), ctx.tenant_id, entry.list_id, entry.value, fold(entry.value),
                     entry.note or None, entry.added_by),
                )
            if added:
                await _audit(session, ctx, "blocklist.words_added", entries[0].list_id, "blocklist")
            return added

        return await _db(self).transaction(ctx, work)

    async def entries(self, ctx: Context, list_id: BlocklistId) -> tuple[str, ...]:
        async def work(session):
            return await session.fetch_all(
                "select value from blocklist_entries where tenant_id = %s and blocklist_id = %s "
                "order by created_at, id", (ctx.tenant_id, list_id),
            )

        return tuple(row["value"] for row in await _db(self).transaction(ctx, work))

    async def remove_entries(self, ctx: Context, list_id: BlocklistId, values: tuple[str, ...]) -> int:
        folded = [fold(value) for value in values]

        async def work(session):
            removed = await session.execute(
                "delete from blocklist_entries where blocklist_id = %s and value_folded = any(%s)",
                (list_id, folded),
            )
            if removed:
                await _audit(session, ctx, "blocklist.words_removed", list_id, "blocklist")
            return removed

        return await _db(self).transaction(ctx, work)

    async def delete_policy(self, ctx: Context, policy_id: ModerationPolicyId) -> None:
        await self._delete(ctx, "delete from moderation_policies where tenant_id = %s and id = %s",
                           policy_id, "moderation_policy")

    async def delete_blocklist(self, ctx: Context, list_id: BlocklistId) -> None:
        await self._delete(ctx, "delete from blocklists where tenant_id = %s and id = %s",
                           list_id, "blocklist")

    async def _delete(self, ctx: Context, statement: str, row_id, kind: str) -> None:
        """One row and its audit line, or neither."""
        async def work(session):
            if not await session.execute(statement, (ctx.tenant_id, row_id)):
                raise _refused("It is not stored.", "غير مسجّل.")
            await _audit(session, ctx, f"{kind}.removed", row_id, kind)

        await _db(self).transaction(ctx, work)

    async def match_blocklists(
        self, ctx: Context, folded_text: str, external_user_id: str | None, domains: tuple[str, ...]
    ) -> tuple[BlocklistHit, ...]:
        async def work(session):
            return await session.fetch_all(
                "select b.id, b.kind, b.action, e.value, e.value_folded, e.match_kind "
                "from blocklists b "
                "join blocklist_entries e on e.tenant_id = b.tenant_id "
                "and e.blocklist_id = b.id where b.active "
                "order by b.created_at, b.id, e.created_at, e.id",
            )

        rows = await _db(self).transaction(ctx, work)
        return _hits(rows, folded_text or "", external_user_id, domains)

    async def outgoing_rules_changed_at(self, ctx: Context) -> datetime | None:
        async def work(session):
            # The same rows check_moderation reads: active before-publish
            # policies, active lists and the entries of active lists.
            return await session.fetch_value(
                "select greatest("
                "(select max(updated_at) from moderation_policies "
                "where tenant_id = %s and stage = 'before_publish' and active), "
                "(select max(updated_at) from blocklists "
                "where tenant_id = %s and active), "
                "(select max(e.updated_at) from blocklist_entries e "
                "join blocklists b on b.tenant_id = e.tenant_id and b.id = e.blocklist_id "
                "where e.tenant_id = %s and b.active))",
                (ctx.tenant_id, ctx.tenant_id, ctx.tenant_id),
            )

        return await _db(self).transaction(ctx, work)

    async def web_risk_key(self, ctx: Context) -> LinkKey | None:
        async def work(session):
            return await session.fetch_one(
                "select api_key_ref_id, updated_at from moderation_link_keys "
                "where tenant_id = %s and service = %s", (ctx.tenant_id, _WEB_RISK))

        row = await _db(self).transaction(ctx, work)
        return None if row is None else LinkKey(row["api_key_ref_id"], row["updated_at"])

    async def web_risk_in_use(self, ctx: Context) -> UUID | None:
        async def work(session):
            if await option_off_in(session, ctx, _WEB_RISK_OPTION):
                return None
            return await session.fetch_value(
                "select api_key_ref_id from moderation_link_keys "
                "where tenant_id = %s and service = %s", (ctx.tenant_id, _WEB_RISK))

        return await _db(self).transaction(ctx, work)

    async def save_web_risk_key(self, ctx: Context, ref: UUID, version: datetime | None) -> datetime:
        async def work(session):
            if version is None:
                row = await session.fetch_one(
                    "insert into moderation_link_keys (id, tenant_id, service, api_key_ref_id) "
                    "values (%s, %s, %s, %s) on conflict (tenant_id, service) do nothing "
                    "returning id, updated_at", (new_id(), ctx.tenant_id, _WEB_RISK, ref))
            else:
                row = await session.fetch_one(
                    "update moderation_link_keys set api_key_ref_id = %s "
                    "where tenant_id = %s and service = %s and updated_at = %s "
                    "returning id, updated_at", (ref, ctx.tenant_id, _WEB_RISK, version))
            if row is None:
                raise _changed()
            await _audit(session, ctx, "moderation.web_risk.set_key", row["id"])
            return row["updated_at"]

        return await _db(self).transaction(ctx, work)

    async def remove_web_risk_key(self, ctx: Context, version: datetime) -> UUID:
        async def work(session):
            row = await session.fetch_one(
                "delete from moderation_link_keys where tenant_id = %s and service = %s "
                "and updated_at = %s returning id, api_key_ref_id",
                (ctx.tenant_id, _WEB_RISK, version))
            if row is None:
                raise _changed()
            await _audit(session, ctx, "moderation.web_risk.turn_off", row["id"])
            return row["api_key_ref_id"]

        return await _db(self).transaction(ctx, work)

    async def bot_signals(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
        interaction_id: UUID | None = None,
    ) -> BotSignals:
        since = datetime.now(timezone.utc) - _BOT_PERIOD
        asked = (ctx.tenant_id, account_id, external_user_id)

        async def work(session):
            counts = await session.fetch_one(
                "select labelled, own_account, fast_answers, turns "
                "from kazsocial_bot_counts(%s, %s, %s, %s, %s)",
                (*asked, since, interaction_id))
            said = await session.fetch_all(
                "select kazsocial_bot_texts(%s, %s, %s, %s) as text", (*asked, since))
            return counts, said

        counts, said = await _db(self).transaction(ctx, work)
        # Folded here, by the one normaliser. The words are compared and dropped.
        equal = Counter(filter(None, (fold(str(row["text"])) for row in said)))
        return BotSignals(
            labelled=bool(counts["labelled"]), own_account=bool(counts["own_account"]),
            equal_messages=max(equal.values(), default=0),
            fast_answers=int(counts["fast_answers"]), turns=int(counts["turns"]),
        )
