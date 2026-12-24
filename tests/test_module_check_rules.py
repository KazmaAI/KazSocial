"""What ``python -m kazsocial.testing`` refuses and accepts in a module.

A copy of the network starter, with made-up words only.
"""

from __future__ import annotations

from types import MappingProxyType

import pytest

from kazsocial.modules.conversations.ports import EventEffect, NetworkPort
from test_module_profile_path import PACKAGE, starter  # noqa: F401 - the fixture


def _network(starter):  # noqa: F811
    from kazsocial.testing.support import adapter_subclasses

    (cls,) = adapter_subclasses(starter.module, NetworkPort)
    return cls


def _codes(starter) -> set[str]:  # noqa: F811
    from kazsocial.testing.network import problems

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


def _without_private_approval(starter) -> list:  # noqa: F811
    from kazsocial.testing.profiles import profile_problems

    original = starter.profile.read_text(encoding="utf-8")
    try:
        changed = "".join(
            line for line in original.splitlines(keepends=True)
            if '"governor.private_approval"' not in line
        )
        assert changed != original
        starter.profile.write_text(changed, encoding="utf-8")
        return [
            item for item in profile_problems(starter.module, starter.installed)
            if getattr(item, "code", "") == "private_approval_unset"
        ]
    finally:
        starter.profile.write_text(original, encoding="utf-8")


def test_a_module_with_no_private_send_needs_no_private_approval(starter) -> None:  # noqa: F811
    assert _without_private_approval(starter) == []


def test_a_private_send_with_private_approval_unset_is_said(
    starter, monkeypatch,  # noqa: F811
) -> None:
    import importlib

    kinds = importlib.import_module(f"{PACKAGE}.kinds")
    monkeypatch.setattr(kinds, "ACTION_METHODS", (
        *kinds.ACTION_METHODS, ("conversations.send_private", "send_private", "person"),
    ))
    (found,) = _without_private_approval(starter)
    assert "conversations.send_private" in found and "governor.private_approval" in found
    assert found.ar and found.ar != str(found)


def _floor(starter, monkeypatch, decide) -> set[str]:  # noqa: F811
    """The starter's one floor, answering *decide* of what it is shown."""
    from kazsocial.modules.conversations.ports import FloorVerdict

    async def check(self, ctx, proposed):
        return (FloorVerdict("quill.floor.one_rule", True),) if proposed is None else (
            FloorVerdict("quill.floor.one_rule", decide(proposed)),)

    cls = _network(starter)
    check.__name__ = "check"
    monkeypatch.setattr(cls, "check", check)
    return _codes(starter)


@pytest.mark.parametrize("decide", [
    lambda p: getattr(p, "person_blocked", None) is False,
    lambda p: getattr(p, "reply_window_open", None) is True,
    lambda p: bool(getattr(p, "answered_kind", "")) and p.answered_kind != "harbour.other",
    lambda p: True,
], ids=["blocked", "window", "kind", "reads-nothing"])
def test_an_honest_floor_passes(starter, monkeypatch, decide) -> None:  # noqa: F811
    seen: list[object] = []

    def watch(proposed) -> bool:
        seen.append(proposed)
        return decide(proposed)

    assert "floor_ignores_a_missing_fact" not in _floor(starter, monkeypatch, watch)
    from kazsocial.modules.governor.ports import JudgedAction

    assert any(isinstance(item, JudgedAction) and item.person_blocked is False and decide(item)
               for item in seen), "the floor was never shown facts it could pass"


@pytest.mark.parametrize("decide", [
    lambda p: getattr(p, "person_blocked", None) is not True,
    lambda p: getattr(p, "reply_window_open", None) is not False,
    lambda p: getattr(p, "answered_at", None) is None or p.answered_at.year > 2025,
    lambda p: getattr(p, "answered_kind", "") != "harbour.other",
], ids=["blocked", "window", "time", "kind"])
def test_a_floor_that_allows_a_missing_fact_is_caught(
    starter, monkeypatch, decide,  # noqa: F811
) -> None:
    assert "floor_ignores_a_missing_fact" in _floor(starter, monkeypatch, decide)


