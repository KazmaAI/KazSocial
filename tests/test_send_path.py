"""One send path: the record, the resolver, the executor, and the gates around them.

The send path is `kazmax.modules.flows.services.loop.FlowService`. Every route
builds one `SendRecord` and hands it to `_execute`. These tests prove the
structure that makes a route unable to skip a check, and the transport's honest
outcomes.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from kazmax.kernel.errors import ConfigError, DeliveryNotStarted, DeliveryUnknown
from kazmax.kernel.registry import (
    Registries, Registered, RegistryKind, action_visibility_problems,
)
from kazmax.modules.conversations.ports import action_visibility
from kazmax.modules.security.adapters.http import PinnedHttpClient
from kazmax.modules.security.ports import OutboundRequest

_ROOT = Path(__file__).resolve().parents[1] / "src" / "kazmax"
_FLOWS = _ROOT / "modules" / "flows"
_SHARED_ACTIONS = ("conversations.reply", "conversations.send_private")


def _literal_files(root: Path) -> list[str]:
    """Files under *root* that write a shared action id, outside loop.py's resolver."""
    found = []
    for path in sorted(root.rglob("*.py")):
        if path.name == "loop.py" and path.parent.name == "services":
            continue
        text = path.read_text(encoding="utf-8")
        if any(f'"{action}"' in text or f"'{action}'" in text for action in _SHARED_ACTIONS):
            found.append(path.relative_to(root).as_posix())
    return found


def _dispatch_callers(root: Path) -> list[str]:
    """Files that call perform_network, other than its own definition."""
    found = []
    for path in sorted(root.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            if "perform_network(" not in line:
                continue
            if line.lstrip().startswith(("async def ", "def ")):
                continue
            found.append(f"{path.relative_to(root).as_posix()}:{number}")
    return found


def test_only_the_resolver_writes_a_shared_action_id() -> None:
    """No file in flows outside loop.py compares or builds a shared action literal."""
    assert _literal_files(_FLOWS) == []


def test_the_literal_gate_has_a_negative_control(tmp_path: Path) -> None:
    sample = tmp_path / "module" / "services"
    sample.mkdir(parents=True)
    (sample / "other.py").write_text(
        'if action == "conversations.send_private":\n    pass\n', encoding="utf-8",
    )
    assert _literal_files(tmp_path) == ["module/services/other.py"]


def test_perform_network_is_called_from_one_place() -> None:
    """Every network call goes through the one dispatcher, called once."""
    callers = _dispatch_callers(_FLOWS)
    assert len(callers) == 1
    assert callers[0].startswith("services/loop.py:")


def test_the_dispatch_gate_has_a_negative_control(tmp_path: Path) -> None:
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "loop.py").write_text(
        "await perform_network(a, b, c)\nawait perform_network(a, b, c)\n", encoding="utf-8",
    )
    assert len(_dispatch_callers(tmp_path)) == 2


def _registries(public=(), private=()) -> Registries:
    entries = []
    for kind, ids in (
        (RegistryKind.PUBLIC_ACTIONS, public), (RegistryKind.PRIVATE_ACTIONS, private),
    ):
        for item in ids:
            entries.append(Registered(kind, item, "sample", object()))
    return Registries(tuple(entries))


def test_an_action_needs_exactly_one_visibility() -> None:
    """Neither answer and both answers are no answer."""
    assert action_visibility(_registries(public=("a.one",)), "a.one") == "public"
    assert action_visibility(_registries(private=("a.two",)), "a.two") == "private"
    assert action_visibility(_registries(), "a.three") is None
    assert action_visibility(
        _registries(public=("a.four",), private=("a.four",)), "a.four",
    ) is None
    assert action_visibility(None, "a.one") is None


