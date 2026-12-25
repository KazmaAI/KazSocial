"""The audience memory: consent, sensitive traits, attribution, scope, forgetting and limits.

Every person, account and word here is made up. No network and no database: the
store runs against a recording session, and the services against small fakes.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotWired, RefusedBeforeEffect
from kazsocial.kernel.options import Status
from kazsocial.modules.memory.adapters.postgres import MAX_LIMIT, MAX_TEXT, PostgresMemoryStore
from kazsocial.modules.memory.adapters.sensitive import LexiconSensitiveGuard
from kazsocial.modules.memory.options import OPTIONS
from kazsocial.modules.memory.ports import (
    Episode,
    EpisodeKind,
    Fact,
    FactCandidate,
    FactTopic,
    ForgetScope,
    MemorySearch,
    Polarity,
    Provenance,
    SensitiveTrait,
    Speaker,
)
from kazsocial.modules.memory.services.extract import FactExtractor
from kazsocial.modules.memory.services.forget import ForgetService
from kazsocial.modules.memory.services.recall import RecallService
from kazsocial.modules.memory.services.sensitive import SensitiveTraitGuard
from kazsocial.modules.memory.services.writer import MemoryWriter

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "src" / "kazsocial" / "modules"
NOW = datetime(2026, 3, 18, 12, 0, tzinfo=timezone.utc)


def _ctx() -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(ActorKind.MEMBER, uuid4()), trace_id="t")


def run(coro):
    return asyncio.run(coro)


class Session:
    """Records statements. ``answers`` maps a piece of SQL to what it returns."""

    def __init__(self, answers: dict[str, object]) -> None:
        self.answers = answers
        self.statements: list[tuple[str, tuple]] = []

    def _answer(self, sql: str, params: tuple, default: object) -> object:
        self.statements.append((sql, tuple(params)))
        for part, value in self.answers.items():
            if part in sql:
                return value
        return default

    async def execute(self, sql, params=()):
        return self._answer(sql, params, 0)

    async def fetch_all(self, sql, params=()):
        return self._answer(sql, params, [])

    async def fetch_one(self, sql, params=()):
        return self._answer(sql, params, None)

    async def fetch_value(self, sql, params=()):
        return self._answer(sql, params, None)


class Database:
    def __init__(self, answers: dict[str, object] | None = None) -> None:
        self.session = Session(answers or {})

    async def transaction(self, ctx, work, **_):
        return await work(self.session)

    def sql(self) -> str:
        return "\n".join(statement for statement, _ in self.session.statements)


def _episode(**changes) -> Episode:
    values = {
        "id": uuid4(), "person_id": uuid4(), "kind": EpisodeKind.MENTION, "text": "made-up words",
        "provenance": Provenance.NETWORK_MENTION, "speaker": Speaker.THE_PERSON, "said_at": NOW,
    }
    values.update(changes)
    return Episode(**values)


def _fact(**changes) -> Fact:
    values = {
        "id": uuid4(), "person_id": uuid4(), "topic": FactTopic.PREFERENCE, "subject": "them",
        "predicate": "likes", "value": "green tea", "provenance": Provenance.NETWORK_REPLY,
        "speaker": Speaker.THE_PERSON, "recorded_at": NOW, "quote": "I like green tea",
    }
    values.update(changes)
    return Fact(**values)


# -- sensitive traits ---------------------------------------------------------

@pytest.mark.parametrize("text, trait", [
    ("I was diagnosed with diabetes", SensitiveTrait.HEALTH),
    ("عندي مرض السكري", SensitiveTrait.HEALTH),
    ("وبالمستشفى من أمس", SensitiveTrait.HEALTH),
    ("I am a Shia Muslim", SensitiveTrait.SECT),
    ("أنا من قبيلة معروفة", SensitiveTrait.TRIBE_OR_LINEAGE),
    ("I vote for that political party", SensitiveTrait.POLITICS),
    ("I am 12 years old", SensitiveTrait.CHILDREN),
])
def test_the_lexicon_finds_a_trait_in_english_and_arabic(text, trait) -> None:
    findings = run(LexiconSensitiveGuard().find_sensitive(_ctx(), text, None))
    assert trait in {finding.trait for finding in findings}


def test_ordinary_words_hold_no_trait() -> None:
    text = "My order has not arrived, please send it to the office"
    assert run(LexiconSensitiveGuard().find_sensitive(_ctx(), text, "en")) == ()


def test_redaction_removes_the_whole_sentence() -> None:
    guard = SensitiveTraitGuard([LexiconSensitiveGuard()])
    text = "My parcel is late. I have cancer. Thank you"
    findings = run(guard.screen(_ctx(), text, "en"))
    cleaned = run(guard.without_sensitive(_ctx(), text, findings))
    assert "cancer" not in cleaned and "I have" not in cleaned
    assert "parcel is late" in cleaned and "Thank you" in cleaned


def test_a_guard_with_no_detector_fails_closed() -> None:
    with pytest.raises(ConfigError):
        run(SensitiveTraitGuard([]).screen(_ctx(), "hello", None))


def test_the_store_refuses_a_sensitive_fact_before_any_statement() -> None:
    db = Database()
    store = PostgresMemoryStore({"database": db})
    with pytest.raises(RefusedBeforeEffect):
        run(store.add_fact(_ctx(), _fact(value="my diabetes clinic", quote="")))
    assert db.session.statements == []


# -- consent and scope ----------------------------------------------------------

def test_a_write_locks_first_and_is_refused_without_consent() -> None:
    db = Database({"kazsocial_person_account": uuid4(), "kazsocial_memory_may_use": False})
    store = PostgresMemoryStore({"database": db})
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(store.add_episode(_ctx(), _episode()))
    assert refused.value.reason == "no_consent"
    assert "kazsocial_memory_write_lock" in db.session.statements[0][0]
    assert "insert into" not in db.sql()


def test_a_private_message_asks_for_the_private_consent_too() -> None:
    db = Database({"kazsocial_person_account": uuid4(), "kazsocial_memory_may_use": False})
    store = PostgresMemoryStore({"database": db})
    with pytest.raises(RefusedBeforeEffect):
        run(store.add_episode(_ctx(), _episode(
            kind=EpisodeKind.DM_IN, provenance=Provenance.PRIVATE_MESSAGE)))
    asked = [params for sql, params in db.session.statements if "kazsocial_memory_may_use" in sql]
    assert asked[0][2] is True


def test_outside_text_is_never_the_organisations_statement() -> None:
    store = PostgresMemoryStore({"database": Database()})
    with pytest.raises(RefusedBeforeEffect):
        run(store.add_episode(_ctx(), _episode(speaker=Speaker.THE_ORGANISATION)))


def test_a_long_text_is_cut() -> None:
    db = Database({"kazsocial_person_account": uuid4(), "kazsocial_memory_may_use": True})
    run(PostgresMemoryStore({"database": db}).add_episode(_ctx(), _episode(text="word " * 5000)))
    stored = [params for sql, params in db.session.statements if "insert into memory_episodes" in sql]
    assert max(len(value) for value in stored[0] if isinstance(value, str)) <= MAX_TEXT


def test_a_polarity_needs_the_persons_own_stated_words() -> None:
    store = PostgresMemoryStore({"database": Database()})
    with pytest.raises(RefusedBeforeEffect):
        run(store.add_fact(_ctx(), _fact(speaker=Speaker.THE_MODEL, polarity=Polarity.LIKES)))


def test_every_read_is_scoped_to_the_tenant_and_the_person() -> None:
    ctx, person = _ctx(), uuid4()
    db = Database()
    store = PostgresMemoryStore({"database": db})
    run(store.episodes(ctx, person, None, 10_000))
    run(store.search_meaning(ctx, MemorySearch(account_id=uuid4(), person_id=person, vector=(0.1, 0.2))))
    for sql, params in db.session.statements:
        if sql.startswith("select"):
            assert "tenant_id = %s" in sql and ctx.tenant_id in params
            assert person in params
    assert any(MAX_LIMIT in params for _, params in db.session.statements)


def test_no_database_means_no_answer() -> None:
    with pytest.raises(ConfigError):
        run(PostgresMemoryStore().notes(_ctx(), uuid4()))


# -- attribution ----------------------------------------------------------------

def test_quoted_and_forwarded_words_are_not_the_persons_own() -> None:
    extractor = FactExtractor(None)  # type: ignore[arg-type]
    text = 'I like green tea\n> I like coffee\nshe said "I like juice"\nRT @someone: I like milk'
    own = run(extractor.own_words(_ctx(), text))
    assert "green tea" in own
    assert "coffee" not in own and "juice" not in own and "milk" not in own


def test_only_their_own_words_make_it_their_statement() -> None:
    extractor = FactExtractor(None)  # type: ignore[arg-type]
    episode = _episode(text='He wrote "I like coffee"')
    candidate = FactCandidate(
        FactTopic.PREFERENCE, "them", "likes", "coffee", "I like coffee", Speaker.THE_PERSON,
        Provenance.NETWORK_MENTION, 0.9)
    assert run(extractor.speaker_of(_ctx(), candidate, episode)) is not Speaker.THE_PERSON


def test_the_quick_pass_reads_a_stated_like_in_both_languages() -> None:
    extractor = FactExtractor(None)  # type: ignore[arg-type]
    for text in ("I like green tea", "ما أحب القهوة"):
        found = run(extractor.quick_pass(_ctx(), _episode(text=text)))
        assert found and found[0].speaker is Speaker.THE_PERSON
    assert run(extractor.quick_pass(_ctx(), _episode(text="I like coffee")))[0].polarity is Polarity.LIKES
    assert run(extractor.quick_pass(_ctx(), _episode(text="ما أحب القهوة")))[0].polarity is Polarity.DISLIKES


def test_thanks_is_filler() -> None:
    extractor = FactExtractor(None)  # type: ignore[arg-type]
    assert run(extractor.is_filler(_ctx(), "شكرًا!"))
    assert run(extractor.is_filler(_ctx(), "Thanks 👍"))
    assert not run(extractor.is_filler(_ctx(), "Thanks, my order is 12 days late"))


# -- recall ---------------------------------------------------------------------

class Index:
    def __init__(self) -> None:
        self.searched: list[str] = []

    async def search_words(self, ctx, query):
        self.searched.append("words")
        return ()

    async def search_meaning(self, ctx, query):
        self.searched.append("meaning")
        return ()


class Graph:
    async def find_entities(self, ctx, folded_name, kind):
        return ()


class NoModel:
    async def embed(self, ctx, request):
        raise NotWired("model.embeddings.none")

    async def rerank(self, ctx, request):
        raise NotWired("model.rerank.none")


def test_a_missing_embedding_model_means_search_by_words() -> None:
    index = Index()
    service = RecallService(index, None, Graph(), NoModel(), NoModel())  # type: ignore[arg-type]
    result = run(service.recall(_ctx(), uuid4(), uuid4(), "where is my parcel", NOW, "UTC"))
    assert index.searched == ["words"]
    assert result.complete is False and "vector" in result.missing


@pytest.mark.parametrize("question", ["what did they say last week", "ماذا قال الأسبوع الماضي"])
def test_time_words_set_a_window(question) -> None:
    service = RecallService(None, None, None, None, None)  # type: ignore[arg-type]
    window = run(service.read_time(_ctx(), question, NOW, "Asia/Riyadh"))
    assert window is not None and window.start < window.end <= NOW
    assert window.end - window.start == timedelta(days=7)


# -- forgetting and late writes ---------------------------------------------------

class Refusing:
    async def add_episode(self, ctx, episode):
        raise RefusedBeforeEffect("Forgotten.", reason="forgotten")


def test_a_refused_write_returns_none() -> None:
    writer = MemoryWriter(
        Refusing(), None, None, None,  # type: ignore[arg-type]
        SensitiveTraitGuard([LexiconSensitiveGuard()]), None)  # type: ignore[arg-type]
    assert run(writer.record_episode(_ctx(), _episode())) is None


def test_a_forget_key_never_holds_the_text() -> None:
    class Cipher:
        async def blind_index(self, ctx, table, column, value):
            return b"k" * 32

    service = ForgetService(None, None, None, None, cipher=Cipher())  # type: ignore[arg-type]
    keys = run(service.keys_for(_ctx(), ForgetScope.TEXT, "Sample Name"))
    assert keys and all("sample" not in key.digest.lower() for key in keys)
    assert all(len(bytes.fromhex(key.digest)) == 32 for key in keys)


def test_a_text_forget_without_a_key_is_refused() -> None:
    service = ForgetService(None, None, None, None)  # type: ignore[arg-type]
    with pytest.raises(ConfigError):
        run(service.keys_for(_ctx(), ForgetScope.TEXT, "Sample Name"))


# -- the schema and the catalogue ---------------------------------------------

def test_the_database_functions_exist_for_consent_and_locks() -> None:
    privacy = (MODULES / "privacy/migrations/0005_consent_in_force.sql").read_text(encoding="utf-8")
    memory = (MODULES / "memory/migrations/0004_consent_and_locks.sql").read_text(encoding="utf-8")
    assert "function kazsocial_consent_in_force" in privacy and "withdrawn_at" in privacy
    for name in ("kazsocial_memory_may_use", "kazsocial_memory_write_lock",
                 "kazsocial_memory_erase_lock"):
        assert f"function {name}" in memory
    assert "consent_records" in memory and "initially deferred" in memory


def test_the_store_and_the_guards_are_wired() -> None:
    by_id = {option.id: option for option in OPTIONS}
    for option_id in ("memory.store.postgres", "memory.sensitive_guard.lexicon",
                      "memory.sensitive_guard.model", "memory.write.fact", "memory.recall",
                      "memory.forget.person"):
        assert by_id[option_id].status is Status.WIRED
    for option_id in ("memory.audience.list", "memory.audience.handles",
                      "memory.store.in_memory", "memory.graph.apache_age"):
        assert by_id[option_id].status is Status.STUB


def test_a_model_answer_that_cannot_be_read_is_not_a_clean_text() -> None:
    from kazsocial.modules.memory.adapters.sensitive import ModelSensitiveGuard

    class Chat:
        def __init__(self, answer):
            self.answer = answer

        async def complete(self, ctx, request):
            return type("R", (), {"text": self.answer, "structured": None})()

    clean = ModelSensitiveGuard({"chat": Chat(json.dumps({"findings": []}))})
    assert run(clean.find_sensitive(_ctx(), "hello", "en")) == ()
    with pytest.raises(RefusedBeforeEffect):
        run(ModelSensitiveGuard({"chat": Chat("not json")}).find_sensitive(_ctx(), "hello", "en"))
