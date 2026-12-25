"""The forget ledger, what a forget removes, retention, quality and a person's own rights.

Every removal runs in one transaction that holds the erase lock, so no write
runs beside it, and takes the words, their vectors and what was made from them.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import AsyncIterator, Mapping
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind
from kazsocial.kernel.errors import ConfigError, NotWired
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.memory.adapters.sensitive import find_in
from kazsocial.modules.memory.adapters.store_base import (
    content_key,
    digest,
    episode,
    erase_lock,
    fact,
    phrase_key,
    refused,
    run,
    screen,
    sql_digest,
)
from kazsocial.modules.memory.ports import (
    MAX_LIMIT,
    MAX_TEXT,
    ChangeReason,
    Entity,
    EntityKind,
    ErasureCounts,
    FactChange,
    ForgetEntry,
    ForgetKey,
    ForgetReason,
    ForgetScope,
    FormMatch,
    MatchForm,
    MemoryDataClass,
    PersonExport,
    PersonSummary,
    QualityCheck,
    QualityFinding,
    StaffNote,
)
from kazsocial.modules.memory.words import keyed, phrases, variants
from kazsocial.modules.privacy.ports import DataClass, DataSubject, ErasureReport, SubjectKind

#: Rows one step of a scan reads. A forget reads every row, in these steps.
_BATCH = 500
#: A network's own deletion does not wait for a legal hold.
_NETWORK = frozenset({ForgetReason.NETWORK_DELETION, ForgetReason.NETWORK_COMPLIANCE})

_SUBJECTS = {
    ForgetScope.PERSON: "audience_person", ForgetScope.FACT: "fact", ForgetScope.TEXT: "phrase",
    ForgetScope.EPISODE: "episode", ForgetScope.NOTE: "entity",
    ForgetScope.NETWORK_CONTENT: "network_post", ForgetScope.NETWORK_PERSON: "network_person",
    ForgetScope.ENTITY: "entity",
}
_PEOPLE = frozenset({ForgetScope.PERSON, ForgetScope.NETWORK_PERSON})
#: The scopes a network can take back, and what it calls their subject.
_LIFTABLE = {ForgetScope.NETWORK_CONTENT: "content", ForgetScope.NETWORK_PERSON: "person"}

#: Per table: the text a forget by text reads, and the owner kind of its vectors.
_TEXT = {
    "memory_episodes": ("coalesce(body, '')", "episode"),
    "memory_facts": ("subject || ' ' || object || ' . ' || quote", "fact"),
    "audience_notes": ("body", "note"),
    "memory_summaries": ("body", "summary"),
    "memory_entities": ("name || ' . ' || array_to_string(aliases, ' . ')", "entity"),
}
_COUNTS = {
    "memory_episodes": "episodes", "memory_facts": "facts", "audience_notes": "notes",
    "memory_summaries": "summaries", "memory_entities": "entities",
}
#: Tables that hold a person's memory, for counting, restricting and reports.
_PERSON_TABLES = ("memory_facts", "memory_episodes", "audience_notes", "memory_summaries",
                  "memory_entities")


# -- the ledger ---------------------------------------------------------------

def _entry(row) -> ForgetEntry:
    scope = ForgetScope(row["scope"])
    return ForgetEntry(
        seq=row["seq"], scope=scope, reason=ForgetReason(row["reason"]),
        keys=tuple(ForgetKey(scope, bytes(key).hex()) for key in row["keys"]),
        forms=frozenset(MatchForm(form) for form in row["forms"]),
        requested_at=row["created_at"], requested_by=row["requested_by"],
        person_id=row["person_id"], applied_at=row["applied_at"],
    )


def _key_bytes(keys) -> list[bytes]:
    return [bytes.fromhex(key.digest) for key in keys]


async def refuses(adapter, ctx, keys) -> bool:
    if not keys:
        return False

    async def work(session):
        return bool(await session.fetch_value(
            "select exists (select 1 from forget_ledger where tenant_id = %s "
            "and (keys && %s or subject_hash = any (%s)))",
            (ctx.tenant_id, _key_bytes(keys), _key_bytes(keys)),
        ))

    return await run(adapter, ctx, work)


async def append_forget(adapter, ctx, entry: ForgetEntry) -> int:
    keys = _key_bytes(entry.keys)
    if not keys:
        raise refused("not_found")

    async def work(session):
        await erase_lock(session, ctx)
        subject, extra = keys[0], []
        if entry.scope in _PEOPLE and entry.person_id is not None:
            person = await session.fetch_value(
                "select kazsocial_person_digest(%s, %s)", (ctx.tenant_id, entry.person_id))
            if person is not None:
                subject = bytes(person)
                extra.append(subject)
        elif entry.scope is ForgetScope.FACT:
            # What the fact said is refused too, so it is not filed again from the same words.
            rows = await session.fetch_all(
                "select predicate, object, kazsocial_person_digest(tenant_id, person_id) "
                "as person from memory_facts where tenant_id = %s "
                f"and {sql_digest('fact', 'id')} = any (%s)",
                (ctx.tenant_id, keys),
            )
            extra += [content_key(bytes(row["person"]), row["predicate"], row["object"])
                      for row in rows if row["person"] is not None]
        elif entry.scope is ForgetScope.EPISODE:
            rows = await session.fetch_all(
                "select source_id from memory_episodes where tenant_id = %s "
                f"and source_id is not null and {sql_digest('episode', 'id')} = any (%s)",
                (ctx.tenant_id, keys),
            )
            extra += [digest(ctx, "network_post", row["source_id"]) for row in rows]
        member = ctx.actor.kind is ActorKind.MEMBER
        return await session.fetch_value(
            "insert into forget_ledger (id, tenant_id, subject_kind, subject_hash, keys, forms, "
            "scope, person_id, reason, requested_by_kind, requested_by) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, subject_kind, subject_hash, scope) do update set "
            "keys = array(select distinct k from unnest(forget_ledger.keys || excluded.keys) k), "
            "forms = excluded.forms, reason = excluded.reason, applied_at = null, "
             "created_at = now() returning seq",
            (new_id(), ctx.tenant_id, _SUBJECTS[entry.scope], subject, keys + extra,
             sorted(form.value for form in entry.forms), entry.scope.value, entry.person_id,
             entry.reason.value, ctx.actor.kind.value,
             ctx.actor.id if member else entry.requested_by),
        )

    return await run(adapter, ctx, work)


async def pending_forgets(adapter, ctx):
    async def work(session):
        rows = await session.fetch_all(
            "select * from forget_ledger where tenant_id = %s and applied_at is null order by seq",
            (ctx.tenant_id,),
        )
        return tuple(_entry(row) for row in rows)

    return await run(adapter, ctx, work)


async def mark_applied(adapter, ctx, seq: int, counts: ErasureCounts) -> None:
    del counts  # the ledger has no column for them; the receipt holds them

    async def work(session):
        await session.execute(
            "update forget_ledger set applied_at = coalesce(applied_at, now()) "
            "where tenant_id = %s and seq = %s",
            (ctx.tenant_id, seq),
        )

    await run(adapter, ctx, work)


async def forget_entries(adapter, ctx, person_id, since):
    where, params = "", [ctx.tenant_id]
    if person_id is not None:
        where, params = where + " and person_id = %s", [*params, person_id]
    if since is not None:
        where, params = where + " and created_at >= %s", [*params, since]

    async def work(session):
        rows = await session.fetch_all(
            f"select * from forget_ledger where tenant_id = %s{where} order by seq", tuple(params))
        return tuple(_entry(row) for row in rows)

    return await run(adapter, ctx, work)


# -- removal ------------------------------------------------------------------

class _Removal:
    """One transaction's removal: what went, what a hold kept, and whose summaries to clear."""

    def __init__(self, session, ctx, holds: bool) -> None:
        self.session, self.ctx, self.holds = session, ctx, holds
        self.counts = {field.name: 0 for field in dataclasses.fields(ErasureCounts)}
        self.held = 0
        self.people: set = set()
        self.accounts: set = set()

    async def is_held(self, person_id) -> bool:
        if not self.holds:
            return False
        return bool(await self.session.fetch_value(
            "select kazsocial_legal_hold_keeps(%s, 'audience_memory', "
            "kazsocial_person_digest(%s, %s))",
            (self.ctx.tenant_id, self.ctx.tenant_id, person_id),
        ))

    async def rows(self, table: str, ids: list) -> None:
        """Delete *ids* of *table* with their vectors; a held row is kept and no longer used."""
        if not ids:
            return
        account = "null::uuid" if table == "audience_notes" else "account_id"
        found = await self.session.fetch_all(
            f"select id, person_id, {account} as account_id from {table} "
            "where tenant_id = %s and id = any (%s)",
            (self.ctx.tenant_id, ids),
        )
        going, keeping = [], []
        for row in found:
            (keeping if await self.is_held(row["person_id"]) else going).append(row)
        if keeping:
            self.held += len(keeping)
            if table != "memory_entities":
                await self.session.execute(
                    f"update {table} set restricted = true where tenant_id = %s and id = any (%s)",
                    (self.ctx.tenant_id, [row["id"] for row in keeping]),
                )
        if not going:
            return
        gone = [row["id"] for row in going]
        await self.session.execute(
            "delete from memory_vectors where tenant_id = %s and owner_kind = %s "
            "and owner_id = any (%s)",
            (self.ctx.tenant_id, _TEXT[table][1], gone),
        )
        self.counts[_COUNTS[table]] += await self.session.execute(
            f"delete from {table} where tenant_id = %s and id = any (%s)",
            (self.ctx.tenant_id, gone),
        )
        if table != "memory_summaries":
            self.people.update(row["person_id"] for row in going if row["person_id"])
            self.accounts.update(row["account_id"] for row in going if row["account_id"])

    async def person(self, person_id) -> None:
        """Everything remembered about one person."""
        tenant = self.ctx.tenant_id
        if await self.is_held(person_id):
            for table in _PERSON_TABLES[:-1]:
                self.held += await self.session.execute(
                    f"update {table} set restricted = true "
                    "where tenant_id = %s and person_id = %s",
                    (tenant, person_id),
                )
            return
        for table in _PERSON_TABLES:
            self.counts[_COUNTS[table]] += await self.session.fetch_value(
                f"select count(*) from {table} where tenant_id = %s and person_id = %s",
                (tenant, person_id),
            ) or 0
        rows = await self.session.fetch_all(
            "select account_id from memory_episodes where tenant_id = %s and person_id = %s "
            "union select account_id from memory_facts where tenant_id = %s and person_id = %s",
            (tenant, person_id, tenant, person_id),
        )
        self.accounts.update(row["account_id"] for row in rows)
        await self.session.execute(
            "select kazsocial_memory_drop_person(%s, %s)", (tenant, person_id))
        await self.session.execute(
            "delete from memory_summaries where tenant_id = %s and person_id = %s",
            (tenant, person_id),
        )

    async def finish(self) -> ErasureCounts:
        """Clear what was made from the removed rows, and vectors with no owner."""
        tenant = self.ctx.tenant_id
        for person_id in self.people:
            if not await self.is_held(person_id):
                await self.session.execute(
                    "select kazsocial_memory_blank_summaries(%s, %s)", (tenant, person_id))
        if self.accounts:
            await self.session.execute(
                "update memory_summaries set stale = true, body = '' "
                "where tenant_id = %s and person_id is null and account_id = any (%s)",
                (tenant, list(self.accounts)),
            )
        await self.session.execute(
            "delete from memory_vectors where tenant_id = %s and owner_kind = 'summary' "
            "and owner_id in (select id from memory_summaries where tenant_id = %s "
            "and body = '')",
            (tenant, tenant),
        )
        self.counts["vectors"] += await self.session.execute(_orphans("delete"), (tenant,))
        return ErasureCounts(**self.counts)


