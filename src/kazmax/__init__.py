"""KazmaX: an AI agent on X with memory, controlled from chat apps.

Every option the framework will ever offer is declared from day 0 in
:mod:`kazmax.options` and has its place in the code. An option is either
*wired* (it works) or a *stub* (its contract and class exist, and calling it
raises :class:`kazmax.kernel.errors.NotWired`). Wiring an option never changes
the core: see ``docs/06-architecture.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

__version__ = "0.0.0"


def _say(en: str, ar: str) -> str:
    return f"{en} {ar}"


_REGISTRIES = _say(
    "The registries could not be built, so KazmaX will not serve.",
    "تعذر بناء السجلات، ولن يعمل KazmaX.",
)
_MIGRATIONS = _say(
    "The migrations failed, so KazmaX will not serve.",
    "فشل الترحيل، ولن يعمل KazmaX.",
)
_RULES = _say(
    "The rules were not installed, so KazmaX will not serve.",
    "لم تُثبَّت القواعد، ولن يعمل KazmaX.",
)
_WINDOW = _say(
    "A request timeout meets a stale delivery, so KazmaX will not serve.",
    "مهلة الطلب تبلغ التسليم البائد، ولن يعمل KazmaX.",
)
_LAYER = _say(
    "A network or a channel is not on its layer, so KazmaX will not serve.",
    "شبكة أو قناة ليست في طبقتها، ولن يعمل KazmaX.",
)
_SHAPE = _say(
    "A call does not match its port, so KazmaX will not serve.",
    "استدعاء لا يطابق منفذه، ولن يعمل KazmaX.",
)


@dataclass(frozen=True, slots=True)
class Started:
    """A start that finished. Only this object means the process may serve."""

    registries: object
    modules: tuple[object, ...]
    applied: tuple[object, ...]
    #: Network and channel adapters constructed from the installed modules.
    adapters: object | None = None


async def start(migrations: object, db: object) -> Started:
    """Build the registries, apply the migrations, then install the rules.

    A request timeout that meets the stale delivery mark refuses the start
    first. The registries come from the installed modules, including the
    ``kazmax.modules`` entry points. ``MigrationRunner.upgrade`` runs before
    ``install_rules``. Any failed step raises ``StartRefused``. The caller
    must not serve unless this function returns.
    """
    from kazmax.kernel import loader
    from kazmax.kernel.errors import ConfigError
    from kazmax.kernel.registry import registries_at_start
    from kazmax.modules.profiles.services.profiles import StartRefused, install_rules_at_start
    from kazmax.modules.storage.services.migrations import MigrationRunner

    modules = loader.find_modules()
    from kazmax.kernel.gates import collect_port_methods, readiness_problems
    from kazmax.modules.channels.ports import ChannelPort
    from kazmax.modules.conversations.ports import NetworkPort

    try:
        problems = readiness_problems(
            modules, collect_port_methods(modules, (NetworkPort, ChannelPort)),
        )
    except Exception as exc:
        raise StartRefused(_SHAPE) from exc
    if problems:
        codes = {getattr(item, "code", "") for item in problems}
        if "request_window" in codes:
            raise StartRefused(_WINDOW) from ConfigError(problems[0])
        if "wrong_port_signature" in codes:
            raise StartRefused(_SHAPE) from ConfigError(problems[0])
        raise StartRefused(_LAYER) from ConfigError(problems[0])
    try:
        registries = registries_at_start(modules)
    except ConfigError as exc:
        raise StartRefused(_REGISTRIES) from exc
    runner = MigrationRunner(migrations)
    try:
        applied = await runner.upgrade()
    except Exception as exc:
        raise StartRefused(_MIGRATIONS) from exc
    try:
        await install_rules_at_start(db, modules)
    except Exception as exc:
        raise StartRefused(_RULES) from exc
    from kazmax.modules.runtime.services.registry import build_registry

    adapters = build_registry(tuple(modules), registries, {"database": db})
    return Started(registries, tuple(modules), tuple(applied), adapters)
