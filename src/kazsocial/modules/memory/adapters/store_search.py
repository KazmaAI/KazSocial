"""Entities and links, and search by words and by meaning, never past one person."""

from __future__ import annotations

from kazsocial.kernel.context import ActorKind
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.text import fold
from kazsocial.modules.memory.adapters.store_base import (
    EPISODE_PRIVATE,
    FACT_PRIVATE,
    MAX_SCAN,
    admit,
    erase_lock,
    phrase_key,
    refuse_forgotten_words,
    refused,
    run,
    screen,
    usable,
    write_lock,
)
from kazsocial.modules.memory.ports import (
    MAX_LIMIT,
    Entity,
    EntityGraph,
    EntityKind,
    EntityLink,
    HitKind,
    MergeProposal,
    Provenance,
    RecallChannel,
    RecallHit,
    Speaker,
)

_ENTITY = "select n.* from memory_entities n where n.tenant_id = %s and n.merged_into is null"
_VISIBLE = usable("n")


def _entity(row) -> Entity:
    return Entity(row["id"], EntityKind(row["kind"]), row["name"], tuple(row["aliases"] or ()),
                  row["person_id"])


async def _entities(session, ctx, ids) -> dict:
    rows = await session.fetch_all(
        f"{_ENTITY} and n.id = any (%s) and {_VISIBLE}", (ctx.tenant_id, list(ids)))
    return {row["id"]: row for row in rows}


async def upsert_entity(adapter, ctx, entity: Entity):
    names = (entity.name[:200], *(alias[:200] for alias in entity.aliases[:20]))
    if not fold(names[0]):
        raise refused("not_found")
    screen(*names)
    if entity.kind is EntityKind.PERSON and entity.person_id is None:
        raise refused("no_person")
    key = await phrase_key(adapter, ctx)

    async def work(session):
        await write_lock(session, ctx)
        account = None
        if entity.person_id is not None:
            account = await admit(session, ctx, entity.person_id, False)
        await refuse_forgotten_words(session, ctx, key, account, names)
        found = await session.fetch_value(
            "select id from memory_entities where tenant_id = %s and merged_into is null "
            "and kind = %s and name_folded = %s and person_id is not distinct from %s",
            (ctx.tenant_id, entity.kind.value, fold(names[0]), entity.person_id),
        )
        if found is not None:
            await session.execute(
                "update memory_entities set aliases = array(select distinct a from "
                "unnest(aliases || %s::text[]) a) where tenant_id = %s and id = %s",
                (list(names[1:]), ctx.tenant_id, found),
            )
            return found
        await session.execute(
            "insert into memory_entities (id, tenant_id, account_id, kind, name, name_folded, "
            "person_id, aliases) values (%s, %s, %s, %s, %s, %s, %s, %s)",
            (entity.id, ctx.tenant_id, account, entity.kind.value, names[0], fold(names[0]),
             entity.person_id, list(names[1:])),
        )
        return entity.id

    return await run(adapter, ctx, work)


async def find_entities(adapter, ctx, folded_name, kind):
    where, params = "", [ctx.tenant_id, folded_name]
    if kind is not None:
        where, params = " and n.kind = %s", [*params, kind.value]

    async def work(session):
        rows = await session.fetch_all(
            f"{_ENTITY} and (n.name_folded = %s or cardinality(n.aliases) > 0){where} "
            f"and {_VISIBLE} order by n.created_at limit %s",
            (*params, MAX_SCAN),
        )
        return tuple(
            _entity(row) for row in rows
            if folded_name in {row["name_folded"], *(fold(a) for a in row["aliases"] or ())}
        )[:MAX_LIMIT]

    return await run(adapter, ctx, work)


async def link_entities(adapter, ctx, link: EntityLink) -> None:
    screen(link.relation)

    async def work(session):
        await write_lock(session, ctx)
        ends = await _entities(session, ctx, {link.from_id, link.to_id})
        if link.from_id not in ends or link.to_id not in ends:
            raise refused("not_found")
        await session.execute(
            "insert into memory_entity_links (id, tenant_id, from_entity_id, to_entity_id, "
            "relation, provenance, source_ref) values (%s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, from_entity_id, to_entity_id, relation) do nothing",
            (new_id(), ctx.tenant_id, link.from_id, link.to_id, link.relation[:200],
             link.provenance.value, link.source_ref),
        )

    await run(adapter, ctx, work)


