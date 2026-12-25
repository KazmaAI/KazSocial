"""One registry of the adapters that are installed.

Built at start from the modules, not from a list in this file. Each network
option and each channel option is constructed with the same configuration:
the database, the vault, the HTTP client and the clock, when the caller
supplied them. A stub is constructed too. Calling an outward method on it
still raises NotWired.

One key differs between adapters: with a database, ``config["settings"]`` is a
``SettingReader`` scoped to the adapter's own module. It replaces any value the
caller gave under that key, so no adapter is handed another module's reader.
"""

from __future__ import annotations

import importlib
import inspect
import logging
from datetime import timedelta
from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import MAX_DEFER_S
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.channels.ports import ChannelPort
from kazsocial.modules.conversations.ports import ConnectForm, NetworkPort

_INTAKE = frozenset({"polling", "stream", "webhook"})

logger = logging.getLogger(__name__)


class PollIntervalError(ConfigError):
    """A network adapter's ``POLL_INTERVAL_S`` is not a number of seconds."""

    code = "poll_interval"


def poll_interval(adapter) -> float:
    """The adapter's own shortest seconds between polls, 0 when it declares none."""
    value = getattr(adapter, "POLL_INTERVAL_S", None)
    if value is None:
        return 0.0
    # Not-a-number and infinity fail the range test too.
    if isinstance(value, bool) or not isinstance(value, int | float) or not (
        0 <= value <= MAX_DEFER_S
    ):
        name = str(getattr(adapter, "option_id", "") or type(adapter).__name__)
        raise PollIntervalError(
            f"{name}: POLL_INTERVAL_S must be a number of seconds from 0 to {MAX_DEFER_S:.0f}. "
            f"{name}: يجب أن يكون POLL_INTERVAL_S عدد ثوان من 0 إلى {MAX_DEFER_S:.0f}."
        )
    return float(value)


def content_max_age(adapter) -> timedelta | None:
    """The adapter's storage limit, None when it declares none."""
    value = getattr(adapter, "CONTENT_MAX_AGE", None)
    if value is None:
        return None
    if not isinstance(value, timedelta) or value <= timedelta(0):
        name = str(getattr(adapter, "option_id", "") or type(adapter).__name__)
        raise ConfigError(
            f"{name}: CONTENT_MAX_AGE must be a positive timedelta. "
            f"{name}: يجب أن يكون CONTENT_MAX_AGE مدة موجبة من نوع timedelta."
        )
    return value


class AdapterRegistry:
    """Network adapters by the account's network id, channel adapters by option id.

    ``ACTION_METHODS`` on the network's module is ``(action, method, role)``.
    The role is ``in_reply_to``, ``person``, ``conversation``, ``new`` or
    ``external``. ``INTAKE`` is ``polling``, ``stream`` or ``webhook``. A
    missing ``INTAKE`` means polling. A ``stream`` network's ``open_stream``
    is held by the worker for each account.
    """

    def __init__(self, networks, channels, methods, intake, about=None) -> None:
        self._networks = networks
        self._channels = channels
        self._methods = methods
        self._intake = intake
        #: Network id to the module that brings it and that module's title.
        self._about = about or {}
        #: Networks left out for a bad interval, each said once.
        self._unpolled: set[str] = set()

    def streamed(self) -> tuple[str, ...]:
        """The networks that deliver over a connection held open."""
        return tuple(network for network in self._networks if self.intake(network) == "stream")

    def polled(self) -> dict[str, float]:
        """Each polled network's own shortest seconds between polls, 0 when it has none.

        A network whose interval cannot be read is not polled, and the others are.
        """
        found: dict[str, float] = {}
        for network, adapter in self._networks.items():
            if self.intake(network) != "polling":
                continue
            try:
                if callable(getattr(adapter, "fetch_new", None)):
                    found[network] = poll_interval(adapter)
            except Exception as exc:  # one adapter never stops the rest
                if network not in self._unpolled:
                    self._unpolled.add(network)
                    logger.warning(
                        "The network %s is not polled: %s", network, type(exc).__name__,
                    )
        return found

    def offered(self) -> tuple[tuple[str, str, Bilingual, ConnectForm], ...]:
        """Each installed network: its id, its module, its title and how to connect."""
        return tuple(
            (network, module, title, getattr(self._networks[network], "CONNECT", ConnectForm()))
            for network, (module, title) in sorted(self._about.items()))

    def content_limits(self) -> dict[str, timedelta]:
        """Each network that limits how long its content is kept, and for how long."""
        found = {
            network: content_max_age(adapter) for network, adapter in self._networks.items()
        }
        return {network: age for network, age in found.items() if age is not None}

    def network(self, network_id: str):
        """The adapter for a connected account's network."""
        found = self._networks.get(str(network_id))
        if found is None:
            raise ConfigError("No adapter is installed for this network. لا محول لهذه الشبكة.")
        return found

    def streaming_channels(self) -> tuple[str, ...]:
        """The chat adapters that deliver over a connection held open."""
        return tuple(
            option for option, adapter in self._channels.items()
            if getattr(adapter, "STREAMS", False) is True)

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