def _orphans(verb: str) -> str:
    missing = " or ".join(
        f"(v.owner_kind = '{kind}' and not exists (select 1 from {table} o "
        "where o.tenant_id = v.tenant_id and o.id = v.owner_id))"
        for table, (_, kind) in _TEXT.items()
    )
    head = "delete from memory_vectors v" if verb == "delete" else "select v.id from memory_vectors v"
    return f"{head} where v.tenant_id = %s and ({missing})"


async def _ids(session, sql: str, params: tuple) -> list:
    return [row["id"] for row in await session.fetch_all(sql, params)]


def _by_id(table: str, kind: str) -> str:
    return f"select id from {table} where tenant_id = %s and {sql_digest(kind, 'id')} = any (%s)"


async def _scan(session, ctx, table: str, account_id=None):
    """Every row of *table* with its text, in steps."""
    text = _TEXT[table][0]
    where = ""
    if account_id is not None and table != "audience_notes":
        where = " and (account_id = %s or account_id is null)"
    account = "null::uuid" if table == "audience_notes" else "account_id"
    after = None
    while True:
        params = [ctx.tenant_id, *((account_id,) if where else ())]
        step = where
        if after is not None:
            step, params = step + " and id > %s", [*params, after]
        rows = await session.fetch_all(
            f"select id, {account} as account_id, {text} as text from {table} "
            f"where tenant_id = %s{step} order by id limit %s",
            (*params, _BATCH),
        )
        for row in rows:
            yield row
        if len(rows) < _BATCH:
            return
        after = rows[-1]["id"]