async def neighbours(adapter, ctx, entity_id, depth) -> EntityGraph:
    async def work(session):
        seen = await _entities(session, ctx, {entity_id})
        links: dict = {}
        frontier = set(seen)
        for _ in range(max(0, min(depth, 3))):
            if not frontier:
                break
            rows = await session.fetch_all(
                "select * from memory_entity_links where tenant_id = %s "
                "and (from_entity_id = any (%s) or to_entity_id = any (%s)) limit %s",
                (ctx.tenant_id, list(frontier), list(frontier), MAX_LIMIT),
            )
            ends = {row[side] for row in rows for side in ("from_entity_id", "to_entity_id")}
            found = await _entities(session, ctx, ends - set(seen))
            seen.update(found)
            frontier = set(found)
            for row in rows:
                if row["from_entity_id"] in seen and row["to_entity_id"] in seen:
                    links[row["id"]] = EntityLink(
                        row["from_entity_id"], row["to_entity_id"], row["relation"],
                        Provenance(row["provenance"]), row["source_ref"])
        return EntityGraph(tuple(_entity(row) for row in seen.values()), tuple(links.values()))

    return await run(adapter, ctx, work)


async def propose_merge(adapter, ctx, proposal: MergeProposal):
    screen(proposal.reason)

    async def work(session):
        await write_lock(session, ctx)
        ends = await _entities(session, ctx, {proposal.keep, proposal.merge})
        if len(ends) != 2:
            raise refused("not_found")
        return await session.fetch_value(
            "insert into memory_entity_merges (id, tenant_id, keep_entity_id, merge_entity_id, "
            "score, reason) values (%s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, keep_entity_id, merge_entity_id) "
            "do update set score = excluded.score returning id",
            (proposal.id, ctx.tenant_id, proposal.keep, proposal.merge,
             max(0.0, min(proposal.score, 1.0)), proposal.reason[:500]),
        )

    return await run(adapter, ctx, work)


async def pending_merges(adapter, ctx):
    async def work(session):
        rows = await session.fetch_all(
            "select * from memory_entity_merges where tenant_id = %s and status = 'pending' "
            "order by created_at limit %s",
            (ctx.tenant_id, MAX_LIMIT),
        )
        ends = await _entities(
            session, ctx,
            {row[side] for row in rows for side in ("keep_entity_id", "merge_entity_id")})
        return tuple(
            MergeProposal(row["id"], row["keep_entity_id"], row["merge_entity_id"],
                          row["reason"] or "", float(row["score"]))
            for row in rows
            if row["keep_entity_id"] in ends and row["merge_entity_id"] in ends
        )

    return await run(adapter, ctx, work)


async def decide_merge(adapter, ctx, proposal_id, approve: bool) -> None:
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise refused("not_a_member")

    async def work(session):
        await erase_lock(session, ctx)
        row = await session.fetch_one(
            "select * from memory_entity_merges where tenant_id = %s and id = %s "
            "and status = 'pending' for update",
            (ctx.tenant_id, proposal_id),
        )
        if row is None:
            raise refused("not_found")
        if approve:
            await _merge(session, ctx, row["keep_entity_id"], row["merge_entity_id"])
        await session.execute(
            "update memory_entity_merges set status = %s, decided_by = %s, decided_at = now() "
            "where tenant_id = %s and id = %s",
            ("merged" if approve else "rejected", ctx.actor.id, ctx.tenant_id, proposal_id),
        )

    await run(adapter, ctx, work)


