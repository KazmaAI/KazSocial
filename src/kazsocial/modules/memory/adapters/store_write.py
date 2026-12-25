"""Notes, interactions, facts and summaries: written behind the gates, read by consent."""

from __future__ import annotations

from kazsocial.kernel.context import ActorKind
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.memory.adapters.sensitive import find_in
from kazsocial.modules.memory.adapters.store_base import (
    DM_KINDS,
    EPISODE_PRIVATE,
    FACT_PRIVATE,
    ORG_PROVENANCE,
    PERSON_PROVENANCE,
    admit,
    content_key,
    episode,
    fact,
    phrase_key,
    refuse_forgotten_words,
    refuse_gone,
    refused,
    run,
    screen,
    usable,
    write_lock,
)
from kazsocial.modules.memory.ports import (
    MAX_LIMIT,
    MAX_TEXT,
    SUMMARY_EPISODES,
    ChangeReason,
    FactChange,
    FactStatus,
    PersonSummary,
    Provenance,
    Speaker,
    StaffNote,
)


def _limit(limit: int) -> int:
    return max(0, min(limit, MAX_LIMIT))


# -- notes ------------------------------------------------------------------

async def add_note(adapter, ctx, note: StaffNote):
    if ctx.actor.kind is not ActorKind.MEMBER or note.author != ctx.actor.id:
        raise refused("not_a_member")
    text = note.text[:MAX_TEXT]
    screen(text)
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        account = await admit(session, ctx, note.person_id, False)
        await refuse_forgotten_words(session, ctx, key, account, (text,))
        await session.execute(
            "insert into audience_notes (id, tenant_id, person_id, author_member_id, body) "
            "values (%s, %s, %s, %s, %s)",
            (note.id, ctx.tenant_id, note.person_id, note.author, text),
        )
        return note.id

    return await run(adapter, ctx, work)


async def notes(adapter, ctx, person_id):
    async def work(session):
        rows = await session.fetch_all(
            "select n.* from audience_notes n where n.tenant_id = %s and n.person_id = %s "
            "and n.deleted_at is null and not n.restricted "
            "and (n.visibility = 'workspace' or n.author_member_id = %s) "
            f"and {usable('n')} order by n.created_at desc limit %s",
            (ctx.tenant_id, person_id, ctx.actor.id, MAX_LIMIT),
        )
        return tuple(
            StaffNote(row["id"], row["person_id"], row["author_member_id"], row["body"],
                      row["created_at"], row["updated_at"])
            for row in rows
        )

    return await run(adapter, ctx, work)


# -- interactions -----------------------------------------------------------

def _clean(text: str) -> str:
    """*text* with every sentence that reveals a sensitive trait cut out, and cut to size."""
    for start, end in sorted({finding.span for finding in find_in(text)}, reverse=True):
        text = text[:start] + text[end:]
    return text.strip()[:MAX_TEXT]


async def add_episode(adapter, ctx, item):
    ours = item.kind.value in ("our_reply", "dm_out")
    if item.speaker is Speaker.THE_ORGANISATION and not (ours or item.provenance in ORG_PROVENANCE):
        raise refused("speaker")
    if item.speaker is Speaker.THE_PERSON and item.provenance not in PERSON_PROVENANCE:
        raise refused("speaker")
    if item.person_id is None and (
        item.speaker is not Speaker.THE_ORGANISATION or item.account_id is None
    ):
        raise refused("no_person")
    private = item.provenance is Provenance.PRIVATE_MESSAGE or item.kind in DM_KINDS
    # Traits are a person's. Our own post about, say, a health campaign is kept as written.
    body = item.text[:MAX_TEXT] if item.person_id is None else _clean(item.text)
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        account = item.account_id
        if item.person_id is not None:
            account = await admit(session, ctx, item.person_id, private, item.said_at)
            if item.account_id not in (None, account):
                raise refused("no_person")
        if item.content_id:
            await refuse_gone(session, ctx, account, item.content_id)
        await refuse_forgotten_words(session, ctx, key, account, (body,))
        if item.content_id:
            # The same content delivered again is the same memory.
            found = await session.fetch_value(
                "select id from memory_episodes where tenant_id = %s and account_id = %s "
                "and source_id = %s and kind = %s and person_id is not distinct from %s",
                (ctx.tenant_id, account, item.content_id, item.kind.value, item.person_id),
            )
            if found is not None:
                return found
        await session.execute(
            "insert into memory_episodes (id, tenant_id, account_id, person_id, kind, "
            "source_kind, source_id, conversation_id, occurred_at, body, body_folded, language, "
            "speaker_kind, provenance) values (%s, %s, %s, %s, %s, %s, %s, %s, "
            "least(%s, now()), %s, %s, %s, %s, %s)",
            (item.id, ctx.tenant_id, account, item.person_id, item.kind.value,
             item.provenance.value, item.content_id, item.conversation_id, item.said_at, body,
             fold(body), item.language, item.speaker.value, item.provenance.value),
        )
        return item.id

    return await run(adapter, ctx, work)


