"""What ``python -m kazmax.testing`` refuses and accepts in a module.

A copy of the network starter, with made-up words only.
"""

from __future__ import annotations

from types import MappingProxyType

import pytest

from kazmax.modules.conversations.ports import EventEffect, NetworkPort
from test_module_profile_path import PACKAGE, starter  # noqa: F401 - the fixture


def _network(starter):  # noqa: F811
    from kazmax.testing.support import adapter_subclasses

    (cls,) = adapter_subclasses(starter.module, NetworkPort)
    return cls


def _codes(starter) -> set[str]:  # noqa: F811
    from kazmax.testing.network import problems

    return {getattr(item, "code", str(item)) for item in problems(starter.module, starter.installed)}


def test_declared_events_and_unblocking_kinds_pass(starter, monkeypatch) -> None:  # noqa: F811
    cls = _network(starter)
    monkeypatch.setattr(cls, "EVENT_EFFECTS", MappingProxyType(
        {"quill.follow": EventEffect.NOTHING, "quill.block": EventEffect.BLOCKS}))
    monkeypatch.setattr(cls, "UNBLOCKING_KINDS", frozenset({"conversations.public_reply"}))
    assert not _codes(starter) & {"event_effect", "unblocking_kind"}


@pytest.mark.parametrize("effects", [
    {"quill.follow": "blocks"},
    {"quill.follow": None},
    {"follow": EventEffect.BLOCKS},
    {"other.follow": EventEffect.BLOCKS},
    {"conversations.public_reply": EventEffect.DELETES},
    {7: EventEffect.BLOCKS},
    ["quill.follow"],
], ids=["a-word", "no-effect", "no-dot", "not-ours", "a-message-kind", "not-text", "not-a-map"])
def test_an_event_effect_that_is_not_valid_is_refused(starter, monkeypatch, effects) -> None:  # noqa: F811
    monkeypatch.setattr(_network(starter), "EVENT_EFFECTS", effects)
    assert "event_effect" in _codes(starter)


@pytest.mark.parametrize("kinds", [
    frozenset({"quill.follow"}), frozenset({7}), "conversations.public_reply",
], ids=["undeclared", "not-text", "one-string"])
def test_an_unblocking_kind_must_be_a_declared_interaction_kind(
    starter, monkeypatch, kinds,  # noqa: F811
) -> None:
    monkeypatch.setattr(_network(starter), "UNBLOCKING_KINDS", kinds)
    assert "unblocking_kind" in _codes(starter)