async def _merge(session, ctx, keep, merge) -> None:
    ends = await _entities(session, ctx, {keep, merge})
    if len(ends) != 2:
        raise refused("not_found")
    people = {ends[keep]["person_id"], ends[merge]["person_id"]} - {None}
    if len(people) > 1:
        # Two network people are one only through a consented identity link.
        raise refused("no_consent")
    links = await session.fetch_all(
        "select * from memory_entity_links where tenant_id = %s "
        "and (from_entity_id = %s or to_entity_id = %s)",
        (ctx.tenant_id, merge, merge),
    )
    for link in links:
        start = keep if link["from_entity_id"] == merge else link["from_entity_id"]
        end = keep if link["to_entity_id"] == merge else link["to_entity_id"]
        if start != end:
            await session.execute(
                "insert into memory_entity_links (id, tenant_id, from_entity_id, to_entity_id, "
                "relation, provenance, source_ref) values (%s, %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, from_entity_id, to_entity_id, relation) do nothing",
                (new_id(), ctx.tenant_id, start, end, link["relation"], link["provenance"],
                 link["source_ref"]),
            )
        await session.execute(
            "delete from memory_entity_links where tenant_id = %s and id = %s",
            (ctx.tenant_id, link["id"]),
        )
    await session.execute(
        "update memory_entities set aliases = array(select distinct a from "
        "unnest(aliases || %s::text[]) a), person_id = coalesce(person_id, %s) "
        "where tenant_id = %s and id = %s",
        ([ends[merge]["name"], *(ends[merge]["aliases"] or ())], ends[merge]["person_id"],
         ctx.tenant_id, keep),
    )
    await session.execute(
        "update memory_entities set merged_into = %s where tenant_id = %s and id = %s",
        (keep, ctx.tenant_id, merge),
    )


# -- the index ----------------------------------------------------------------

#: Per kind: its table, the text it holds, when it was said, and which rows are private.
_OWNERS = {
    HitKind.FACT: ("memory_facts", "o.subject || ' ' || o.predicate || ' ' || o.object",
                   "o.created_at", FACT_PRIVATE),
    HitKind.EPISODE: ("memory_episodes", "o.body", "o.occurred_at", EPISODE_PRIVATE),
    HitKind.SUMMARY: ("memory_summaries", "o.body", "o.period_end", "false"),
    HitKind.NOTE: ("audience_notes", "o.body", "o.created_at", "false"),
    HitKind.ENTITY: ("memory_entities", "o.name", "o.created_at", "false"),
}


def _owner_select(kind: HitKind) -> str:
    table, text, said, private = _OWNERS[kind]
    extra = "" if kind is HitKind.ENTITY else " and not o.restricted"
    if kind is HitKind.FACT:
        extra += " and o.status <> 'forgotten'"
    if kind is HitKind.NOTE:
        account = "kazsocial_person_account(o.tenant_id, o.person_id)"
        extra += " and o.deleted_at is null"
    else:
        account = "o.account_id"
    columns = {
        HitKind.FACT: "o.provenance, o.speaker_kind",
        HitKind.EPISODE: "o.provenance, o.speaker_kind",
        HitKind.NOTE: "'member_note' as provenance, 'a_member' as speaker_kind",
    }.get(kind, "'model_reading' as provenance, 'the_model' as speaker_kind")
    return (
        f"select o.id, o.person_id, {account} as account_id, {text} as body, {said} as said_at, "
        f"{columns} from {table} o where o.tenant_id = %s and {usable('o', private)}{extra}"
    )


def _hit(kind, row, score: float, channel: RecallChannel) -> RecallHit:
    return RecallHit(kind, row["id"], row["body"], score, frozenset({channel}),
                     Provenance(row["provenance"]), Speaker(row["speaker_kind"]),
                     row["said_at"], row["person_id"])


async def index_items(adapter, ctx, items) -> None:
    wanted = [item for item in items[:MAX_LIMIT] if item.vector and item.embedding_model]
    if not wanted:
        return

    async def work(session):
        await write_lock(session, ctx)
        for item in wanted:
            # The row the index describes decides the words, the account and the person,
            # so nothing erased comes back through it.
            owner = await session.fetch_one(
                f"{_owner_select(item.kind)} and o.id = %s", (ctx.tenant_id, item.id))
            if owner is None or not owner["body"]:
                continue
            await session.execute(
                "insert into memory_vectors (id, tenant_id, owner_kind, owner_id, account_id, "
                "person_id, body, body_folded, language, said_at, model, dimensions, embedding) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector) "
                "on conflict (tenant_id, owner_kind, owner_id, model) do update set "
                "body = excluded.body, body_folded = excluded.body_folded, "
                "dimensions = excluded.dimensions, embedding = excluded.embedding",
                (new_id(), ctx.tenant_id, item.kind.value, item.id, owner["account_id"],
                 owner["person_id"], owner["body"], fold(owner["body"]), item.language,
                 owner["said_at"], item.embedding_model, len(item.vector),
                 _vector(item.vector)),
            )

    await run(adapter, ctx, work)


