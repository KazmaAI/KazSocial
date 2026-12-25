"""The module check for an ``open_stream``: a scripted connection that breaks off.

``fixtures.py`` gives ``STREAM = {"frames": [...], "external_ids": [...]}``: what
the platform sends on one connection, made up, and the ids of the messages in
it. The check plays it, breaks the connection, and connects again from the last
cursor, playing it again.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.diagnostics import note
from kazsocial.kernel.errors import DeliveryUnknown, KazSocialError
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.modules.security.ports import SocketPort

_WAIT_S = 5.0


class _Scripted(SocketPort):
    def __init__(self, frames) -> None:
        self._frames = list(frames)
        self.closed = False

    async def send(self, text: str) -> None:
        pass

    async def ping(self) -> None:
        pass

    async def receive(self):
        if not self._frames:
            raise DeliveryUnknown("The connection broke off. انقطع الاتصال.")
        return self._frames.pop(0)

    async def close(self) -> None:
        self.closed = True


class _Http:
    def __init__(self, frames) -> None:
        self.socket_given = _Scripted(frames)

    async def socket(self, ctx, request):
        del ctx, request
        return self.socket_given


async def replay(make, frames, ctx, target, cursor, config=None) -> tuple[list, _Scripted]:
    """One connection of *make*'s ``open_stream`` to its end: the events, and the socket.

    The end of *frames* breaks the connection. Ending or raising is right then;
    waiting on is a ``TimeoutError``.
    """
    http = _Http(frames)
    events = []
    stream = make({**(config or {}), "http": http}).open_stream(ctx, target, cursor)
    try:
        while True:
            try:
                events.append(await asyncio.wait_for(anext(stream), _WAIT_S))
            except StopAsyncIteration:
                break
            except DeliveryUnknown:
                break
    finally:
        await stream.aclose()
    return events, http.socket_given


def stream_problems(module_id: str, cls: type, item_type: type, fixtures, *, channel: bool) -> list[str]:
    """What is wrong with *cls*'s held connection, by *fixtures*' ``STREAM``."""
    from kazsocial.options.gates import _adapter_config, _RecordingHttp, _stand_in_connection

    declared = getattr(fixtures, "STREAM", None)
    if not (
        isinstance(declared, dict) and isinstance(declared.get("frames"), (list, tuple))
        and declared.get("external_ids")
    ):
        return [note("stream_fixture", f"{module_id}: fixtures.STREAM needs frames and external_ids")]
    frames, wanted = declared["frames"], [str(item) for item in declared["external_ids"]]
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="check",
        workspace_id=WorkspaceId(uuid4()),
    )
    config = _adapter_config(cls, _RecordingHttp(cls.__module__.split(".adapters.", 1)[0]))
    target = _stand_in_connection(cls.option_id) if channel else uuid4()

    async def play() -> str:
        first, socket = await replay(cls, frames, ctx, target, None, config)
        items = [item for event in first for item in event.items]
        if not socket.closed:
            return "open_stream leaves its connection open when it ends"
        if any(not isinstance(item, item_type) for item in items):
            return f"open_stream yields items that are not {item_type.__name__}"
        if [str(item.external_id) for item in items] != wanted:
            return "open_stream did not yield the external_ids of fixtures.STREAM, in order"
        cursors = [event.cursor for event in first if event.cursor is not None]
        if not channel and not cursors:
            return "open_stream gives no cursor to resume from"
        again, _ = await replay(
            cls, frames, ctx, target, cursors[-1] if cursors else None, config)
        repeated = [str(item.external_id) for event in again for item in event.items]
        if any(item not in wanted for item in repeated):
            return "a message that arrives again gets another external_id"
        return ""

    loop = asyncio.new_event_loop()
    try:
        found = loop.run_until_complete(play())
    except TimeoutError:
        found = "open_stream waits on after its connection broke off"
    except KazSocialError as exc:
        found = f"open_stream raised {type(exc).__name__} on the check's connection"
    except Exception as exc:  # noqa: BLE001 - shown to the developer
        found = f"open_stream raised {type(exc).__name__}: {exc}"
    finally:
        loop.close()
    return [note("stream_contract", f"{module_id}: {found}")] if found else []