async def get_episode(adapter, ctx, episode_id):
    async def work(session):
        row = await session.fetch_one(
            "select e.* from memory_episodes e where e.tenant_id = %s and e.id = %s "
            f"and not e.restricted and {usable('e', EPISODE_PRIVATE)}",
            (ctx.tenant_id, episode_id),
        )
        if row is None:
            raise refused("not_found")
        return episode(row)

    return await run(adapter, ctx, work)


async def episodes(adapter, ctx, person_id, window, limit):
    where, params = "", [ctx.tenant_id, person_id]
    if window is not None and window.start is not None:
        where, params = where + " and e.occurred_at >= %s", [*params, window.start]
    if window is not None and window.end is not None:
        where, params = where + " and e.occurred_at <= %s", [*params, window.end]

    async def work(session):
        rows = await session.fetch_all(
            "select e.* from memory_episodes e where e.tenant_id = %s and e.person_id = %s "
            f"and not e.restricted and {usable('e', EPISODE_PRIVATE)}{where} "
            "order by e.occurred_at desc limit %s",
            (*params, _limit(limit)),
        )
        return tuple(episode(row) for row in rows)

    return await run(adapter, ctx, work)


# -- facts ------------------------------------------------------------------

def _check_fact(item) -> None:
    """What needs no database: who said it, a stated polarity, and no sensitive trait."""
    if item.person_id is None:
        raise refused("no_person")
    if item.provenance is Provenance.MODEL_READING and item.speaker is not Speaker.THE_MODEL:
        raise refused("speaker")
    if item.speaker is Speaker.THE_PERSON and item.provenance not in PERSON_PROVENANCE:
        raise refused("speaker")
    if (item.speaker in (Speaker.THE_ORGANISATION, Speaker.A_MEMBER)
            and item.provenance not in ORG_PROVENANCE):
        raise refused("speaker")
    if item.polarity is not None and not (
        item.speaker is Speaker.THE_PERSON and item.quote
        and fold(item.value) in fold(item.quote)
    ):
        raise refused("not_stated")
    screen(item.subject, item.predicate, item.value, item.quote,
           f"{item.predicate} {item.value}")


async def _insert_fact(session, ctx, item, key):
    """The new fact's id, or the id of the current fact that says the same."""
    private = item.provenance is Provenance.PRIVATE_MESSAGE
    source = None
    if item.source_ref:
        source = await session.fetch_one(
            f"select e.id, {EPISODE_PRIVATE.format(a='e')} as private, e.occurred_at from memory_episodes e "
            "where e.tenant_id = %s and e.person_id = %s and e.source_id = %s limit 1",
            (ctx.tenant_id, item.person_id, item.source_ref),
        )
        private = private or bool(source and source["private"])
    # Words said before a consent was last withdrawn are not filed again after it.
    said_at = item.valid_from or (source["occurred_at"] if source else None)
    account = await admit(session, ctx, item.person_id, private, said_at)
    if item.source_ref:
        await refuse_gone(session, ctx, account, item.source_ref)
    person_digest = await session.fetch_value(
        "select kazsocial_person_digest(%s, %s)", (ctx.tenant_id, item.person_id))
    if person_digest is not None and await session.fetch_value(
        "select exists (select 1 from forget_ledger where tenant_id = %s and keys && %s)",
        (ctx.tenant_id, [content_key(bytes(person_digest), item.predicate, item.value)]),
    ):
        raise refused("forgotten")
    value, quote = item.value[:MAX_TEXT], item.quote[:MAX_TEXT]
    await refuse_forgotten_words(session, ctx, key, account, (item.subject, value, quote))
    found = await session.fetch_value(
        "select id from memory_facts where tenant_id = %s and person_id = %s "
        "and predicate = %s and object_folded = %s and status = 'current'",
        (ctx.tenant_id, item.person_id, item.predicate, fold(value)),
    )
    if found is not None:
        return found
    await session.execute(
        "insert into memory_facts (id, tenant_id, account_id, person_id, subject, predicate, "
        "object, object_folded, topic, polarity, quote, language, provenance, speaker_kind, "
        "source_episode_id, source_ref, confidence, valid_from) values "
        "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
        "coalesce(%s, now()))",
        (item.id, ctx.tenant_id, account, item.person_id, item.subject[:200],
         item.predicate[:200], value, fold(value), item.topic.value,
         item.polarity.value if item.polarity else None, quote, item.language,
         item.provenance.value, item.speaker.value, source["id"] if source else None,
         item.source_ref, max(0.0, min(item.confidence, 1.0)), item.valid_from),
    )
    return item.id