def _vector(values) -> str:
    return "[" + ",".join(repr(float(value)) for value in values) + "]"


async def _owners(session, ctx, kind, query, ids=None) -> list:
    """This account's and this person's rows of one kind that may be recalled."""
    sql = _owner_select(kind) + " and o.person_id is not distinct from %s"
    params = [ctx.tenant_id, query.person_id]
    if query.person_id is None:
        # With no person, only the organisation's own statements: never another person's.
        if kind not in (HitKind.FACT, HitKind.EPISODE):
            return []
        sql += " and o.speaker_kind = 'the_organisation'"
    if kind is HitKind.NOTE:
        sql += (" and kazsocial_person_account(o.tenant_id, o.person_id) = %s "
                "and (o.visibility = 'workspace' or o.author_member_id = %s)")
        params += [query.account_id, ctx.actor.id]
    else:
        sql += " and o.account_id = %s"
        params.append(query.account_id)
    if kind is HitKind.FACT:
        if query.as_of is not None:
            sql += " and o.valid_from <= %s"
            params.append(query.as_of)
            if not query.include_ended:
                sql += " and (o.valid_to is null or o.valid_to > %s)"
                params.append(query.as_of)
        elif not query.include_ended:
            sql += " and o.status = 'current' and (o.valid_to is null or o.valid_to > now())"
    said = _OWNERS[kind][2]
    if query.window is not None and query.window.start is not None:
        sql += f" and {said} >= %s"
        params.append(query.window.start)
    if query.window is not None and query.window.end is not None:
        sql += f" and {said} <= %s"
        params.append(query.window.end)
    if ids is not None:
        sql += " and o.id = any (%s)"
        params.append(ids)
    return await session.fetch_all(f"{sql} order by {said} desc limit %s", (*params, MAX_SCAN))


async def search_words(adapter, ctx, query):
    terms = tuple(fold(term) for term in query.terms if fold(term))
    if not terms:
        return ()

    async def work(session):
        hits = []
        for kind in sorted(query.kinds - {HitKind.ENTITY}, key=str):
            for row in await _owners(session, ctx, kind, query):
                body = fold(row["body"] or "")
                score = sum(term in body for term in terms) / len(terms)
                if score:
                    hits.append(_hit(kind, row, score, RecallChannel.FULL_TEXT))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return tuple(hits[:max(0, min(query.limit, MAX_LIMIT))])

    return await run(adapter, ctx, work)


async def search_meaning(adapter, ctx, query):
    if not query.vector:
        return ()
    vector = _vector(query.vector)
    kinds = sorted(kind.value for kind in query.kinds - {HitKind.ENTITY})

    async def work(session):
        rows = await session.fetch_all(
            "select owner_kind, owner_id, embedding <=> %s::vector as distance "
            "from memory_vectors where tenant_id = %s and account_id = %s "
            "and person_id is not distinct from %s and dimensions = %s "
            "and model = coalesce(nullif(%s, ''), model) and owner_kind = any (%s) "
            "order by distance limit %s",
            (vector, ctx.tenant_id, query.account_id, query.person_id, len(query.vector),
             query.embedding_model, kinds, max(0, min(query.limit, MAX_LIMIT))),
        )
        distances = {(row["owner_kind"], row["owner_id"]): float(row["distance"]) for row in rows}
        hits = []
        for kind in {HitKind(row["owner_kind"]) for row in rows}:
            ids = [owner for name, owner in distances if name == kind.value]
            for row in await _owners(session, ctx, kind, query, ids):
                hits.append(_hit(kind, row, 1.0 - distances[(kind.value, row["id"])],
                                 RecallChannel.VECTOR))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return tuple(hits)

    return await run(adapter, ctx, work)


async def drop_from_index(adapter, ctx, kind: HitKind, ids) -> int:
    async def work(session):
        return await session.execute(
            "delete from memory_vectors where tenant_id = %s and owner_kind = %s "
            "and owner_id = any (%s)",
            (ctx.tenant_id, kind.value, list(ids)),
        )

    return await run(adapter, ctx, work)