async def _remove_text(removal: _Removal, key: bytes, keys: list[bytes]) -> None:
    accounts = {item for item in keys if len(item) == 16}
    wanted = set(keys) - accounts
    seen: dict[str, bool] = {}

    def reached(text: str) -> bool:
        for phrase in phrases(text):
            if phrase not in seen:
                seen[phrase] = keyed(key, phrase) in wanted
            if seen[phrase]:
                return True
        return False

    for table in _TEXT:
        ids = [
            row["id"]
            async for row in _scan(removal.session, removal.ctx, table)
            if (not accounts or row["account_id"] is None or row["account_id"].bytes in accounts)
            and reached(row["text"])
        ]
        await removal.rows(table, ids)


async def apply_forget(adapter, ctx, entry: ForgetEntry) -> ErasureCounts:
    keys = _key_bytes(entry.keys)
    scope = entry.scope
    key = None
    if entry.scope is ForgetScope.TEXT:
        key = await phrase_key(adapter, ctx)
        if key is None:
            raise ConfigError(
                "The key for forgetting words is not configured. "
                 "مفتاح نسيان الكلمات غير مهيأ.")

    async def work(session):
        await erase_lock(session, ctx)
        removal = _Removal(session, ctx, entry.reason not in _NETWORK)
        tenant = ctx.tenant_id
        in_force = keys
        if keys and scope in _LIFTABLE:
            # A deletion the network lifted after it was recorded is not applied again.
            in_force = [
                item for item in keys
                if not await session.fetch_value(
                    "select kazsocial_network_deletion_lifted(%s, %s, %s, %s)",
                    (tenant, _LIFTABLE[scope], item, entry.requested_at))
            ]
        if not keys:
            # A repair pass: what a withdrawn consent left behind goes now.
            await session.execute("select kazsocial_memory_sweep_consent(%s)", (tenant,))
        elif not in_force:
            pass
        elif entry.scope in _PEOPLE:
            people = await _ids(
                session,
                "select id from kazsocial_people_by_digest(%s, "
                "kazsocial_person_digest(%s, %s)) id "
                "union select id from kazsocial_people_by_digest(%s, %s) id "
                "union select id from kazsocial_people_by_external_digest(%s, %s) id",
                (tenant, tenant, entry.person_id, tenant, keys[0], tenant, keys),
            )
            if entry.person_id is not None and entry.person_id not in people:
                people.append(entry.person_id)
            for person_id in people:
                await removal.person(person_id)
        elif entry.scope is ForgetScope.FACT:
            # The values it replaced are its history, and go with it.
            facts = await _ids(
                session,
                "with recursive chain as ("
                f"{_by_id('memory_facts', 'fact')} union "
                "select f.id from memory_facts f join chain c on f.superseded_by = c.id "
                "where f.tenant_id = %s) select id from chain",
                (tenant, keys, tenant),
            )
            await removal.rows("memory_facts", facts)
        elif entry.scope is ForgetScope.EPISODE:
            episodes = await _ids(session, _by_id("memory_episodes", "episode"), (tenant, keys))
            await removal.rows("memory_facts", await _ids(
                session,
                "select f.id from memory_facts f join memory_episodes e "
                "on e.tenant_id = f.tenant_id and e.account_id = f.account_id "
                "and (f.source_episode_id = e.id or (f.source_ref = e.source_id "
                "and f.person_id is not distinct from e.person_id)) "
                "where e.tenant_id = %s and e.id = any (%s)",
                (tenant, episodes),
            ))
            await removal.rows("memory_episodes", episodes)
        elif entry.scope is ForgetScope.NOTE:
            await removal.rows("audience_notes", await _ids(
                session, _by_id("audience_notes", "note"), (tenant, keys)))
        elif entry.scope is ForgetScope.ENTITY:
            await removal.rows("memory_entities", await _ids(
                session, _by_id("memory_entities", "entity"), (tenant, keys)))
        elif entry.scope is ForgetScope.NETWORK_CONTENT:
            episodes = await _ids(
                session,
                "select id from memory_episodes where tenant_id = %s and source_id is not null "
                f"and {sql_digest('network_post', 'source_id')} = any (%s)",
                (tenant, keys),
            )
            await removal.rows("memory_facts", await _ids(
                session,
                "select id from memory_facts where tenant_id = %s and (source_episode_id = any (%s) "
                "or (source_ref is not null and "
                f"{sql_digest('network_post', 'source_ref')} = any (%s)))",
                (tenant, episodes, keys),
            ))
            await removal.rows("memory_episodes", episodes)
        else:
            await _remove_text(removal, key, keys)
        counts = await removal.finish()
        if not removal.held:
            await session.execute(
                "update forget_ledger set applied_at = now() where tenant_id = %s and seq = %s",
                (tenant, entry.seq),
            )
        return counts

    return await run(adapter, ctx, work)


