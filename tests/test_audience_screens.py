"""The people an account knows, for staff: what is routed, shown and left out."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import kazsocial
from kazsocial.api import handlers, library
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.services.audience import AudienceService
from kazsocial.modules.memory.services.summaries import SummaryService
from kazsocial.modules.memory.ports import (
    ChangeReason, Episode, EpisodeKind, Fact, FactChange, FactTopic, Provenance, Speaker,
)

ROOT = Path(kazsocial.__file__).parent


def _fact(provenance: Provenance) -> Fact:
    return Fact(
        id=new_id(), person_id=new_id(), topic=FactTopic.OTHER, subject="person",
        predicate="said", value="made up", provenance=provenance, speaker=Speaker.THE_PERSON,
        recorded_at=datetime.now(timezone.utc), source_ref="made-up-1", quote="made-up words")


def test_the_screens_have_their_routes() -> None:
    for key in (("GET", "/v1/audience"), ("GET", "/v1/audience/{id}"),
                ("POST", "/v1/memory/facts/{id}/end")):
        assert key in handlers.HANDLERS, key


# --- private words are not read by a side way --------------------------------

class _Audit:
    def __init__(self) -> None:
        self.lines: list = []

    async def record(self, ctx, entry) -> None:
        self.lines.append(entry)


class _Facts:
    def __init__(self, *facts: Fact) -> None:
        self.facts_by_id = {one.id: one for one in facts}

    async def get_fact(self, ctx, fact_id) -> Fact:
        if fact_id not in self.facts_by_id:
            raise RefusedBeforeEffect("gone", reason="not_found")
        return self.facts_by_id[fact_id]


def _asks(allowed: bool, *facts: Fact):
    async def may(ctx, member_id, permission, workspace_id) -> bool:
        return allowed and permission == "dm.view"

    deps = SimpleNamespace(may=may, audit=_Audit(), memory_store=_Facts(*facts))
    ctx = Context(TenantId(new_id()), Actor(ActorKind.MEMBER, new_id()), "test")
    return deps, SimpleNamespace(ctx=ctx)


def test_a_private_fact_has_no_value_without_the_right_to_private_messages() -> None:
    private, public = _fact(Provenance.PRIVATE_MESSAGE), _fact(Provenance.NETWORK_MENTION)
    deps, r = _asks(False)
    hidden, shown = asyncio.run(library._shown_facts(deps, r, [private, public]))
    assert (hidden.value, hidden.subject, hidden.predicate, hidden.quote) == ("", "", "", "")
    assert shown.value == "made up" and not deps.audit.lines


def test_reading_a_private_fact_with_the_right_is_audited() -> None:
    private = _fact(Provenance.PRIVATE_MESSAGE)
    deps, r = _asks(True)
    [shown] = asyncio.run(library._shown_facts(deps, r, [private]))
    assert shown.value == "made up"
    assert [(line.action, line.target_id) for line in deps.audit.lines] == [
        ("private.read", str(private.person_id))]
    deps.audit = None  # nothing to record it in: nothing is shown
    [hidden] = asyncio.run(library._shown_facts(deps, r, [private]))
    assert hidden.value == ""


def test_history_does_not_carry_a_private_value() -> None:
    private, public = _fact(Provenance.PRIVATE_MESSAGE), _fact(Provenance.MEMBER_NOTE)
    now = datetime.now(timezone.utc)
    replaced = FactChange(public.id, ChangeReason.CORRECTION, now, "open", "secret", private.id)
    gone = FactChange(public.id, ChangeReason.CORRECTION, now, "open", "secret", new_id())
    own = FactChange(private.id, ChangeReason.ENDED, now, "secret", None)
    deps, r = _asks(False, private, public)
    first, second = asyncio.run(library._shown_history(deps, r, public.id, [replaced, gone]))
    assert (first.old_value, first.new_value, second.new_value) == ("open", None, None)
    [mine] = asyncio.run(library._shown_history(deps, r, private.id, [own]))
    assert mine.old_value is None


def test_a_private_episode_has_no_text_without_the_right() -> None:
    episode = Episode(
        id=new_id(), person_id=new_id(), kind=EpisodeKind.MENTION, text="secret",
        provenance=Provenance.PRIVATE_MESSAGE, speaker=Speaker.THE_PERSON,
        said_at=datetime.now(timezone.utc))
    deps, r = _asks(False)
    [hidden] = asyncio.run(library._shown_episodes(deps, r, [episode]))
    assert hidden.text == ""


# --- the search, the menu and the links --------------------------------------

class _Session:
    def __init__(self) -> None:
        self.asked: list = []

    async def fetch_one(self, sql, params=()):
        return {"workspace_id": None, "p0": True}

    async def fetch_all(self, sql, params=()):
        self.asked.append((sql, params))
        return []

    async def fetch_value(self, sql, params=()):
        return True

    async def execute(self, sql, params=()):
        self.asked.append((sql, params))


class _Database:
    def __init__(self) -> None:
        self.session = _Session()

    async def transaction(self, ctx, work):
        return await work(self.session)


def test_the_search_asks_the_database_for_the_folded_words() -> None:
    _, r = _asks(False)
    database = _Database()
    asyncio.run(AudienceService(database).list(r.ctx, new_id(), PageRequest(), "@Sa_ra"))
    sql, params = database.session.asked[-1]
    assert "search_folded like" in sql and "%" + fold("sa\\_ra") + "%" in params


def test_a_new_name_is_folded_again() -> None:
    sql = (ROOT / "modules/conversations/migrations/0069_people_search.sql").read_text(
        encoding="utf-8")
    assert "search_folded := null" in sql and "gin_trgm_ops" in sql


def test_the_menu_asks_for_the_right_itself_and_a_conversation_has_its_address() -> None:
    routes = (ROOT / "ui/web/routes.js").read_text(encoding="utf-8")
    assert 'probe: "/v1/audience"' in routes and 'probe: "/v1/memory/facts"' in routes
    assert "/inbox?thread=" in (ROOT / "ui/web/pages/audience.js").read_text(encoding="utf-8")
    assert 'get("thread")' in (ROOT / "ui/web/pages/threads.js").read_text(encoding="utf-8")


def test_a_persons_own_export_holds_their_private_words_and_the_audit_says_so() -> None:
    deps, r = _asks(False)  # no dm.view: the file is the person's right all the same
    r.id = new_id
    data = b'{"provenance": "private_message"}\n'
    response = asyncio.run(library._export_file(deps, r, data))
    assert response.body == data
    [line] = deps.audit.lines
    assert (line.action, line.details) == ("dsr.export", {"private_words": True})


def test_a_summary_is_written_without_private_messages() -> None:
    asked = []
    episodes = [
        Episode(
            id=new_id(), person_id=new_id(), kind=kind, text=text, provenance=provenance,
            speaker=Speaker.THE_PERSON, said_at=datetime.now(timezone.utc))
        for kind, text, provenance in (
            (EpisodeKind.MENTION, "said openly", Provenance.NETWORK_MENTION),
            (EpisodeKind.DM_IN, "said privately", Provenance.PRIVATE_MESSAGE))]
    private = replace(_fact(Provenance.PRIVATE_MESSAGE), value="kept quiet")

    async def facts(ctx, person_id, as_of, include_ended):
        return (private, _fact(Provenance.NETWORK_MENTION))

    async def recent(ctx, person_id, window, limit):
        return tuple(episodes)

    async def complete(ctx, request):
        asked.append(request.messages[1].content[0].text)
        return SimpleNamespace(text="an account", refusal=None)

    async def save(ctx, summary):
        return None

    async def stored(ctx, person_id):
        return None

    service = SummaryService(
        SimpleNamespace(save_summary=save, get_summary=stored), SimpleNamespace(facts=facts),
        SimpleNamespace(episodes=recent), SimpleNamespace(complete=complete))
    _, r = _asks(False)
    summary = asyncio.run(service.summarise(r.ctx, new_id()))
    [data] = asked
    assert "said openly" in data and "made up" in data
    assert "said privately" not in data and "kept quiet" not in data
    assert summary.source_count == 2