def test_registry_construction_refuses_a_doubled_or_missing_visibility() -> None:
    entries = (
        Registered(RegistryKind.ACTION_KINDS, "a.like", "sample", object()),
        Registered(RegistryKind.FLOW_ACTIONS, "a.like", "sample", object()),
        Registered(RegistryKind.PUBLIC_ACTIONS, "a.like", "sample", object()),
        Registered(RegistryKind.PRIVATE_ACTIONS, "a.like", "sample", object()),
        Registered(RegistryKind.ACTION_KINDS, "a.note", "sample", object()),
        Registered(RegistryKind.FLOW_ACTIONS, "a.note", "sample", object()),
    )
    problems = action_visibility_problems(Registries(entries))
    assert any("declared public and private" in item for item in problems)
    assert any("has no visibility declaration" in item for item in problems)


def test_a_flow_that_requires_approval_is_never_allowed_alone() -> None:
    """A public action with no approval must still ask when the flow requires one."""
    from test_governor_closed import _Db, _governor, _proposed, _run, _ctx
    from kazmax.modules.governor.ports import Outcome

    database = _Db({"public": True, "governor.public_approval": "none"})
    governor = _governor(database=database)
    proposed = _proposed(__import__("uuid").uuid4())
    allowed = _run(governor.check_approval(_ctx(), proposed))
    assert allowed is None
    asked = _run(governor.check_approval(_ctx(), proposed, requires_approval=True))
    assert asked is not None and asked.outcome is Outcome.ASK


def test_the_governor_refuses_an_action_with_no_visibility() -> None:
    from test_governor_closed import _Db, _governor, _proposed, _run, _Reg, _ctx
    from kazmax.modules.governor.ports import Outcome

    governor = _governor(
        registries=_Reg(public=(), private=()), database=_Db({"public": False}),
    )
    decision = _run(governor.check_approval(_ctx(), _proposed(__import__("uuid").uuid4())))
    assert decision is not None and decision.outcome is Outcome.DENY
    assert decision.reason.en == "The action's visibility is not declared."


async def _serve(handler):
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def test_the_transport_says_not_sent_or_may_have_been_sent() -> None:
    """A refused connection is not sent. A timeout after the request is unknown."""
    asyncio.run(_transport_outcomes())


async def _transport_outcomes() -> None:
    client = PinnedHttpClient()

    async def silent(reader, writer):
        await reader.read(65536)
        await asyncio.sleep(0.5)
        writer.close()

    server, port = await _serve(silent)
    try:
        with pytest.raises(DeliveryUnknown):
            await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "POST", f"http://127.0.0.1:{port}/send", allow_http=True,
                allow_private=True, body=b"hello", timeout_s=0.2,
            ))
        closed_port = port
    finally:
        server.close()
        await server.wait_closed()
    with pytest.raises(DeliveryNotStarted):
        await client.request(None, OutboundRequest(  # type: ignore[arg-type]
            "GET", f"http://127.0.0.1:{closed_port}/send", allow_http=True,
            allow_private=True, timeout_s=1,
        ))
    assert issubclass(DeliveryNotStarted, ConfigError)
    assert issubclass(DeliveryUnknown, ConfigError)


def test_an_effect_that_needs_a_permit_does_not_run_without_one() -> None:
    """The journal boundary refuses a network kind with no bound permit.

    A caller that forgets the governor gets no journal row and no action.
    """
    asyncio.run(_no_permit())


async def _no_permit() -> None:
    from kazmax.kernel.errors import PolicyRefused
    from kazmax.modules.effects.ports import EffectIntent
    from kazmax.modules.effects.services.service import EffectService

    class _Switches:
        async def engaged_for(self, ctx, **kwargs):
            del ctx, kwargs
            return None

    class _Journal:
        def __init__(self) -> None:
            self.begun = 0

        async def begin(self, ctx, intent, slot=None):
            del ctx, intent, slot
            self.begun += 1
            raise AssertionError("the journal was claimed without a permit")

    journal = _Journal()
    service = EffectService(journal, _Switches(), None)  # type: ignore[arg-type]
    ran = []

    async def act(record):
        ran.append(record)

    intent = EffectIntent(
        kind="conversations.reply", target="00000000-0000-7000-8000-000000000001",
        idempotency_key="conversations.reply:post:1", request_digest="digest",
    )
    with pytest.raises(PolicyRefused):
        await service.perform(None, intent, act, autonomous=True)  # type: ignore[arg-type]
    assert journal.begun == 0 and ran == []