async def preview_text_forget(adapter, ctx, text: str, account_id):
    wanted = [(form, variants(text, form)) for form in MatchForm]
    wanted = [(form, found) for form, found in wanted if found]

    async def work(session):
        matches: dict = {}
        for table in _TEXT:
            async for row in _scan(session, ctx, table, account_id):
                present = phrases(row["text"])
                for form, found in wanted:
                    hit = found & present
                    if hit:
                        count, key, example = matches.get(
                            form, (0, sorted(hit)[0], row["text"][:200]))
                        matches[form] = (count + 1, key, example)
        return tuple(
            FormMatch(form, matches[form][1], matches[form][2], matches[form][0])
            for form in MatchForm if form in matches
        )

    return await run(adapter, ctx, work)


# -- export, retention, quality -------------------------------------------------

async def export_person(adapter, ctx, person_id) -> PersonExport:
    people = adapter.config.get("people")
    if people is None:
        raise ConfigError("The people store is not configured. مخزن الأشخاص غير مهيأ.")
    person = await people.get_person(ctx, person_id)
    try:
        handles = await people.handles(ctx, person_id)
    except NotWired:
        handles = ()

    async def work(session):
        async def rows(sql: str):
            return await session.fetch_all(sql, (ctx.tenant_id, person_id))

        mine = "where tenant_id = %s and person_id = %s"
        history = await rows(
            "select h.* from memory_fact_history h join memory_facts f "
            "on f.tenant_id = h.tenant_id and f.id = h.fact_id "
            "where h.tenant_id = %s and f.person_id = %s order by h.changed_at")
        summaries = await rows(
            f"select * from memory_summaries {mine} and body <> '' order by version desc limit 1")
        return PersonExport(
            person=person, handles=handles,
            episodes=tuple(episode(r) for r in await rows(
                f"select * from memory_episodes {mine} order by occurred_at")),
            facts=tuple(fact(r) for r in await rows(
                f"select * from memory_facts {mine} order by created_at")),
            history=tuple(
                FactChange(r["fact_id"], ChangeReason(r["reason"]), r["changed_at"],
                           r["old_value"], r["new_value"], r["new_fact_id"], r["changed_by"])
                for r in history),
            notes=tuple(
                StaffNote(r["id"], r["person_id"], r["author_member_id"], r["body"],
                          r["created_at"], r["updated_at"])
                for r in await rows(f"select * from audience_notes {mine} order by created_at")),
            summary=next((
                PersonSummary(r["id"], r["person_id"], r["body"], r["language"] or "",
                              r["period_end"], r["version"], r["source_count"] or 0)
                for r in summaries), None),
            entities=tuple(
                Entity(r["id"], EntityKind(r["kind"]), r["name"], tuple(r["aliases"] or ()),
                       r["person_id"])
                for r in await rows(f"select * from memory_entities {mine}")),
            exported_at=datetime.now(timezone.utc),
        )

    return await run(adapter, ctx, work)