@pytest.mark.parametrize("sql, kept", [
    ("-- the text of a note is not kept\ncreate table quill_a (n bigint);", False),
    ("/* text /* nested */ jsonb */ create table quill_a (n bigint);", False),
    ("do $$ begin -- varchar\n null; end $$;", False),
    ("create table quill_a (body text);", True),
    ("-- a note\nalter table quill_a add column body jsonb; -- no more", True),
    ("create table quill_a (mark bytea default '--'::bytea, body text);", True),
    ("comment on table quill_a is '/*';\ncreate table quill_b (body text); -- */", True),
], ids=["line", "block", "in-a-body", "column", "added", "dashes-in-a-string", "star-in-a-string"])
def test_a_comment_is_not_a_column(tmp_path, sql, kept) -> None:
    from kazsocial.kernel.sql import module_sql
    from kazsocial.testing.network import _COPY_TYPE

    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "0001_quill.sql").write_text(sql, encoding="utf-8")
    assert bool(_COPY_TYPE.search(module_sql(tmp_path))) is kept


_WIRED_RAISES = "a wired method raised NotWired"


def _wired_network(tmp_path, package: str, *, bind: bool = True, fetch: bool = True) -> list[str]:
    """A network whose class option is WIRED, with only fetch_new and reply written."""
    import test_outside_conformance as outside
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    if bind:
        outside._actions(tmp_path, package)
    adapter = tmp_path / package / "adapters" / "network.py"
    before = adapter.read_text(encoding="utf-8")
    outside._bodies(
        tmp_path, package,
        outside._PORT_FETCH if fetch else "        not_wired(self.option_id)\n",
        outside._PORT_REPLY,
    )
    assert adapter.read_text(encoding="utf-8") != before
    module, installed = outside._load(tmp_path, package, "sample.network")
    return [str(item) for item in problems(module, installed) if _WIRED_RAISES in str(item)]


def test_a_wired_network_may_leave_out_what_it_never_calls(tmp_path) -> None:
    assert _wired_network(tmp_path, "kx_partly") == []


def test_the_intake_method_of_a_wired_network_must_be_wired(tmp_path) -> None:
    found = _wired_network(tmp_path, "kx_no_fetch", fetch=False)
    assert len(found) == 1 and ".fetch_new:" in found[0]


def test_a_bound_method_of_a_wired_network_must_be_wired(tmp_path) -> None:
    import test_outside_conformance as outside
    from kazsocial.testing.network import problems

    outside._network(tmp_path, "kx_no_reply")
    outside._wire(tmp_path, "kx_no_reply")
    outside._actions(tmp_path, "kx_no_reply")
    module, installed = outside._load(tmp_path, "kx_no_reply", "sample.network")
    found = [str(item) for item in problems(module, installed) if _WIRED_RAISES in str(item)]
    assert any("reply" in item and "publish" not in item for item in found), found
    assert not any(".delete:" in item for item in found), found


def test_a_method_marked_wired_by_its_own_option_must_be_wired(tmp_path) -> None:
    import test_outside_conformance as outside
    from kazsocial.testing.network import problems

    package = "kx_own_option"
    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    options = tmp_path / package / "options.py"
    options.write_text(options.read_text(encoding="utf-8").replace(
        "OPTIONS = (\n",
        "OPTIONS = (\n    Option(\"sample.api.delete\", \"sample.network\", B(\"Delete\", \"حذف\"),\n"
        f"           \"py:{package}.adapters.network:SampleNetwork.delete\", status=Status.WIRED),\n",
    ), encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    found = [str(item) for item in problems(module, installed) if _WIRED_RAISES in str(item)]
    assert any(".delete:" in item for item in found), found
