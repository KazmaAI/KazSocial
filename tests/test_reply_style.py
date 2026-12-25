"""The reply style and the automation notice reach the draft, and code holds to them."""

from __future__ import annotations

from dataclasses import replace

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.behaviour.ports import PersonaId, ReplyLength, ReplyStyle, ReplyStyleId
from kazsocial.kernel.ids import new_id
from kazsocial.modules.models.ports import MessageRole
from test_agent_flow import Behaviour, Model, _checked, _ctx, _go, _reply, _request, _text

_NOTICE = "This reply is automated."


def _run(*, max_chars=None, notice=None, **request):
    behaviour = Behaviour()
    style = ReplyStyle(
        ReplyStyleId(new_id()), "Short", ReplyLength.SHORT, max_chars=max_chars,
        sign_off="Harbour team")
    persona = replace(
        behaviour.profile.persona, id=PersonaId(new_id()),
        automation_disclosure=None if notice is None else Bilingual(notice, "هذا رد آلي."))
    behaviour.profile = replace(behaviour.profile, persona=persona, reply_styles=(style,))
    runtime = _checked(model=Model(_reply("The office opens at nine.")), behaviour=behaviour)
    result = _go(runtime.run(_ctx(), _request(**request), may_wait=False))
    return result.draft, _text(runtime.model.calls[0], MessageRole.SYSTEM)


def test_the_style_is_told_and_the_sign_off_is_there() -> None:
    draft, told = _run(max_chars=200)
    assert "200" in told and "Harbour team" in told
    assert draft.text.endswith("Harbour team") and _NOTICE not in draft.text


def test_the_organisations_notice_is_added_after_the_model() -> None:
    draft, _ = _run(notice=_NOTICE)
    assert draft.text.endswith(_NOTICE)


def test_a_network_that_asks_gets_a_notice_though_none_was_written() -> None:
    draft, _ = _run(disclose=True)
    assert "automated" in draft.text


def test_length_is_counted_as_the_network_counts_it() -> None:
    async def double(ctx, text):
        return 2 * len(text)

    draft, _ = _run(max_chars=60, text_length=double)
    assert draft.needs_human and "longer than" in draft.escalation_reason
    draft, _ = _run(max_chars=600, text_length=double)
    assert not draft.needs_human