#: Per data class: its table and the time that ages a row.
_AGES = {
    MemoryDataClass.EPISODES: ("memory_episodes", "occurred_at"),
    MemoryDataClass.FACTS: ("memory_facts", "created_at"),
    MemoryDataClass.FACT_HISTORY: ("memory_fact_history", "changed_at"),
    MemoryDataClass.STAFF_NOTES: ("audience_notes", "created_at"),
    MemoryDataClass.SUMMARIES: ("memory_summaries", "updated_at"),
    MemoryDataClass.ENTITIES: ("memory_entities", "updated_at"),
    MemoryDataClass.VECTORS: ("memory_vectors", "updated_at"),
}


async def expire_memory(adapter, ctx, data_class: MemoryDataClass, before: datetime) -> int:
    if data_class not in _AGES:
        return 0  # profiles and handles are the conversations module's
    table, aged = _AGES[data_class]
    if table == "memory_fact_history":
        person = ("(select f.person_id from memory_facts f where f.tenant_id = t.tenant_id "
                  "and f.id = t.fact_id)")
    else:
        person = "t.person_id"

    async def work(session):
        await erase_lock(session, ctx)
        removed = await session.execute(
            f"delete from {table} where tenant_id = %s and id in ("
            f"select t.id from {table} t where t.tenant_id = %s and t.{aged} < %s "
            "and not kazsocial_legal_hold_keeps(t.tenant_id, 'audience_memory', "
            f"kazsocial_person_digest(t.tenant_id, {person})) limit %s)",
            (ctx.tenant_id, ctx.tenant_id, before, _BATCH),
        )
        await session.execute(_orphans("delete"), (ctx.tenant_id,))
        return removed

    return await run(adapter, ctx, work)