def build_registry(
    modules, registries, config: Mapping[str, object] | None = None,
    *, module_config: Mapping[str, Mapping[str, object]] | None = None,
) -> AdapterRegistry:
    """Construct every installed network adapter and channel adapter.

    Each adapter gets *config*, then *module_config* for its module's id, then
    *module_config* for its own network or channel id, which wins. No adapter
    sees another's entry. A key that names no adapter is refused, and so is an
    entry that replaces ``settings``.
    """
    given = dict(config or {})
    mine = {str(key): dict(value) for key, value in (module_config or {}).items()}
    for key, value in mine.items():
        if "settings" in value:
            raise ConfigError(
                f"module_config['{key}'] cannot replace settings. "
                f"لا يجوز أن يستبدل module_config['{key}'] الإعدادات."
            )
    used: set[str] = set()
    reader = _reader(registries) if given.get("database") is not None else None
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
        own = dict(given)
        for key in (entry.module, entry.id):
            own.update(mine.get(key, {}))
            used.add(key)
        if reader is not None:
            own["settings"] = reader(
                {"database": given["database"], "modules": tuple(modules), "module_id": entry.module},
                registries=registries,
            )
        instance = _construct(cls, own, registries)
        if issubclass(cls, NetworkPort):
            networks[entry.id] = instance
        else:
            channels[entry.id] = instance
    unused = sorted(set(mine) - used)
    if unused:
        raise ConfigError(
            f"module_config['{unused[0]}'] names no installed module or adapter. "
            f"module_config['{unused[0]}'] لا يسمي وحدة أو محولا مثبتا."
        )
    methods: dict[str, tuple] = {}
    intake: dict[str, str] = {}
    about: dict[str, tuple] = {}
    for entry in registries.entries:
        if entry.kind is not RegistryKind.NETWORKS:
            continue
        declared, mode = _declared(by_id.get(entry.module))
        methods[entry.id] = declared
        if entry.id in networks and entry.module in by_id:
            about[entry.id] = (entry.module, by_id[entry.module].manifest.title)
        intake[entry.id] = mode
        if mode == "polling" and entry.id in networks:
            poll_interval(networks[entry.id])
        if entry.id in networks:
            content_max_age(networks[entry.id])
    return AdapterRegistry(networks, channels, methods, intake, about)


def _reader(registries):
    """The class behind ``profiles.settings.read``; None when profiles is not installed.

    Loaded from its option, as every adapter here is, so this module does not
    import another module's adapter.
    """
    for entry in registries.entries:
        if entry.kind is RegistryKind.OPTIONS and entry.id == "profiles.settings.read":
            return _load(entry.value.anchor)
    return None


def _construct(cls, config: Mapping[str, object], registries: object):
    try:
        return cls(dict(config), registries=registries)
    except TypeError:
        return cls(dict(config))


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
