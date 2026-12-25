"""Tool policies: read, written with a version and an audit entry, denied by default.

The database is a stand-in that records the statements.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted
from kazsocial.modules.agent.services.tools import _policy_for
from kazsocial.modules.governor.adapters.tool_policies import PostgresToolPolicyStore
from kazsocial.modules.governor.ports import ToolDecision, ToolPolicy, ToolTier

SOURCE = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"
_ROW = {
    "tool": "tool.read", "tier": "safe", "decision": "allow", "workspace_id": None,
    "account_id": None, "max_calls_per_run": None, "approver_role": None, "version": 3,
}


class _Session:
    def __init__(self, found=None, may=True) -> None:
        self.found, self.may, self.said = found, may, []

    async def fetch_one(self, sql, args):
        self.said.append((sql, args))
        return self.found

    async def fetch_all(self, sql, args):
        self.said.append((sql, args))
        return [_ROW]

    async def fetch_value(self, sql, args):
        self.said.append((sql, args))
        return self.may if "kazsocial_member_may" in sql else uuid4()

    async def execute(self, sql, args):
        self.said.append((sql, args))


def _store(session):
    class _Database:
        async def transaction(self, ctx, work):
            return await work(session)

    return PostgresToolPolicyStore({"database": _Database()})


def _ctx(kind=ActorKind.MEMBER) -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(kind, uuid4()), trace_id="t")


def _policy(**over) -> ToolPolicy:
    values = dict(tool_name="tool.read", tier=ToolTier.SAFE, decision=ToolDecision.ALLOW)
    values.update(over)
    return ToolPolicy(**values)


def run(work):
    return asyncio.run(work)


def _written(session) -> str:
    return " ".join(sql for sql, _ in session.said)


def test_a_read_gives_the_stored_rows_with_their_versions() -> None:
    session = _Session()
    found = run(_store(session).tool_policies(_ctx(), None))
    assert found == (_policy(version=3),)


def test_a_new_policy_is_written_and_audited() -> None:
    session = _Session(found=None)
    run(_store(session).save_tool_policy(_ctx(), _policy()))
    said = _written(session)
    assert "insert into tool_policies" in said and "kazsocial_audit_append" in said


def test_a_change_needs_the_version_that_was_read_and_raises_it() -> None:
    session = _Session(found={"id": uuid4(), "version": 3})
    run(_store(session).save_tool_policy(_ctx(), _policy(version=3)))
    assert "version = version + 1" in _written(session)


@pytest.mark.parametrize("found, version", [({"id": 1, "version": 3}, 2), (None, 2)])
def test_a_change_over_someone_elses_is_refused(found, version) -> None:
    session = _Session(found=found)
    with pytest.raises(ConfigError):
        run(_store(session).save_tool_policy(_ctx(), _policy(version=version)))
    assert "update tool_policies" not in _written(session)
    assert "insert into tool_policies" not in _written(session)


@pytest.mark.parametrize("kind, may", [(ActorKind.MEMBER, False), (ActorKind.API_KEY, True)])
def test_without_the_right_nothing_is_written(kind, may) -> None:
    session = _Session(may=may)
    with pytest.raises(NotPermitted):
        run(_store(session).save_tool_policy(_ctx(kind), _policy()))
    with pytest.raises(NotPermitted):
        run(_store(session).remove_tool_policy(_ctx(kind), "tool.read", None))
    assert "tool_policies " not in _written(session).replace("tool_policy.manage", "")


def test_a_dangerous_tool_is_never_allowed_without_a_person() -> None:
    session = _Session()
    with pytest.raises(ConfigError):
        run(_store(session).save_tool_policy(_ctx(), _policy(tier=ToolTier.DANGER)))
    assert not session.said


def test_a_removal_is_audited() -> None:
    session = _Session(found={"id": uuid4()})
    run(_store(session).remove_tool_policy(_ctx(), "tool.read", None))
    said = _written(session)
    assert "delete from tool_policies" in said and "kazsocial_audit_append" in said


def test_a_built_in_tool_is_found_by_its_option_id() -> None:
    policy = _policy(tool_name="tool.read")
    assert _policy_for((policy,), "read_conversation", None, None, "tool.read") is policy
    assert _policy_for((policy,), "server.thing", None, None, "tool.mcp") is None


def test_applying_a_profile_allows_the_three_reading_tools_and_no_other() -> None:
    text = (SOURCE / "governor/migrations/0038_tool_policies.sql").read_text("utf-8")
    assert "after insert on profile_installs" in text
    for tool in ("tool.knowledge_search", "tool.memory_recall", "tool.read"):
        assert f"'{tool}'" in text
    assert "tool.escalate" not in text and "on conflict do nothing" in text
