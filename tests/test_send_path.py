"""One send path: the record, the resolver, the executor, and the gates around them.

The send path is `kazsocial.modules.flows.services.loop.FlowService`. Every route
builds one `SendRecord` and hands it to `_execute`. These tests prove the
structure that makes a route unable to skip a check, and the transport's honest
outcomes.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from pathlib import Path

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, DeliveryNotStarted, DeliveryUnknown
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.registry import (
    Registries, Registered, RegistryKind, action_visibility_problems,
)
from kazsocial.modules.conversations.ports import NetworkPort, action_visibility
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.ports import OutboundRequest
from kazsocial.options.gates import SDK_HOMES

_ROOT = Path(__file__).resolve().parents[1] / "src" / "kazsocial"
_SHARED_ACTIONS = ("conversations.reply", "conversations.send_private")
#: The only files that may write a shared action id, and why.
_LITERAL_ALLOWED = {
    "modules/conversations/kinds.py": "the shared actions are declared",
    "modules/conversations/ports.py": "the shared action ids are named once",
    "modules/conversations/options.py": "their options name them",
    "modules/networks/instagram/kinds.py": "the network binds them",
    "modules/networks/messenger/kinds.py": "the network binds them",
    "modules/networks/whatsapp/kinds.py": "the network binds them",
    "modules/networks/x/kinds.py": "the network binds them",
    "modules/networks/x/adapters/network.py": "the adapter checks permits and floors per action",
    "options/gates.py": "the permit gate builds a sample proposal",
    "testing/binding.py": "the binding check dispatches a module action",
}
#: The dispatcher's own callers, each by the function that makes the call: the
#: send path's act and the deletion's act, both run by the effect journal with a
#: permit, and the check that drives the dispatcher.
_DISPATCH_ALLOWED = {
    "modules/flows/services/loop.py": ["FlowService._delete.act", "FlowService._deliver.act"],
    "testing/binding.py": ["_drive", "_drive.deliver"],
}
_SEND_METHODS = ("publish", "reply", "send_private", "delete")


def _mapping_lines(text: str) -> set[int]:
    """The lines of the one action mapping in loop.py."""
    lines: set[int] = set()
    for name in ("_NETWORK_ACTION = {", "_DRAFT_ACTION = {"):
        if name not in text:
            continue
        start = text.index(name)
        end = text.index("}", start)
        newline = chr(10)
        lines.update(range(text[:start].count(newline) + 1, text[:end].count(newline) + 2))
    return lines


def _literal_offenders(root: Path) -> list[str]:
    """Files that write a shared action id outside the allow-list.

    Inside loop.py only the mapping may write one.
    """
    found = []
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        if relative in _LITERAL_ALLOWED:
            continue
        text = path.read_text(encoding="utf-8")
        mapping = _mapping_lines(text) if relative.endswith("flows/services/loop.py") else set()
        for number, line in enumerate(text.splitlines(), 1):
            if number in mapping:
                continue
            if any(f'"{action}"' in line or f"'{action}'" in line for action in _SHARED_ACTIONS):
                found.append(f"{relative}:{number}")
    return found


def _dispatch_callers(root: Path) -> dict[str, list[str]]:
    """Each file that calls perform_network, with the functions that call it."""
    found: dict[str, list[str]] = {}

    def visit(node: ast.AST, scope: tuple[str, ...], relative: str) -> None:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = (*scope, node.name)
        if isinstance(node, ast.Call):
            called = node.func
            name = getattr(called, "id", getattr(called, "attr", ""))
            if name == "perform_network":
                found.setdefault(relative, []).append(".".join(scope))
        for child in ast.iter_child_nodes(node):
            visit(child, scope, relative)

    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        visit(ast.parse(path.read_text(encoding="utf-8")), (), relative)
    return {key: sorted(value) for key, value in found.items()}


def _network_delete_arguments() -> int:
    """What the port's ``delete`` cannot be called without, ``self`` aside."""
    parameters = list(inspect.signature(NetworkPort.delete).parameters.values())[1:]
    return sum(1 for each in parameters if each.default is each.empty)


