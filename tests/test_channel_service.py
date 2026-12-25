"""The channel service: connect, disconnect, health, links and the mention gate."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.modules.security.ports import SecretRef, SecretRefId
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import PolicyRefused, RefusedBeforeEffect, UnknownOutcome
from kazsocial.modules.channels.ports import (
    ChannelConnection, ChatType, ConnectionCheck,
)
from kazsocial.modules.channels.services.service import ChannelService

run = asyncio.run
CTX = Context(tenant_id=uuid4(), actor=Actor(ActorKind.MEMBER, uuid4()), trace_id="t")


def _connection(**extra) -> ChannelConnection:
    fields = {"id": uuid4(), "kind": "telegram", "name": "desk", "adapter": "channel.telegram",
              "secret_refs": {"bot_token": f"secret://{uuid4()}"}}
    return ChannelConnection(**{**fields, **extra})


class _Store:
    def __init__(self, stored=None):
        self.stored, self.saved, self.health = stored, [], []

    async def create_connection(self, ctx, connection):
        self.stored = connection
        self.saved.append(connection)
        return connection

    async def update_connection(self, ctx, connection):
        self.stored = connection
        self.saved.append(connection)
        return connection

    async def get_connection(self, ctx, connection_id):
        return self.stored

    async def list_connections(self, ctx, kind=None):
        return () if self.stored is None else (self.stored,)

    async def record_health(self, ctx, connection_id, error_code):
        self.health.append(error_code)


class _Vault:
    def __init__(self):
        self.put_values = []
        self.refs, self.destroyed = [], []

    async def delete(self, ctx, ref):
        self.destroyed.append(ref.id)

    async def put(self, ctx, name, value, *, purpose):
        self.put_values.append(value.reveal())
        ref = SecretRef(SecretRefId(uuid4()))
        self.refs.append(ref.id)
        return ref


class _Effects:
    def __init__(self):
        self.kinds = []

    async def perform(self, ctx, intent, act, *, autonomous):
        self.kinds.append(intent.kind)
        record = SimpleNamespace(id=uuid4())
        try:
            return await act(record)
        except RefusedBeforeEffect as exc:
            return EffectResult(Outcome.REFUSED, record.id, detail=exc.safe_message)
        except UnknownOutcome:
            return EffectResult(Outcome.UNKNOWN, record.id)


class _Adapter:
    def __init__(self, check=ConnectionCheck(True, "bot"), fails=None):
        self.check, self.fails, self.calls = check, fails, []

    async def connect(self, ctx, connection, url):
        self.calls.append(("connect", url))
        if self.fails:
            raise self.fails
        return self.check

    async def disconnect(self, ctx, connection):
        self.calls.append(("disconnect",))

    async def health(self, ctx, connection):
        return self.check

    async def register_commands(self, ctx, connection, commands):
        self.calls.append(("commands", tuple(item.name for item in commands)))


async def _allow(ctx, member_id, permission, workspace_id):
    return permission == "channel.manage"


async def _deny(ctx, member_id, permission, workspace_id):
    return False


def _service(store, adapter, vault=None, effects=None, may=_allow):
    return ChannelService(
        store, None, None, {"channel.telegram": adapter},
        webhook_url="https://hooks.invalid/{key}", secrets=vault or _Vault(),
        effects=effects or _Effects(), may=may,
    )


def test_connect_keeps_a_new_secret_and_enables_only_after_the_app_agrees() -> None:
    store, adapter, vault, effects = _Store(), _Adapter(), _Vault(), _Effects()
    check = run(_service(store, adapter, vault, effects).connect(CTX, _connection()))
    assert check.ok and len(vault.put_values) == 1
    assert store.saved[0].enabled is False and store.saved[-1].enabled is True
    assert store.saved[-1].secret_refs["webhook_secret"].startswith("secret://")
    assert store.saved[-1].bot_identity == "bot"
    url = adapter.calls[0][1]
    assert url.startswith("https://hooks.invalid/") and "{key}" not in url
    assert "channel.connect" in effects.kinds and "channel.commands" in effects.kinds


def test_a_refused_connect_leaves_the_connection_off() -> None:
    store, vault = _Store(), _Vault()
    check = run(_service(store, _Adapter(ConnectionCheck(False, problems=("no",))), vault).connect(
        CTX, _connection()))
    assert check.ok is False and check.problems == ("no",) and store.stored.enabled is False
    # The secret made for the refused connection is destroyed, and named no longer.
    assert vault.refs and set(vault.refs) <= set(vault.destroyed)
    assert store.stored.secret_refs == {}


def test_an_unknown_connect_leaves_it_off_and_says_so() -> None:
    store = _Store()
    with pytest.raises(UnknownOutcome):
        run(_service(store, _Adapter(fails=UnknownOutcome("unsure"))).connect(CTX, _connection()))
    assert store.stored.enabled is False


def test_disconnect_turns_it_off_first() -> None:
    store, adapter = _Store(_connection()), _Adapter()
    run(_service(store, adapter).disconnect(CTX, store.stored.id))
    assert store.stored.enabled is False and adapter.calls == [("disconnect",)]


def test_health_stores_the_failure() -> None:
    store = _Store(_connection())
    run(_service(store, _Adapter(ConnectionCheck(False))).check_health(CTX, store.stored.id))
    run(_service(store, _Adapter()).check_health(CTX, store.stored.id))
    assert store.health == ["health_failed", None]


def test_a_code_is_only_for_oneself() -> None:
    service = _service(_Store(_connection()), _Adapter())
    with pytest.raises(PolicyRefused):
        run(service.issue_link_code(CTX, uuid4(), "telegram"))


def test_in_a_group_only_a_mention_counts_when_gated() -> None:
    service = _service(_Store(), _Adapter())
    group = SimpleNamespace(chat_type=ChatType.GROUP, mentions_bot=False)
    assert run(service.mention_gate(CTX, _connection(), group)) is False
    assert run(service.mention_gate(CTX, _connection(mention_gated=False), group)) is True
    direct = SimpleNamespace(chat_type=ChatType.DIRECT, mentions_bot=False)
    assert run(service.mention_gate(CTX, _connection(), direct)) is True


@pytest.mark.parametrize("may", [_deny, None])
def test_without_the_right_nothing_is_connected_or_disconnected(may) -> None:
    store, adapter = _Store(_connection()), _Adapter()
    service = _service(store, adapter, may=may)
    for call in (
        service.connect(CTX, _connection()), service.disconnect(CTX, store.stored.id),
        service.check_health(CTX, store.stored.id),
    ):
        with pytest.raises(PolicyRefused):
            run(call)
    assert store.saved == [] and adapter.calls == []
