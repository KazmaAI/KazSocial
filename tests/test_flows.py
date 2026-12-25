"""Flows: the floors, the one-answer index, and the unwired loop.

No network, no database.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from kazsocial.kernel.errors import NotWired
from kazsocial.modules.agent import ports as agent_ports
from kazsocial.modules.flows.ports import FlowRunStatus
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.flows.services.rules import (
    may_start_answer,
    outward_is_allowed,
    private_send_is_allowed,
    tag_is_allowed,
)
from kazsocial.options.registry import all_options

ROOT = Path(__file__).resolve().parents[1]


def test_a_tag_needs_consent_and_refuses_a_sensitive_trait() -> None:
    assert tag_is_allowed(has_consent=True, trait=None) is True
    assert tag_is_allowed(has_consent=False, trait=None) is False
    assert tag_is_allowed(has_consent=True, trait="health") is False


def test_a_private_send_waits_until_the_person_wrote() -> None:
    assert private_send_is_allowed(person_wrote_first=True) is True
    assert private_send_is_allowed(person_wrote_first=False) is False


def test_automatic_approval_does_not_skip_the_governor() -> None:
    assert outward_is_allowed(governor_allows=True, has_permit=True, approval_automatic=True)
    assert outward_is_allowed(governor_allows=True, has_permit=True, approval_automatic=False)
    assert not outward_is_allowed(governor_allows=False, has_permit=True, approval_automatic=True)
    assert not outward_is_allowed(governor_allows=True, has_permit=False, approval_automatic=True)


def test_an_unknown_outcome_is_not_answered_again() -> None:
    assert may_start_answer(None) is True
    assert may_start_answer(FlowRunStatus.REFUSED) is True
    assert may_start_answer(FlowRunStatus.FAILED) is True
    assert may_start_answer(FlowRunStatus.DONE, "flows.draft") is True
    assert may_start_answer(FlowRunStatus.DONE, "flows.notify") is True
    for status in (FlowRunStatus.QUEUED, FlowRunStatus.RUNNING, FlowRunStatus.WAITING_FOR_APPROVAL,
                   FlowRunStatus.DONE, FlowRunStatus.UNKNOWN):
        assert may_start_answer(status, "flows.answer") is False
        assert may_start_answer(status, "flows.send_private") is False


def test_the_agent_does_not_import_flows() -> None:
    assert not hasattr(agent_ports, "RunTrigger")
    agent = ROOT / "src" / "kazsocial" / "modules" / "agent"
    for path in agent.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            assert not any(name.startswith("kazsocial.modules.flows") for name in names), path


def test_the_run_loop_is_not_wired() -> None:
    from kazsocial.kernel.options import Status

    declared = {opt.id for opt in all_options()}
    wired = {opt.id for opt in all_options() if opt.status is Status.WIRED}
    service = FlowService(None)  # type: ignore[arg-type]
    for name, func in vars(FlowService).items():
        if name.startswith("_") or not inspect.iscoroutinefunction(func):
            continue
        # Three methods carry an option of another name.
        # Methods that share an option of another name. send_times reads the
        # times reply_now stored. advance_approvals is a step of the run loop.
        other = {
            "flows": "flows.list", "try_message": "flows.try",
            "submit_reply": "flows.reply_now", "set_send_time": "flows.reply_now",
            "take_back": "flows.reply_now", "send_times": "flows.reply_now",
            "advance_approvals": "flows.run",
        }
        if other.get(name, f"flows.{name}") in wired:
            continue
        method = getattr(service, name)
        args = [None] * (len(inspect.signature(method).parameters))
        with pytest.raises(NotWired) as caught:
            import asyncio
            asyncio.run(method(*args))
        assert caught.value.option_id == f"flows.{name}"
        assert caught.value.option_id in declared
