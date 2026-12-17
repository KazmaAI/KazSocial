"""One registry of the adapters that are installed.

Built at start from the modules, not from a list in this file. Each network
option and each channel option is constructed with the same configuration:
the database, the vault, the HTTP client and the clock, when the caller
supplied them. A stub is constructed too. Calling an outward method on it
still raises NotWired.
"""

from __future__ import annotations

import importlib
import inspect
from collections.abc import Mapping

from kazmax.kernel.base import Adapter
from kazmax.kernel.errors import ConfigError, PolicyRefused
from kazmax.kernel.registry import RegistryKind
from kazmax.modules.channels.ports import ChannelPort
from kazmax.modules.conversations.ports import NetworkPort

_INTAKE = frozenset({"polling", "stream", "webhook"})


class AdapterRegistry:
    """Network adapters by the account's network id, channel adapters by option id.

    ``ACTION_METHODS`` on the network's module is ``(action, method, role)``.
    The role is ``in_reply_to``, ``person``, ``conversation``, ``new`` or
    ``external``. ``INTAKE`` is ``polling``, ``stream`` or ``webhook``. A
    missing ``INTAKE`` means polling. Stream stays unwired: the host raises
    NotWired and does not open a socket.
    """

    def __init__(self, networks, channels, methods, intake) -> None:
        self._networks = networks
        self._channels = channels
        self._methods = methods
        self._intake = intake

    def network(self, network_id: str):
        """The adapter for a connected account's network."""
        found = self._networks.get(str(network_id))
        if found is None:
            raise ConfigError("No adapter is installed for this network. لا محول لهذه الشبكة.")
        return found

    def channel(self, channel_id: str):
        """The adapter a connection names."""
        found = self._channels.get(str(channel_id))
        if found is None:
            raise ConfigError("No adapter is installed for this channel. لا محول لهذه القناة.")
        return found

    def binding(self, network_id: str, action: str) -> tuple[str, str]:
        """The port method and the argument role for one action kind."""
        for kind, method, role in self._methods.get(str(network_id), ()):
            if kind == action:
                return method, role
        raise PolicyRefused(
            "This network does not declare that action. هذه الشبكة لا تعلن هذا الإجراء.",
            policy_id="runtime.dispatch",
        )

    def intake(self, network_id: str) -> str:
        """How this network receives interactions. Missing means polling."""
        return self._intake.get(str(network_id), "polling")


def build_registry(modules, registries, config: Mapping[str, object] | None = None) -> AdapterRegistry:
    """Construct every installed network adapter and channel adapter."""
    given = dict(config or {})
    by_id = {module.id: module for module in modules}
    networks: dict[str, object] = {}
    channels: dict[str, object] = {}
    for entry in registries.entries:
        if entry.kind is not RegistryKind.OPTIONS:
            continue
        cls = _load(getattr(entry.value, "anchor", ""))
        if not isinstance(cls, type) or not issubclass(cls, Adapter):
            continue
        if not (issubclass(cls, NetworkPort) or issubclass(cls, ChannelPort)):
            continue
        if inspect.isabstract(cls):
            continue
        instance = _construct(cls, given, registries)
        if issubclass(cls, NetworkPort):
            networks[entry.id] = instance
        else:
            channels[entry.id] = instance
    methods: dict[str, tuple] = {}
    intake: dict[str, str] = {}
    for entry in registries.entries:
        if entry.kind is not RegistryKind.NETWORKS:
            continue
        declared, mode = _declared(by_id.get(entry.module))
        methods[entry.id] = declared
        intake[entry.id] = mode
    return AdapterRegistry(networks, channels, methods, intake)


def _construct(cls, config: Mapping[str, object], registries: object):
    own = dict(config)
    try:
        return cls(own, registries=registries)
    except TypeError:
        return cls(own)


def _load(anchor: str):
    kind, _, target = anchor.partition(":")
    if kind != "py" or ":" not in target:
        return None
    module_name, _, qualname = target.partition(":")
    try:
        obj = importlib.import_module(module_name)
    except ImportError as exc:
        raise ConfigError("An installed adapter could not be imported. تعذر استيراد محول.") from exc
    for part in qualname.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def _declared(module) -> tuple[tuple, str]:
    if module is None:
        return (), "polling"
    try:
        kinds = importlib.import_module(module.package + ".kinds")
    except ImportError as exc:
        raise ConfigError("A network module has no kinds. وحدة الشبكة بلا أنواع.") from exc
    mode = getattr(kinds, "INTAKE", "polling")
    if mode not in _INTAKE:
        raise ConfigError("INTAKE must be polling, stream or webhook.")
    found = []
    for item in getattr(kinds, "ACTION_METHODS", ()):
        if len(item) != 3 or item[2] not in {"in_reply_to", "person", "conversation", "new", "external"}:
            raise ConfigError("ACTION_METHODS entries are action, method and role.")
        found.append((item[0], item[1], item[2]))
    return tuple(found), mode
