"""Action kinds are registered ids. The tables store the text and do not list them."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from kazmax.kernel.errors import NotWired, RefusedBeforeEffect
from kazmax.kernel.loader import find_builtin
from kazmax.kernel.registry import RegistryKind, build_registries, registries_at_start
from kazmax.modules.conversations.kinds import require_stored_action
from kazmax.modules.conversations.ports import Draft, DraftState
from kazmax.modules.conversations.services.drafts import DraftService
from kazmax.modules.flows.kinds import require_flow_action
from kazmax.modules.governor.kinds import require_action, require_tool
from kazmax.options.registry import all_options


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


def test_every_action_kind_has_an_approval_option() -> None:
    """A new network adds its kind and its option. The governor is not edited."""
    ids = set(build_registries(find_builtin()).ids(RegistryKind.ACTION_KINDS))
    noted: set[str] = set()
    for opt in all_options():
        for line in opt.notes.splitlines():
            if line.startswith("Kind: "):
                noted.add(line.removeprefix("Kind: ").strip())
    assert sorted(ids - noted) == []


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

    sql = Path("src/kazmax/modules/governor/migrations/0001_governor.sql").read_text(encoding="utf-8")
    assert "action text not null" in sql
    assert "action in (" not in sql