_FINDINGS = {
    QualityCheck.DUPLICATE_FACTS:
        "select id from (select id, row_number() over (partition by person_id, predicate, "
        "object_folded order by created_at, id) as n from memory_facts "
        "where tenant_id = %s and status = 'current') d where n > 1",
    QualityCheck.CONTRADICTIONS:
        "select a.id from memory_facts a join memory_facts b on b.tenant_id = a.tenant_id "
        "and b.person_id = a.person_id and b.object_folded = a.object_folded "
        "where a.tenant_id = %s and a.status = 'current' and b.status = 'current' "
        "and a.polarity = 'likes' and b.polarity = 'dislikes'",
    QualityCheck.MISSING_PROVENANCE:
        "select id from memory_facts where tenant_id = %s and source_ref is null "
        "and source_episode_id is null and speaker_kind <> 'a_member'",
    QualityCheck.WRONG_SPEAKER:
        "select id from memory_episodes where tenant_id = %s "
        "and speaker_kind = 'the_organisation' and kind not in ('our_reply', 'dm_out') "
        "and provenance not in "
        "('org_post', 'member_note', 'document', 'import', 'ticket', 'crm')",
    QualityCheck.LEDGER_BREACH:
        "select f.id from memory_facts f where f.tenant_id = %s and not f.restricted "
        "and exists (select 1 from forget_ledger l where l.tenant_id = f.tenant_id "
        "and l.subject_kind = 'audience_person' and l.applied_at is not null "
        "and l.person_id = f.person_id)",
    QualityCheck.HANDLE_KEYED:
        "select id from memory_facts where tenant_id = %s and position('@' in subject) = 1",
    QualityCheck.ORPHAN_VECTORS: _orphans("select"),
    QualityCheck.STALE_SUMMARIES:
        "select id from memory_summaries where tenant_id = %s and stale",
    QualityCheck.UNSYNCED_NETWORK_DELETIONS:
        "select id from memory_episodes where tenant_id = %s and source_id is not null "
        "and kazsocial_content_gone(tenant_id, account_id, source_id)",
}


