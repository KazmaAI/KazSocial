"""A floor verdict grants only when allowed is the boolean True.

The review returned FloorVerdict(floor_id, "false"). The string is truthy, so
the governor treated it as permission. The same shape check is the gate's.
"""

from __future__ import annotations

from kazmax.modules.conversations.ports import FloorVerdict
from kazmax.modules.governor.ports import Outcome
from kazmax.options.gates import _decision_problems
from test_governor_closed import _floor_decision


def test_the_string_false_does_not_grant() -> None:
    verdict = FloorVerdict("sample.floor.one", "false")  # type: ignore[arg-type]
    decision = _floor_decision(("sample.floor.one",), (verdict,))
    assert decision is not None
    assert decision.outcome is Outcome.DENY
    assert decision.step is not None
    from kazmax.modules.conversations.ports import floor_verdict_problem
    assert floor_verdict_problem(verdict) == "allowed"


def test_only_a_real_true_verdict_grants() -> None:
    from kazmax.modules.conversations.ports import floor_verdict_problem
    assert floor_verdict_problem(FloorVerdict("sample.floor.one", True)) is None
    assert _floor_decision(("sample.floor.one",), (FloorVerdict("sample.floor.one", True),)) is None
    refused = FloorVerdict("sample.floor.one", False)
    decision = _floor_decision(("sample.floor.one",), (refused,))
    assert decision is not None and decision.outcome is Outcome.DENY
    assert decision.floor_ids == ("sample.floor.one",)


def test_a_duck_typed_verdict_does_not_grant() -> None:
    class LooksAllowed:
        floor_id = "sample.floor.one"
        allowed = True
        reason = None

    decision = _floor_decision(("sample.floor.one",), (LooksAllowed(),))
    assert decision is not None and decision.outcome is Outcome.DENY


class _Adapter:
    pass


def test_the_gate_rejects_a_non_boolean_verdict() -> None:
    """Shape is refused before the gate looks up the adapter's declared floors."""
    problems = _decision_problems(
        _Adapter, "check", (FloorVerdict("sample.floor.one", "false"),),  # type: ignore[arg-type]
    )
    assert problems
    assert "FloorVerdict" in problems[0]



def test_floors_returns_network_floors_not_verdicts() -> None:
    """A floor declaration is not a verdict about one proposal.

    The review's failure: the option gate validated a verdict tuple from
    ``floors`` as if it were the right answer.
    """
    from kazmax.modules.conversations.ports import FloorVerdict
    from kazmax.modules.networks.x.kinds import FLOORS
    from kazmax.options.gates import _pure_result_problems

    class Wrong:
        option_id = "x.network"

        def floors(self):
            return tuple(FloorVerdict(item.id, True) for item in FLOORS)

    Wrong.__module__ = "kazmax.modules.networks.x.adapters.network"
    problems = _pure_result_problems(Wrong, "floors", Wrong().floors())
    assert problems, "a FloorVerdict tuple from floors was accepted"
