"""The desk's reads: a failure raises, and a missing secret refuses by name."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.security.ports import SecretValue
from test_start import run

_TENANT = "00000000-0000-7000-8000-0000000000f1"


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="desk-read",
    )


def _connection(**kwargs) -> ChannelConnection:
    return ChannelConnection(
        id=uuid4(), kind="channel.telegram", name="desk", adapter="channel.telegram", **kwargs,
    )


class _Down:
    """A database whose read fails."""

    async def transaction(self, ctx, work, **kwargs):
        raise RuntimeError("the database is down")


class _Channel:
    def __init__(self, vault=None) -> None:
        self.config = {} if vault is None else {"secrets": vault}


class _Vault:
    def __init__(self, answer) -> None:
        self._answer = answer

    async def resolve(self, ctx, ref):
        if isinstance(self._answer, Exception):
            raise self._answer
        return SecretValue(self._answer)


def test_a_failed_connection_read_is_not_a_closed_channel() -> None:
    desk = ApprovalDesk(_Down(), None, None, None)
    desk.connection = _connection()
    with pytest.raises(RuntimeError, match="down"):
        run(desk._open(_ctx()))


def test_a_failed_secret_read_raises() -> None:
    desk = ApprovalDesk(None, None, None, None)
    channel = _Channel(_Vault(RuntimeError("the vault is unreachable")))
    with pytest.raises(RuntimeError, match="unreachable"):
        run(desk._webhook_secret(
            _ctx(), _connection(secret_refs={"webhook_secret": f"secret://{uuid4()}"}), channel,
        ))


def test_a_missing_secret_refuses_by_name() -> None:
    from kazsocial.kernel.errors import ConfigError

    desk = ApprovalDesk(None, None, None, None)
    with pytest.raises(ConfigError, match="secret"):
        run(desk._webhook_secret(_ctx(), _connection(), _Channel(_Vault("unused"))))


def test_a_failed_reviewer_read_raises() -> None:
    desk = ApprovalDesk(_Down(), None, None, None)
    with pytest.raises(RuntimeError, match="down"):
        run(desk._may_review(_ctx(), uuid4(), uuid4()))


def test_an_unrouted_webhook_is_refused() -> None:
    from kazsocial.modules.channels.services.service import ChannelService

    class _NoRoute:
        async def route(self, key):
            return None

    reply = run(ChannelService(_NoRoute(), None, None, {}).receive_webhook("k", {}, {}, b"{}"))
    assert reply.status == 401


def test_a_failed_route_raises() -> None:
    from kazsocial.modules.channels.services.service import ChannelService

    class _DownRoute:
        async def route(self, key):
            raise RuntimeError("the database is down")

    with pytest.raises(RuntimeError, match="down"):
        run(ChannelService(_DownRoute(), None, None, {}).receive_webhook("k", {}, {}, b"{}"))


def test_a_failed_desk_read_raises() -> None:
    from kazsocial.modules.channels.services.service import ChannelService

    class _Store:
        async def route(self, key):
            return (TenantId(UUID(_TENANT)), _connection())

    class _Desks:
        async def for_connection(self, ctx, connection):
            raise RuntimeError("the desk read failed")

    with pytest.raises(RuntimeError, match="desk read"):
        run(ChannelService(_Store(), None, None, {}, desks=_Desks()).receive_webhook(
            "k", {}, {}, b"{}",
        ))
