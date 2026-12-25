"""What the model is told: the persona, the voice, the dialect and the day, in one language."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.behaviour.ports import DialectReplyPolicy, Occasion, OccasionKind
from kazsocial.modules.models.ports import MessageRole
from test_agent_flow import Behaviour, Model, _checked, _ctx, _go, _reply, _request, _text


def _told(message: str, language: str) -> str:
    behaviour = Behaviour()
    profile = behaviour.profile
    day = Occasion(
        OccasionKind.NATIONAL_DAY, Bilingual("National Day", "اليوم الوطني"), date(2026, 2, 25),
        date(2026, 2, 25), tone_note=Bilingual("Be warm.", "كن ودودًا."))
    behaviour.profile = replace(
        profile, occasions=(day, replace(day, name=Bilingual("Unseen", "غير مؤكد"), confirmed=False)),
        persona=replace(profile.persona, dialect_reply=DialectReplyPolicy.LIGHT_GULF),
        voice=replace(profile.voice, signature="Harbour team", examples=("We are glad to help.",)))
    runtime = _checked(model=Model(_reply("x")), behaviour=behaviour)
    _go(runtime.run(_ctx(), _request(message, language=language), may_wait=False))
    return _text(runtime.model.calls[0], MessageRole.SYSTEM)


def test_an_english_reply_is_told_everything_in_english() -> None:
    told = _told("When do you open?", "en")
    for part in ("Harbour Desk", "Be plain.", "Harbour team", "We are glad to help.",
                 "National Day", "Be warm."):
        assert part in told
    assert "Unseen" not in told and "المكتب." not in told and "اكتب" not in told


def test_an_arabic_reply_is_told_everything_in_arabic() -> None:
    told = _told("متى تفتحون؟", "ar")
    for part in ("المكتب.", "بوضوح.", "اليوم الوطني", "كن ودودًا.", "خليجية"):
        assert part in told
    assert "You draft" not in told and "The desk." not in told
