"""How an organisation says its agent should speak. No database: made-up rows only."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.behaviour import defaults, hijri
from kazsocial.modules.behaviour.adapters.behaviour_store import PostgresBehaviourStore
from kazsocial.modules.behaviour.adapters.occasions import IslamicOccasions
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    DraftKind,
    EmojiPolicy,
    HashtagPolicy,
    LinkPolicy,
    Occasion,
    OccasionKind,
    ReplyLength,
    Stance,
    StanceDisclosure,
    TemplateKind,
)
from kazsocial.modules.behaviour.services.occasions import OccasionService
from kazsocial.modules.behaviour.services.profile import BehaviourService
from kazsocial.modules.behaviour.services.stances import StanceService
from kazsocial.modules.behaviour.services.style import StyleService

NOW = datetime(2026, 3, 1, tzinfo=UTC)


def run(work):
    return asyncio.run(work)


def context(kind: ActorKind = ActorKind.MEMBER) -> Context:
    return Context(TenantId(uuid4()), Actor(kind, uuid4()), "trace")


class Session:
    def __init__(self, may: bool = True) -> None:
        self.may, self.sql = may, []

    async def execute(self, sql, params=()):
        self.sql.append(sql)
        return 1

    async def fetch_value(self, sql, params=()):
        self.sql.append(sql)
        return self.may

    async def fetch_one(self, sql, params=()):
        self.sql.append(sql)
        return None

    async def fetch_all(self, sql, params=()):
        self.sql.append(sql)
        return []


class Database:
    def __init__(self, session) -> None:
        self.session = session

    async def transaction(self, ctx, work):
        return await work(self.session)


def store(session) -> PostgresBehaviourStore:
    return PostgresBehaviourStore({"database": Database(session)})


def profile(voice=None, occasions=()) -> BehaviourProfile:
    return BehaviourProfile(
        uuid4(), NOW, defaults.persona(), voice or defaults.voice(), (), defaults.styles(),
        defaults.templates(), occasions)


class Store:
    def __init__(self, stances=(), found=None) -> None:
        self.held, self.found = stances, found

    async def stances(self, ctx):
        return self.held

    async def profile(self, ctx, account_id, at):
        return self.found or replace(profile(), stances=self.held)

    async def response_templates(self, ctx, kind):
        return ()

    async def brand_voices(self, ctx):
        return (replace(defaults.voice(), occasion=OccasionKind.MOURNING, signature="m"),)

    async def confirmed_occasions(self, ctx, start, end, country):
        return ()


def test_an_organisation_that_wrote_nothing_is_careful_in_both_languages() -> None:
    found = run(store(Session()).profile(context(ActorKind.SYSTEM), uuid4(), NOW))
    assert found.persona.automation_disclosure.ar and found.voice.guidelines.en
    assert found.voice.emoji is EmojiPolicy.NONE and found.voice.hashtags is HashtagPolicy.NONE
    assert found.voice.links is LinkPolicy.NONE and found.stances == ()


def test_only_a_member_with_the_right_changes_behaviour_and_it_is_audited() -> None:
    session = Session()
    run(store(session).save_persona(context(), defaults.persona()))
    said = " ".join(session.sql)
    assert "kazsocial_member_may" in said and "set_config" in said and "kazsocial_audit_append" in said
    with pytest.raises(NotPermitted):
        run(store(Session(may=False)).save_persona(context(), defaults.persona()))
    for kind in (ActorKind.SYSTEM, ActorKind.API_KEY):
        with pytest.raises(NotPermitted):
            run(store(Session()).save_persona(context(kind), defaults.persona()))


def test_what_a_member_writes_is_limited() -> None:
    long = replace(defaults.voice(), signature="x" * 101)
    with pytest.raises(RefusedBeforeEffect):
        run(store(Session()).save_brand_voice(context(), long))


def test_every_table_change_needs_a_version_and_a_name() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules" / "behaviour"
    sql = (root / "migrations" / "0002_versions.sql").read_text(encoding="utf-8")
    for table in ("personas", "brand_voices", "stances", "reply_styles", "response_templates",
                  "behaviour_occasions"):
        assert f"after insert or update on {table}\n" in sql
    assert "kazsocial.behaviour_member" in sql and "kazsocial_refuse_change" in sql


def test_a_stance_is_found_by_folded_words_and_never_invented() -> None:
    held = Stance(uuid4(), "الرسوم", ("رسوم", "fees"), Bilingual("It is free.", "مجانية"),
                  StanceDisclosure.STATE)
    service = StanceService(Store((held,)))
    assert run(service.stance_for(context(), uuid4(), "كم الرُّسوم؟")) == held
    assert run(service.stance_for(context(), uuid4(), "What are the Fees?")) == held
    assert run(service.stance_for(context(), uuid4(), "coffee?")) is None
    assert run(service.no_opinion_reply(context(), uuid4(), Locale.AR))


def test_emoji_hashtags_links_and_words_are_checked() -> None:
    style = StyleService(Store(), None)
    voice = replace(defaults.voice(), avoided_words=("cheap", "رخيص"))
    ctx = context()
    assert run(style.check_emoji(ctx, "hello 😀", voice))
    assert run(style.check_hashtags(ctx, "#وسم", voice))
    assert run(style.check_links(ctx, "see example.com/a", voice))
    assert len(run(style.check_voice(ctx, "CHEAP والرخيص", voice))) == 2
    listed = replace(voice, links=LinkPolicy.ALLOWLIST_ONLY, link_allowlist=("example.org",))
    assert not run(style.check_links(ctx, "https://www.example.org/x", listed))
    assert run(style.check_links(ctx, "https://example.org.evil.test/x", listed))


def test_a_template_takes_only_its_blanks() -> None:
    held = defaults.templates()[0]
    held = replace(held, variables=("name",), text=Bilingual("Hello {name}", "أهلا {name}"))

    class One(Store):
        async def response_templates(self, ctx, kind):
            return (held,)

    style = StyleService(One(), None)
    said = run(style.fill_template(context(), held.id, {"name": "@a {name}"}, Locale.EN))
    assert said == "Hello a name"
    with pytest.raises(RefusedBeforeEffect):
        run(style.fill_template(context(), held.id, {}, Locale.EN))


def test_the_style_for_a_thread_is_a_thread_style() -> None:
    style = run(StyleService(Store(), None).choose_style(context(), profile(), DraftKind.THREAD))
    assert style.length is ReplyLength.THREAD


def test_hijri_dates_are_estimates_until_staff_confirm() -> None:
    assert hijri.to_date(1447, 9, 1) == date(2026, 2, 18)
    found = run(IslamicOccasions().occasions(context(), date(2026, 2, 1), date(2026, 3, 31), "KW"))
    assert {o.kind for o in found} == {OccasionKind.RAMADAN, OccasionKind.EID_AL_FITR}
    assert not any(o.confirmed for o in found)
    service = OccasionService((IslamicOccasions(),), Store())
    now = run(service.current(context(), date(2026, 2, 20), "KW"))
    assert [o.confirmed for o in now] == [False]


def test_an_unconfirmed_date_does_not_change_the_voice_but_a_confirmed_one_does() -> None:
    style = StyleService(Store(), None)
    mourning = Occasion(OccasionKind.MOURNING, Bilingual("Mourning", "حداد"), NOW.date(), NOW.date())
    expected = replace(mourning, confirmed=False)
    assert run(style.occasion_voice(context(), profile(occasions=(expected,)))) == defaults.voice()
    assert run(style.occasion_voice(context(), profile(occasions=(mourning,)))).signature == "m"


def test_the_automation_notice_is_never_missing() -> None:
    bare = replace(profile(), persona=replace(defaults.persona(), automation_disclosure=None))
    notice = run(BehaviourService(Store(found=bare)).automation_disclosure(context(), uuid4()))
    assert notice == defaults.persona().automation_disclosure
    assert run(StyleService(Store(), None).add_disclaimer(
        context(), "text", TemplateKind.DISCLAIMER, Locale.EN)) == "text"