def _is_ctx(node: ast.expr) -> bool:
    return (isinstance(node, ast.Name) and node.id == "ctx") or (
        isinstance(node, ast.Attribute) and node.attr == "ctx")


def _not_a_network_delete(call: ast.Call, relative: str) -> bool:
    """Whether this ``delete`` cannot send anything to a network.

    A store's ``delete`` takes a context and a name, fewer arguments than a
    network's, so it cannot be a call of the port. A call with one argument is a
    vendor SDK's own, allowed only where that SDK may be imported.
    """
    arguments = [*call.args, *(each.value for each in call.keywords)]
    unpacked = any(isinstance(each, ast.Starred) for each in call.args) or any(
        each.arg is None for each in call.keywords)
    if unpacked or len(arguments) >= _network_delete_arguments():
        return False
    if len(call.args) >= 2 and _is_ctx(call.args[0]):
        return True
    module = "kazsocial." + relative.removesuffix(".py").replace("/", ".")
    return len(arguments) == 1 and any(
        module.startswith(home + ".") for home in SDK_HOMES.values())


def _direct_send_calls(root: Path) -> list[str]:
    """Calls of a network send method, outside the one dispatcher."""
    found = []
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        nodes = ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        for node in sorted(nodes, key=lambda each: getattr(each, "lineno", 0)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            method = node.func.attr
            if method not in _SEND_METHODS:
                continue
            if method == "delete" and _not_a_network_delete(node, relative):
                continue
            found.append(f"{relative}:{node.lineno}")
    return found


def test_only_the_named_declarations_write_a_shared_action_id() -> None:
    """Every file in src/kazsocial is covered, with a short named allow-list."""
    assert _literal_offenders(_ROOT) == []


def test_the_literal_gate_has_a_negative_control(tmp_path: Path) -> None:
    sample = tmp_path / "module" / "services"
    sample.mkdir(parents=True)
    (sample / "other.py").write_text(
        'if action == "conversations.send_private":' + chr(10) + '    pass' + chr(10),
        encoding="utf-8",
    )
    assert _literal_offenders(tmp_path) == ["module/services/other.py:1"]
    loop = tmp_path / "loop" / "flows" / "services"
    loop.mkdir(parents=True)
    (loop / "loop.py").write_text(
        '_NETWORK_ACTION = {' + chr(10)
        + '    "a": "conversations.reply",' + chr(10)
        + '}' + chr(10)
        + 'if action == "conversations.reply":' + chr(10)
        + '    pass' + chr(10),
        encoding="utf-8",
    )
    assert _literal_offenders(tmp_path) == [
        "loop/flows/services/loop.py:4", "module/services/other.py:1",
    ]


def test_perform_network_is_called_from_the_send_path_and_the_check() -> None:
    """No other module can reach the network around the one dispatcher."""
    assert _dispatch_callers(_ROOT) == _DISPATCH_ALLOWED


def test_the_dispatch_gate_has_a_negative_control(tmp_path: Path) -> None:
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "loop.py").write_text(
        "async def act():" + chr(10)
        + ("    await perform_network(a, b, c)" + chr(10)) * 2,
        encoding="utf-8",
    )
    assert _dispatch_callers(tmp_path) == {"services/loop.py": ["act", "act"]}


def test_no_module_calls_a_send_method_directly() -> None:
    """A send goes through perform_network, never around it."""
    assert _direct_send_calls(_ROOT) == []


