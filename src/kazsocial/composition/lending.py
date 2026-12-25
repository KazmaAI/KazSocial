"""What an adapter is lent of the runtime's services."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.registry import RegistryKind


#: What the runtime lends a network or channel adapter that declares it, and no more.
#: Sending stays with the runtime: nothing here writes the journal, a flow or
#: a decision.
_LENDABLE: dict[str, tuple[str, ...]] = {
    "store": (
        "save_account", "get_account", "get_person", "get_interaction", "template_name",
    ),
    "journal": ("get",),
    "flows": ("runs_for_interaction",),
    "objects": ("get",),
}


class _Lent:
    """The declared calls of one of the runtime's services, and nothing else."""

    def __init__(self, service: object, calls: Sequence[str]) -> None:
        for name in calls:
            setattr(self, name, _forward(getattr(service, name)))


def _forward(method):
    async def call(*args, **kwargs):
        return await method(*args, **kwargs)

    return call


class _ChannelAdapters(Mapping):
    """The registry's chat apps by option id, each asked when it is needed."""

    def __init__(self, registry) -> None:
        self._registry = registry

    def __getitem__(self, key: str):
        try:
            return self._registry.channel(key)
        except ConfigError:
            raise KeyError(key) from None

    def __iter__(self):
        return iter(())

    def __len__(self) -> int:
        return 0


def _member_may(database):
    """Whether a member holds a permission, as the database answers it."""

    async def may(ctx, member_id, permission: str, workspace_id) -> bool:
        async def work(session):
            return await session.fetch_value(
                "select kazsocial_member_may(%s, %s, %s, %s, null, "
                "kazsocial_workspace_org_unit(%s, %s))",
                (ctx.tenant_id, member_id, permission, workspace_id,
                 ctx.tenant_id, workspace_id),
            )

        return await database.transaction(ctx, work) is True

    return may


def _lend(registry, registries, services: Mapping[str, object]) -> None:
    """Give each network adapter what its class declares it needs.

    A declaration that asks for more than is lent is a refusal to build, not a
    quiet gap that would show at the first call.
    """
    for entry in registries.entries:
        if entry.kind is RegistryKind.NETWORKS:
            find = registry.network
        elif entry.kind is RegistryKind.OPTIONS:
            find = getattr(registry, "channel", None)
        else:
            continue
        if find is None:
            continue
        try:
            adapter = find(entry.id)
        except ConfigError:
            continue
        needs = getattr(type(adapter), "runtime_needs", None)
        if needs is None:
            continue
        for name, calls in needs.items():
            if (
                name not in _LENDABLE or isinstance(calls, str)
                or not set(calls) <= set(_LENDABLE[name])
            ):
                raise ConfigError(
                    f"'{entry.id}' declares a need the runtime does not lend: {name}. "
                    f"'{entry.id}' يعلن حاجة لا يعيرها وقت التشغيل: {name}."
                )
            if name not in services:  # nothing to lend: the adapter refuses at its call
                continue
            current = adapter.config.get(name)
            if current is None or isinstance(current, _Lent):
                adapter.config[name] = _Lent(services[name], tuple(calls))
