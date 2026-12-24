"""The approval desk reads a secret through SecretStorePort.resolve."""

from __future__ import annotations

import asyncio
import selectors
import sys
from uuid import UUID, uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.security.ports import SecretValue

_REF = "secret://00000000-0000-7000-8000-0000000000aa"


def _run(coro):
    if sys.platform == "win32":
        loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        return asyncio.run(coro, loop_factory=loop)
    return asyncio.run(coro)


class _Vault:
    def __init__(self) -> None:
        self.resolved: list[str] = []

    async def reveal(self, ref: str) -> str:
        raise AssertionError(ref)

    async def resolve(self, ctx: object, ref: object) -> SecretValue:
        del ctx
        uri = ref.uri() if hasattr(ref, "uri") else str(ref)
        self.resolved.append(uri)
        return SecretValue("hook-secret")


class _Channel:
    def __init__(self, vault: _Vault) -> None:
        self.config = {"secrets": vault}
        self.seen: list[str] = []

    async def verify_webhook(self, headers, body, secret: str) -> bool:
        del headers, body
        self.seen.append(secret)
        return False

    async def parse_webhook(self, headers, body):
        del headers, body
        return ()


class _Open:
    """The connection is active and the channel option is on. No other rows."""

    async def transaction(self, ctx, work):
        del ctx

        class Session:
            async def fetch_value(self, sql, args):
                del args
                if "channel_connections" in sql:
                    return "active"
                return True

        return await work(Session())


class _Regs:
    def __init__(self) -> None:
        from types import SimpleNamespace

        from kazsocial.kernel.registry import RegistryKind

        self.entries = (SimpleNamespace(
            kind=RegistryKind.OPTIONS, id="channel.telegram", module="channels",
            value=SimpleNamespace(notes=""),
        ),)


def test_the_desk_resolves_a_secret_and_does_not_call_reveal_on_the_store() -> None:
    vault = _Vault()
    channel = _Channel(vault)
    desk = ApprovalDesk(_Open(), channel, None, None, registries=_Regs())
    desk.connection = ChannelConnection(
        id=UUID("00000000-0000-7000-8000-0000000000bb"),
        kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": _REF},
    )
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="desk",
    )
    _run(desk.receive(ctx, {}, b"{}"))
    assert vault.resolved == [_REF]
    assert channel.seen == ["hook-secret"]
    other = ApprovalDesk(_Open(), channel, None, None, registries=_Regs())
    other.connection = ChannelConnection(
        id=UUID("00000000-0000-7000-8000-0000000000bc"),
        kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": "not-a-reference"},
    )
    # A reference that is not one is a named refusal, not a silent drop.
    import pytest

    from kazsocial.kernel.errors import ConfigError

    with pytest.raises(ConfigError):
        _run(other.receive(ctx, {}, b"{}"))
    assert vault.resolved == [_REF]
    assert channel.seen == ["hook-secret"]