def test_the_send_method_gate_has_a_negative_control(tmp_path: Path) -> None:
    (tmp_path / "module").mkdir()
    (tmp_path / "module" / "service.py").write_text(
        "await adapter.reply(ctx, permit, account, post, content)" + chr(10)
        + "async def reply(self):" + chr(10) + "    pass" + chr(10)
        + "await self.secrets.delete(ctx, ref)" + chr(10)
        + "await adapter.delete(ctx, permit, account, external)" + chr(10)
        + "await adapter.delete(*everything)" + chr(10)
        + "await adapter.delete(ctx, **everything)" + chr(10)
        + "client.posts.delete(ref)" + chr(10)
        + "await adapter.delete(permit, external)" + chr(10),
        encoding="utf-8",
    )
    assert _direct_send_calls(tmp_path) == [
        f"module/service.py:{line}" for line in (1, 5, 6, 7, 8, 9)
    ]
    assert _network_delete_arguments() == 4
    sdk = tmp_path / "modules" / "networks" / "x" / "adapters"
    sdk.mkdir(parents=True)
    (sdk / "client.py").write_text("client.posts.delete(ref)" + chr(10), encoding="utf-8")
    assert "modules/networks/x/adapters/client.py:1" not in _direct_send_calls(tmp_path)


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
    from kazsocial.modules.governor.ports import Outcome

    database = _Db({"public": True, "governor.public_approval": "none"})
    governor = _governor(database=database)
    proposed = _proposed(__import__("uuid").uuid4())
    allowed = _run(governor.check_approval(_ctx(), proposed))
    assert allowed is None
    asked = _run(governor.check_approval(_ctx(), proposed, requires_approval=True))
    assert asked is not None and asked.outcome is Outcome.ASK


