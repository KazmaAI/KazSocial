"""Channel and network calls use the port's types, including a method added later."""

from __future__ import annotations

import inspect

from kazsocial.kernel.context import Context
from kazsocial.modules.channels.ports import (
    ChannelConnection, ChannelPort, CommandSpec, OutgoingFile, OutgoingMessage,
)
from kazsocial.modules.conversations.ports import NetworkPort
from kazsocial.options.gates import _port_methods, _reachable_args


def _by_name(method: object) -> dict[str, object]:
    args, kwargs = _reachable_args(method)
    signature = inspect.signature(method)  # type: ignore[arg-type]
    names = [name for name in signature.parameters if name != "self"]
    bound = dict(zip(names, args, strict=False))
    bound.update(kwargs)
    return bound


def test_every_channel_and_network_method_is_called_with_the_ports_types() -> None:
    """Slack 8: a connection is a connection, and a new method is not skipped."""
    leave = _by_name(ChannelPort.leave_chat)
    assert isinstance(leave["connection"], ChannelConnection)
    sent = _by_name(ChannelPort.send_message)
    assert isinstance(sent["message"], OutgoingMessage)
    assert not isinstance(sent["message"], type(sent["connection"]))
    filed = _by_name(ChannelPort.send_file)
    assert isinstance(filed["file"], OutgoingFile)
    listed = _by_name(ChannelPort.register_commands)
    assert isinstance(listed["commands"], tuple)
    assert listed["commands"] and isinstance(listed["commands"][0], CommandSpec)

    async def nudge(self, ctx: Context, connection: ChannelConnection) -> None:
        del self, ctx, connection

    ChannelPort.nudge = nudge  # type: ignore[attr-defined]
    try:
        class Box(ChannelPort):
            option_id = "box.channel"

        assert "nudge" in _port_methods(Box)
        fresh = _by_name(ChannelPort.nudge)
    finally:
        del ChannelPort.nudge
    assert isinstance(fresh["connection"], ChannelConnection)
    assert isinstance(fresh["ctx"], Context)

    channel_names = {
        name for name, value in ChannelPort.__dict__.items()
        if inspect.iscoroutinefunction(value)
    }
    network_names = {
        name for name, value in NetworkPort.__dict__.items()
        if inspect.iscoroutinefunction(value)
    }

    class Both(ChannelPort, NetworkPort):
        option_id = "both.channel"

    called = set(_port_methods(Both))
    assert channel_names <= called
    assert network_names <= called