async def quality_findings(adapter, ctx, check: QualityCheck, limit: int) -> QualityFinding:
    async def work(session):
        if check is QualityCheck.SENSITIVE_LEAK:
            rows = await session.fetch_all(
                "select id, subject || ' ' || predicate || ' ' || object || ' . ' || quote "
                "as text from memory_facts where tenant_id = %s "
                "order by created_at desc limit %s",
                (ctx.tenant_id, _BATCH),
            )
            ids = [row["id"] for row in rows if find_in(row["text"])]
        else:
            ids = await _ids(
                session, f"{_FINDINGS[check]} limit %s", (ctx.tenant_id, _BATCH))
        return QualityFinding(check, len(ids), tuple(ids[:max(0, min(limit, MAX_LIMIT))]))

    return await run(adapter, ctx, work)


# -- a person's own rights ------------------------------------------------------

async def _persons(session, ctx, subject: DataSubject) -> list:
    if subject.kind is not SubjectKind.AUDIENCE_PERSON:
        return []
    # "<network>:<id>"; an id may hold colons of its own.
    network, colon, external = subject.key.partition(":")
    if not colon:
        network, external = "", subject.key
    rows = await session.fetch_all(
        "select person_id, network from kazsocial_people_by_external(%s, %s)",
        (ctx.tenant_id, external),
    )
    rows = [row for row in rows if not network or row["network"] == network]
    if len({row["network"] for row in rows}) > 1:
        # The same number on another network is another person.
        raise refused("ambiguous")
    return [row["person_id"] for row in rows]


async def persons_of(adapter, ctx, subject) -> list:
    async def work(session):
        return await _persons(session, ctx, subject)

    return await run(adapter, ctx, work)


async def count(adapter, ctx, subject) -> list[ErasureReport]:
    async def work(session):
        people = await _persons(session, ctx, subject)
        return [
            ErasureReport(DataClass.AUDIENCE_MEMORY, table, await session.fetch_value(
                f"select count(*) from {table} where tenant_id = %s and person_id = any (%s)",
                (ctx.tenant_id, people)) or 0)
            for table in _PERSON_TABLES
        ]

    return await run(adapter, ctx, work)


async def export(adapter, ctx, subject) -> AsyncIterator[bytes]:
    lines = []
    for person_id in await persons_of(adapter, ctx, subject):
        found = await export_person(adapter, ctx, person_id)
        data = dataclasses.asdict(found)
        data["person"].pop("subject_key_hash", None)
        lines.append(json.dumps(data, ensure_ascii=False, default=str).encode() + b"\n")

    async def stream():
        for line in lines:
            yield line

    return stream()