def test_the_governor_refuses_an_action_with_no_visibility() -> None:
    from test_governor_closed import _Db, _governor, _proposed, _run, _Reg, _ctx
    from kazsocial.modules.governor.ports import Outcome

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
        await asyncio.sleep(3)
        writer.close()

    server, port = await _serve(silent)
    try:
        with pytest.raises(DeliveryUnknown):
            await client.request(None, OutboundRequest(  # type: ignore[arg-type]
                "POST", f"http://127.0.0.1:{port}/send", allow_http=True,
                allow_private=True, body=b"hello", timeout_s=1.5,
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
    from kazsocial.kernel.errors import PolicyRefused
    from kazsocial.modules.effects.ports import EffectIntent
    from kazsocial.modules.effects.services.service import EffectService

    class _Switches:
        async def engaged_for(self, ctx, **kwargs):
            del ctx, kwargs
            return None

    class _Journal:
        def __init__(self) -> None:
            self.begun = 0

        async def in_transaction(self):
            return False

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


def test_a_send_inside_the_callers_transaction_is_refused() -> None:
    """P5: a record kept in a savepoint could be rolled back after the message left."""
    asyncio.run(_nested_send())


async def _nested_send() -> None:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.effects.ports import EffectIntent
    from kazsocial.modules.effects.services.service import EffectService

    class _Switches:
        def __init__(self) -> None:
            self.asked = 0

        async def engaged_for(self, ctx, **kwargs):
            del ctx, kwargs
            self.asked += 1
            return None

    class _Journal:
        def __init__(self) -> None:
            self.begun = 0

        async def in_transaction(self):
            return True

        async def begin(self, ctx, intent, slot=None):
            del ctx, intent, slot
            self.begun += 1
            raise AssertionError("the journal was claimed inside an open transaction")

    journal, switches = _Journal(), _Switches()
    service = EffectService(journal, switches, None)  # type: ignore[arg-type]
    ran = []

    async def act(record):
        ran.append(record)

    intent = EffectIntent(
        kind="channel.card", target="00000000-0000-7000-8000-000000000001",
        idempotency_key="channel.card:request:link", request_digest="digest",
    )
    with pytest.raises(ConfigError):
        await service.perform(None, intent, act, autonomous=True)  # type: ignore[arg-type]
    assert journal.begun == 0 and switches.asked == 0 and ran == []


def test_a_release_without_an_owner_keeps_the_slot() -> None:
    """Repair 9: release_answer with no effect id used to skip the ownership check."""
    asyncio.run(_release_without_owner())


async def _release_without_owner() -> None:
    from types import SimpleNamespace

    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.flows.adapters import flow_sql

    class Slot:
        deleted = False

        async def fetch_one(self, sql, args):
            del sql, args
            return {"id": "slot", "effect_id": None}

        async def fetch_value(self, sql, args):
            del args
            if "kazsocial_effect_settled" in sql:
                return True
            if "flow_runs" in sql:
                return 0
            return None

        async def execute(self, sql, args=()):
            del args
            if sql.startswith("delete from flow_answers"):
                Slot.deleted = True

    class Db:
        async def transaction(self, ctx, work):
            del ctx
            return await work(Slot())

    adapter = SimpleNamespace(config={"database": Db()})
    with pytest.raises(ConfigError):
        await flow_sql.release_answer(adapter, None, "account", "key")
    assert Slot.deleted is False


def test_the_final_gate_refuses_an_interaction_deleted_since_the_record() -> None:
    """Repair 8: the gate re-reads the interaction instead of trusting the record."""
    asyncio.run(_final_gate_deleted())


async def _final_gate_deleted() -> None:
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from uuid import uuid4

    from kazsocial.modules.conversations.ports import Visibility
    from kazsocial.modules.flows.services.loop import ActionSemantics, FlowService, SendRecord
    from kazsocial.modules.governor.ports import UseKind

    deleted = SimpleNamespace(
        id=uuid4(), account_id=uuid4(), person_id=None, conversation_id=None,
        visibility=Visibility.PUBLIC, deleted_on_network_at=datetime.now(timezone.utc),
    )

    class Conversations:
        async def get_interaction(self, ctx, interaction_id):
            del ctx, interaction_id
            return deleted

    class Governor:
        async def check_feature(self, ctx, proposed):
            del ctx, proposed
            return None

    class Adapter:
        async def check(self, ctx, proposed):
            del ctx, proposed
            return ()

    class Registries:
        entries = ()

        def get(self, kind, entry_id):
            if kind is RegistryKind.NETWORKS:
                return type("Entry", (), {"module": "sample"})()
            raise KeyError(entry_id)

    service = FlowService(
        None, conversations=Conversations(), registries=Registries(),
        governor=Governor(), network=Adapter(),
    )
    record = SendRecord(
        account=SimpleNamespace(network="sample.network"), interaction=deleted,
        conversation=None, person=None, draft=SimpleNamespace(id=uuid4()),
        version=SimpleNamespace(number=1, text="hello"), digest="digest", flow=None,
        flow_action="sample.one",
        semantics=ActionSemantics("sample.one", False, UseKind.MENTION, "reply", "in_reply_to"),
        audience=None, approval_required=False, approval_policy_id=None,
    )
    assert await service._final_gate(None, record) == (
        "The interaction was deleted on its network. حُذف التفاعل على شبكته."
    )


def test_a_link_command_redeems_its_code_not_the_command() -> None:
    """Third 32: `/link abcd1234` redeems abcd1234, not the whole message."""
    from types import SimpleNamespace
    from uuid import uuid4

    from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    class Links:
        def __init__(self) -> None:
            self.codes: list[str] = []

        async def take_attempt(self, ctx, kind, sender):
            del ctx, kind, sender
            return True

        async def redeem_code(self, ctx, connection_id, code, sender, chat_type, chat_id):
            del ctx, connection_id, sender, chat_type, chat_id
            self.codes.append(code)

    links = Links()
    desk = ApprovalDesk(None, None, None, None, links=links)  # type: ignore[arg-type]
    desk.connection = SimpleNamespace(id=uuid4(), kind="channel.telegram")
    message = IncomingMessage(
        kind=MessageKind.TEXT, chat_id="chat", chat_type=ChatType.DIRECT,
        sender_id="sender", external_id="one",
        received_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        text="/link abcd1234",
    )
    asyncio.run(desk._link(None, desk.connection, message))  # type: ignore[arg-type]
    assert links.codes == ["abcd1234"]


def test_a_subject_scoped_flow_is_refused_when_it_is_created() -> None:
    """Third 33: a scope that cannot be evaluated refuses instead of never matching."""
    from uuid import uuid4

    from kazsocial.kernel.errors import PolicyRefused
    from kazsocial.kernel.registry import Registered, Registries
    from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
    from kazsocial.modules.flows.services.loop import FlowService

    class Store:
        async def create_flow(self, ctx, flow):
            raise AssertionError("the subject flow was stored")

    entries = (Registered(RegistryKind.FLOW_ACTIONS, "flows.answer", "flows", object()),)
    service = FlowService(Store(), registries=Registries(entries))  # type: ignore[arg-type]
    flow = Flow(
        id=FlowId(uuid4()), name="subject", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, subject="billing",
    )
    manager = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="subject",
        permissions=frozenset({"behaviour.manage"}),
    )
    with pytest.raises(PolicyRefused):
        asyncio.run(service.create(manager, flow))
