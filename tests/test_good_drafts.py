"""What marked a good draft wrongly: a missing space, and Latin text that is not English."""

from __future__ import annotations

import pytest

from kazsocial.modules.agent.services.language import LanguageService
from kazsocial.modules.agent.services.runtime import _addresses
from kazsocial.modules.models.adapters.language import ScriptLanguageDetector
from test_agent_flow import Model, _checked, _ctx, _go, _reply, _request

_FRENCH = "Bonjour, le bureau ouvre à neuf heures."


def _by_script():
    return LanguageService(ScriptLanguageDetector({}), None, None)


@pytest.mark.parametrize("text", ["We open.The desk is free.", "Call us.In the morning.", "e.g. nine"])
def test_a_missing_space_is_not_a_domain(text) -> None:
    assert not _addresses(text)


@pytest.mark.parametrize("text", ["See made-up.org today.", "made-up.com.kw", "MADE-UP.COM"])
def test_a_domain_is_still_seen(text) -> None:
    assert _addresses(text)


@pytest.mark.parametrize("text, code", [
    (_FRENCH, ""), ("Wann ist das Büro offen?", ""), ("Thank you.", "en"), ("When do you open?", "en"),
])
def test_latin_letters_alone_are_not_english(text, code) -> None:
    found = _go(ScriptLanguageDetector({}).detect_language(_ctx(), text))
    assert (found.code, found.script) == (code, "Latn")


@pytest.mark.parametrize("language, reason", [
    ("en", "language was not checked"), ("ar", "not in the language"),
])
def test_a_draft_in_an_unknown_latin_language_waits(language, reason) -> None:
    runtime = _checked(
        model=Model(_reply(_FRENCH)), language=_by_script(),
        checker_model=Model(_reply('{"claims": []}')))
    message = "When do you open?" if language == "en" else "متى يفتح المكتب؟"
    draft = _go(runtime.run(
        _ctx(), _request(message, language=language), may_wait=False)).draft
    assert draft.needs_human and reason in draft.escalation_reason
