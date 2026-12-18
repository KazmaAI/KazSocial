"""The approval desk reads a secret through SecretStorePort.resolve."""

from __future__ import annotations

import asyncio
import selectors
import sys
from uuid import UUID, uuid4

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId
from kazmax.modules.channels.ports import ChannelConnection
from kazmax.modules.channels.services.desk import ApprovalDesk
from kazmax.modules.security.ports import SecretValue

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


def test_the_desk_resolves_a_secret_and_does_not_call_reveal_on_the_store() -> None:
    vault = _Vault()
    channel = _Channel(vault)
    desk = ApprovalDesk(None, channel, None, None)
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
    desk.connection = ChannelConnection(
        id=UUID("00000000-0000-7000-8000-0000000000bc"),
        kind="channel.telegram", name="desk", adapter="channel.telegram",
        secret_refs={"webhook_secret": "not-a-reference"},
    )
    _run(desk.receive(ctx, {}, b"{}"))
    assert vault.resolved == [_REF]
    assert channel.seen == ["hook-secret"]