async def erase(adapter, ctx, subject, held) -> list[ErasureReport]:
    reports = await count(adapter, ctx, subject)
    for person_id in await persons_of(adapter, ctx, subject):
        entry = ForgetEntry(
            seq=0, scope=ForgetScope.PERSON, reason=ForgetReason.PERSON_REQUEST,
            keys=(ForgetKey(ForgetScope.PERSON, digest(ctx, "person", person_id).hex()),),
            forms=frozenset(), requested_at=datetime.now(timezone.utc), person_id=person_id,
        )
        seq = await append_forget(adapter, ctx, entry)
        if DataClass.AUDIENCE_MEMORY not in held:
            await apply_forget(adapter, ctx, dataclasses.replace(entry, seq=seq))
        else:
            await restrict(adapter, ctx, subject, True)
    # A hold, named by the caller or found by the database, shows as rows still there.
    left = {report.table: report.affected for report in await count(adapter, ctx, subject)}
    return [
        ErasureReport(report.data_class, report.table,
                      max(0, report.affected - left[report.table]), left[report.table])
        for report in reports
    ]


async def rectify(adapter, ctx, subject, changes: Mapping[str, object]) -> int:
    """Each key is a fact id and its value the corrected value."""
    values = {str(key): str(value)[:MAX_TEXT] for key, value in changes.items()}
    for value in values.values():
        screen(value)
    if not values:
        return 0

    async def work(session):
        await erase_lock(session, ctx)
        people = await _persons(session, ctx, subject)
        rows = await session.fetch_all(
            "select id, object, person_id from memory_facts where tenant_id = %s "
            "and person_id = any (%s) and id::text = any (%s) for update",
            (ctx.tenant_id, people, list(values)),
        )
        for row in rows:
            value = values[str(row["id"])]
            await session.execute(
                "update memory_facts set object = %s, object_folded = %s, quote = '', "
                "polarity = null where tenant_id = %s and id = %s",
                (value, fold(value), ctx.tenant_id, row["id"]),
            )
            await session.execute(
                "insert into memory_fact_history (id, tenant_id, fact_id, change, "
                "changed_by_kind, reason, new_value) "
                "values (%s, %s, %s, 'rectified', 'dsr', 'correction', %s)",
                (new_id(), ctx.tenant_id, row["id"], value),
            )
            # The old value was wrong: it is not kept in the history either.
            await session.execute(
                "update memory_fact_history set old_value = null "
                "where tenant_id = %s and fact_id = %s",
                (ctx.tenant_id, row["id"]),
            )
            await session.execute(
                "delete from memory_vectors where tenant_id = %s and owner_kind = 'fact' "
                "and owner_id = %s",
                (ctx.tenant_id, row["id"]),
            )
        for person_id in {row["person_id"] for row in rows}:
            await session.execute(
                "select kazsocial_memory_blank_summaries(%s, %s)", (ctx.tenant_id, person_id))
        return len(rows)

    return await run(adapter, ctx, work)


async def restrict(adapter, ctx, subject, restricted: bool) -> int:
    async def work(session):
        await erase_lock(session, ctx)
        people = await _persons(session, ctx, subject)
        changed = 0
        for table in _PERSON_TABLES[:-1]:
            changed += await session.execute(
                f"update {table} set restricted = %s "
                "where tenant_id = %s and person_id = any (%s)",
                (restricted, ctx.tenant_id, people),
            )
        return changed

    return await run(adapter, ctx, work)


async def expire(adapter, ctx, data_class: DataClass, before: datetime) -> ErasureReport:
    removed = 0
    if data_class is DataClass.AUDIENCE_MEMORY:
        for memory_class in _AGES:
            removed += await expire_memory(adapter, ctx, memory_class, before)
    return ErasureReport(data_class, "memory_episodes", removed)


COVERED_TABLES = (
    "audience_notes", "memory_episodes", "memory_facts", "memory_fact_history",
    "memory_entities", "memory_entity_links", "memory_entity_merges", "memory_vectors",
    "memory_summaries",
)