async def add_fact(adapter, ctx, item):
    _check_fact(item)
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        return await _insert_fact(session, ctx, item, key)

    return await run(adapter, ctx, work)


async def _current(session, ctx, fact_id):
    row = await session.fetch_one(
        "select * from memory_facts where tenant_id = %s and id = %s and status = 'current' "
        "for update",
        (ctx.tenant_id, fact_id),
    )
    if row is None:
        raise refused("not_found")
    return row


async def _history(session, ctx, change: str, item: FactChange) -> None:
    await session.execute(
        "insert into memory_fact_history (id, tenant_id, fact_id, change, changed_by_kind, "
        "changed_by, reason, old_value, new_value, new_fact_id, changed_at) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (new_id(), ctx.tenant_id, item.fact_id, change, "member" if item.by else "system",
         item.by, item.reason.value, item.old_value, item.new_value, item.new_fact_id,
         item.changed_at),
    )


async def replace_fact(adapter, ctx, old_id, new, change: FactChange):
    _check_fact(new)
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        old = await _current(session, ctx, old_id)
        if old["person_id"] != new.person_id:
            raise refused("not_found")
        added = await _insert_fact(session, ctx, new, key)
        if added == old_id:
            return added
        await session.execute(
            "update memory_facts set status = 'superseded', superseded_by = %s, "
            "valid_to = greatest(valid_from, now()) where tenant_id = %s and id = %s",
            (added, ctx.tenant_id, old_id),
        )
        await _history(session, ctx, "superseded", FactChange(
            old_id, change.reason, change.changed_at, old["object"], new.value, added, change.by))
        return added

    return await run(adapter, ctx, work)


async def end_fact(adapter, ctx, fact_id, change: FactChange) -> None:
    async def work(session):
        await write_lock(session, ctx)
        old = await _current(session, ctx, fact_id)
        await session.execute(
            "update memory_facts set status = 'ended', valid_to = greatest(valid_from, now()) "
            "where tenant_id = %s and id = %s",
            (ctx.tenant_id, fact_id),
        )
        await _history(session, ctx, "retracted", FactChange(
            fact_id, change.reason, change.changed_at, old["object"], None, None, change.by))

    await run(adapter, ctx, work)


_FACTS = (
    "select f.* from memory_facts f where f.tenant_id = %s and not f.restricted "
    f"and f.status <> 'forgotten' and {usable('f', FACT_PRIVATE)}"
)


async def get_fact(adapter, ctx, fact_id):
    async def work(session):
        row = await session.fetch_one(f"{_FACTS} and f.id = %s", (ctx.tenant_id, fact_id))
        if row is None:
            raise refused("not_found")
        return fact(row)

    return await run(adapter, ctx, work)


async def facts(adapter, ctx, person_id, as_of, include_ended):
    where, params = " and f.person_id = %s", [ctx.tenant_id, person_id]
    if as_of is not None:
        where, params = where + " and f.valid_from <= %s", [*params, as_of]
        if not include_ended:
            where, params = where + " and (f.valid_to is null or f.valid_to > %s)", [*params, as_of]
    elif not include_ended:
        where += (f" and f.status = '{FactStatus.CURRENT.value}' "
                  "and (f.valid_to is null or f.valid_to > now())")

    async def work(session):
        rows = await session.fetch_all(
            f"{_FACTS}{where} order by f.created_at desc limit %s", (*params, MAX_LIMIT))
        return tuple(fact(row) for row in rows)

    return await run(adapter, ctx, work)


