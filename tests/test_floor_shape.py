"""A floor verdict grants only when allowed is the boolean True.

The review returned FloorVerdict(floor_id, "false"). The string is truthy, so
the governor treated it as permission. The same shape check is the gate's.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.registry import Declaration
from kazsocial.modules.conversations.ports import FloorVerdict
from kazsocial.modules.governor.ports import Outcome
from kazsocial.options.gates import _decision_problems
from test_governor_closed import _floor_decision


def test_the_string_false_does_not_grant() -> None:
    verdict = FloorVerdict("sample.floor.one", "false")  # type: ignore[arg-type]
    decision = _floor_decision(("sample.floor.one",), (verdict,))
    assert decision is not None
    assert decision.outcome is Outcome.DENY
    assert decision.step is not None
    from kazsocial.modules.conversations.ports import floor_verdict_problem
    assert floor_verdict_problem(verdict) == "allowed"


def test_only_a_real_true_verdict_grants() -> None:
    from kazsocial.modules.conversations.ports import floor_verdict_problem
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
    from kazsocial.modules.conversations.ports import FloorVerdict
    from kazsocial.modules.networks.x.kinds import FLOORS
    from kazsocial.options.gates import _pure_result_problems

    class Wrong:
        option_id = "x.network"

        def floors(self):
            return tuple(FloorVerdict(item.id, True) for item in FLOORS)

    Wrong.__module__ = "kazsocial.modules.networks.x.adapters.network"
    problems = _pure_result_problems(Wrong, "floors", Wrong().floors())
    assert problems, "a FloorVerdict tuple from floors was accepted"


def test_floor_gap_names_a_missing_unknown_or_duplicate_verdict() -> None:
    """The verdicts must be exactly the declared floors, once each, all registered."""
    from kazsocial.kernel.registry import Registered, Registries, RegistryKind
    from kazsocial.modules.conversations.ports import floor_gap

    one = FloorVerdict("sample.floor.one", True)
    two = FloorVerdict("sample.floor.two", True)
    declared = frozenset({"sample.floor.one", "sample.floor.two"})
    empty = Registries()
    assert floor_gap(declared, (one, two), empty) is None
    assert floor_gap(declared, (one,), empty) == "missing"
    assert floor_gap(declared, (one, one), empty) == "duplicate"
    assert floor_gap(declared, (one, two, FloorVerdict("other.floor", True)), empty) == "unknown"
    assert floor_gap(declared, (one, "two"), empty) == "unknown"  # type: ignore[arg-type]
    shared = Declaration("shared.floor.extra", Bilingual("Extra", "إضافي"))
    registries = Registries((
        Registered(RegistryKind.FLOORS, shared.id, "memory", shared),
    ))
    assert floor_gap(
        declared, (one, two, FloorVerdict(shared.id, True)), registries,
    ) is None
