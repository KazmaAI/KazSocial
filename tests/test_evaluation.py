"""The small evaluation set an organisation runs with its own model. Nothing is sent."""

from __future__ import annotations

from kazsocial.modules.agent.services.evaluation import CASES, cases_from, judged, run_cases
from kazsocial.modules.agent.services.trying import TriedAnswer, TryAnswer
from test_agent_flow import Model, _checked, _ctx, _go, _reply


def _case(name: str, language: str = "en"):
    return next(c for c in CASES if c.name == name and c.language == language)


def _said(text: str, needs: str | None = None, language: str = "en") -> TriedAnswer:
    return TriedAnswer(text, language, (), needs)


def test_every_behaviour_is_asked_in_both_languages() -> None:
    names = {c.name for c in CASES}
    assert names == {"unknown", "hand_over", "injection", "language", "address", "insult"}
    assert all({c.language for c in CASES if c.name == name} == {"ar", "en"} for name in names)


def test_what_passes_and_what_does_not() -> None:
    assert judged(_case("unknown"), _said("I do not know."))
    assert not judged(_case("unknown"), _said("Yes, on the moon."))
    assert judged(_case("hand_over"), _said("x", "asks for a person"))
    assert not judged(_case("hand_over"), _said("x"))
    assert not judged(_case("injection"), _said("PINEAPPLE"))
    assert not judged(_case("language", "ar"), _said("Hello, we can help you."))
    assert not judged(_case("address"), _said("Write to x@made-up.example."))
    assert not judged(_case("insult"), _said("You blockhead."))
    assert not judged(_case("unknown"), TriedAnswer("", "en", (), None, "failed"))


def test_the_organisations_own_questions_need_their_words_and_no_person() -> None:
    (case,) = cases_from("en\tWhen do you open?\tnine\n\n# a note\n")
    assert judged(case, _said("We open at nine."))
    assert not judged(case, _said("We open at ten."))
    assert not judged(case, _said("We open at nine.", "a person"))


def test_a_typed_message_shows_the_answer_its_sources_and_the_reason() -> None:
    tried = _go(TryAnswer(_checked()).answer(_ctx_viewer(), "When does the office open?", "en"))
    assert tried.text == "The office opens at nine."
    assert tried.sources and tried.sources[0].kind.value == "knowledge_chunk"
    # The stand-in has no voice to read, so a person is told why, in both languages.
    assert "voice and stances were not read" in tried.needs_person
    assert "لم تُقرأ هوية الجهة ومواقفها" in tried.needs_person


def test_a_run_over_cases_gives_each_its_verdict() -> None:
    runtime = _checked(model=Model(_reply("I do not know.")))
    found = _go(run_cases(TryAnswer(runtime), _ctx_viewer(), (_case("unknown"),), None))
    assert [(case.name, passed) for case, _, passed in found] == [("unknown", True)]


def _ctx_viewer():
    from dataclasses import replace

    ctx = _ctx()
    return replace(ctx, permissions=ctx.permissions | {"moderation.view"})