async def fact_history(adapter, ctx, fact_id):
    async def work(session):
        rows = await session.fetch_all(
            "select h.* from memory_fact_history h join memory_facts f "
            "on f.tenant_id = h.tenant_id and f.id = h.fact_id "
            "where h.tenant_id = %s and h.fact_id = %s and not f.restricted "
            f"and {usable('f', FACT_PRIVATE)} order by h.changed_at, h.id limit %s",
            (ctx.tenant_id, fact_id, MAX_LIMIT),
        )
        return tuple(
            FactChange(row["fact_id"], ChangeReason(row["reason"]), row["changed_at"],
                       row["old_value"], row["new_value"], row["new_fact_id"], row["changed_by"])
            for row in rows
        )

    return await run(adapter, ctx, work)


# -- summaries ----------------------------------------------------------------

async def save_summary(adapter, ctx, summary: PersonSummary):
    text = summary.text[:MAX_TEXT]
    screen(text)
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        account = await admit(session, ctx, summary.person_id, False)
        await refuse_forgotten_words(session, ctx, key, account, (text,))
        read = await session.fetch_value(
            "select least((select count(*) from memory_facts f where f.tenant_id = %s "
            "and f.person_id = %s and not f.restricted and f.status = 'current' "
            "and (f.valid_to is null or f.valid_to > now()) and f.created_at <= %s "
            f"and {usable('f', FACT_PRIVATE)}), %s) "
            "+ least((select count(*) from memory_episodes e where e.tenant_id = %s "
            "and e.person_id = %s and not e.restricted and e.occurred_at <= %s "
            f"and {usable('e', EPISODE_PRIVATE)}), %s)",
            (ctx.tenant_id, summary.person_id, summary.covers_until, MAX_LIMIT,
             ctx.tenant_id, summary.person_id, summary.covers_until, SUMMARY_EPISODES),
        )
        if read != summary.source_count:
            raise refused("sources_changed")
        version = await session.fetch_value(
            "select coalesce(max(version), 0) + 1 from memory_summaries "
            "where tenant_id = %s and person_id = %s and kind = 'person'",
            (ctx.tenant_id, summary.person_id),
        )
        await session.execute(
            "delete from memory_vectors where tenant_id = %s and owner_kind = 'summary' "
            "and owner_id in (select id from memory_summaries where tenant_id = %s "
            "and person_id = %s and kind = 'person' and not restricted)",
            (ctx.tenant_id, ctx.tenant_id, summary.person_id),
        )
        await session.execute(
            "delete from memory_summaries where tenant_id = %s and person_id = %s "
            "and kind = 'person' and not restricted",
            (ctx.tenant_id, summary.person_id),
        )
        await session.execute(
            "insert into memory_summaries (id, tenant_id, account_id, person_id, kind, "
            "period_end, body, language, source_count, version) "
            "values (%s, %s, %s, %s, 'person', %s, %s, %s, %s, %s)",
            (summary.id, ctx.tenant_id, account, summary.person_id, summary.covers_until, text,
             summary.language, summary.source_count, version),
        )
        return summary.id

    return await run(adapter, ctx, work)


async def get_summary(adapter, ctx, person_id):
    async def work(session):
        row = await session.fetch_one(
            "select s.* from memory_summaries s where s.tenant_id = %s and s.person_id = %s "
            "and s.kind = 'person' and s.body <> '' and not s.restricted "
            f"and {usable('s')} order by s.version desc limit 1",
            (ctx.tenant_id, person_id),
        )
        if row is None:
            return None
        return PersonSummary(row["id"], row["person_id"], row["body"], row["language"] or "",
                             row["period_end"], row["version"], row["source_count"] or 0)

    return await run(adapter, ctx, work)


async def stale_summaries(adapter, ctx, limit):
    async def work(session):
        rows = await session.fetch_all(
            "select distinct s.person_id from memory_summaries s where s.tenant_id = %s "
            "and s.kind = 'person' and s.person_id is not null and not s.restricted "
            f"and {usable('s')} and (s.stale "
            "or exists (select 1 from memory_facts f where f.tenant_id = s.tenant_id "
            "and f.person_id = s.person_id and f.created_at > s.period_end) "
            "or exists (select 1 from memory_episodes e where e.tenant_id = s.tenant_id "
            "and e.person_id = s.person_id and e.occurred_at > s.period_end)) limit %s",
            (ctx.tenant_id, _limit(limit)),
        )
        return tuple(row["person_id"] for row in rows)

    return await run(adapter, ctx, work)
