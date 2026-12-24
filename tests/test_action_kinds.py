"""Action kinds are registered ids. The tables store the text and do not list them."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.options import Option
from kazsocial.kernel.registry import (
    Registered, Registries, RegistryKind, action_option_problems, build_registries,
    registries_at_start,
)
from kazsocial.modules.conversations.kinds import require_stored_action
from kazsocial.modules.conversations.ports import Draft, DraftState
from kazsocial.modules.conversations.services.drafts import DraftService
from kazsocial.modules.flows.kinds import require_flow_action
from kazsocial.modules.governor.kinds import require_action, require_tool
from kazsocial.modules.profiles.ports import option_for_action


def test_registered_actions_pass_and_an_unknown_id_is_refused() -> None:
    registries = registries_at_start()
    require_action(registries, "conversations.reply")
    require_action(registries, "conversations.react")
    require_action(registries, "conversations.follow")
    require_action(registries, "x.quote")
    require_action(registries, "x.community_note")
    require_action(registries, "governor.plugin_install")
    with pytest.raises(RefusedBeforeEffect) as caught:
        require_action(registries, "approvals.action.post")
    assert caught.value.reason == "unregistered_action"
    with pytest.raises(RefusedBeforeEffect):
        require_action(registries, "not.a.kind")


def test_every_action_kind_has_one_option() -> None:
    """A new network adds its kind and its option. The governor is not edited.

    The binding is the option's action field. Notes are not read, so rewording
    a note does not drop the action. A duplicate is a failure, not the first match.
    """
    assert action_option_problems(build_registries(find_builtin())) == []


def _option(option_id: str, action: str, notes: str = "") -> Option:
    return Option(option_id, "demo", Bilingual("Reply", "رد"), "py:demo:Reply", notes=notes, action=action)


def _registries(*entries: Registered) -> Registries:
    return Registries(entries)


def test_a_missing_action_option_fails_the_gate() -> None:
    kind = Registered(
        RegistryKind.ACTION_KINDS, "demo.reply", "demo",
        type("K", (), {"id": "demo.reply", "title": Bilingual("Reply", "رد")})(),
    )
    assert action_option_problems(_registries(kind)) == [
        "demo: action kind demo.reply has no option",
    ]


def test_a_duplicate_action_option_fails_the_gate_and_denies() -> None:
    kind = Registered(
        RegistryKind.ACTION_KINDS, "demo.reply", "demo",
        type("K", (), {"id": "demo.reply", "title": Bilingual("Reply", "رد")})(),
    )
    first = Registered(
        RegistryKind.OPTIONS, "demo.approval.a", "demo", _option("demo.approval.a", "demo.reply"),
    )
    second = Registered(
        RegistryKind.OPTIONS, "demo.approval.b", "demo", _option("demo.approval.b", "demo.reply"),
    )
    registries = _registries(kind, first, second)
    # The sentence names the owner module and every claimant module. The old
    # sentence listed option ids only, so a check of the claimant dropped it.
    assert action_option_problems(registries) == [
        "demo: action kind demo.reply owner=demo claimant=demo "
        "options=demo.approval.a,demo.approval.b",
    ]
    assert option_for_action(registries, "demo.reply") is None


def test_notes_do_not_choose_the_option() -> None:
    """Rewording the note, or writing another kind into it, does not switch the action."""
    option = _option("demo.approval.reply", "demo.reply", notes="Kind: demo.other")
    registries = _registries(Registered(RegistryKind.OPTIONS, option.id, "demo", option))
    assert option_for_action(registries, "demo.reply") == "demo.approval.reply"
    assert option_for_action(registries, "demo.other") is None


def test_an_option_in_another_module_fails_the_gate() -> None:
    kind = Registered(
        RegistryKind.ACTION_KINDS, "demo.reply", "demo",
        type("K", (), {"id": "demo.reply", "title": Bilingual("Reply", "رد")})(),
    )
    foreign = Registered(
        RegistryKind.OPTIONS, "other.approval.reply", "other",
        _option("other.approval.reply", "demo.reply"),
    )
    assert action_option_problems(_registries(kind, foreign)) == [
        "demo: action kind demo.reply owner=demo claimant=other "
        "options=other.approval.reply",
    ]


def test_flow_actions_and_tools_refuse_an_unregistered_id() -> None:
    registries = registries_at_start()
    require_flow_action(registries, "flows.answer")
    require_flow_action(registries, "flows.draft")
    with pytest.raises(RefusedBeforeEffect) as flow:
        require_flow_action(registries, "flows.nope")
    assert flow.value.reason == "unregistered_action"
    require_tool(registries, "tool.dates.hijri")
    require_tool(registries, "tool.read")
    require_tool(registries, "x.tool.search")
    with pytest.raises(RefusedBeforeEffect) as tool:
        require_tool(registries, "conversations.publish")
    assert tool.value.reason == "unregistered_tool"
    with pytest.raises(RefusedBeforeEffect):
        require_tool(registries, "no.such.tool")


def test_a_draft_with_an_unknown_action_is_refused_before_not_wired() -> None:
    draft = Draft(
        id=uuid4(),  # type: ignore[arg-type]
        account_id=uuid4(),  # type: ignore[arg-type]
        action="not.a.kind",
        state=DraftState.DRAFTING,
        created_at=datetime.now(timezone.utc),
    )
    with pytest.raises(RefusedBeforeEffect):
        require_stored_action(registries_at_start(), draft)
    service = DraftService(None)  # type: ignore[arg-type]
    with pytest.raises(NotWired):
        import asyncio
        asyncio.run(service.create(None, None, None))  # type: ignore[arg-type]


def test_approval_policies_do_not_list_the_kinds() -> None:
    from pathlib import Path

    sql = Path("src/kazsocial/modules/governor/migrations/0001_governor.sql").read_text(encoding="utf-8")
    assert "action text not null" in sql
    assert "action in (" not in sql
