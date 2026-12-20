"""One supported composition of the whole runtime.

:func:`build_runtime` is the one public function that builds the runtime an
organisation needs: the stores, the governor, the effect service, the drafting
service, the flow loop, the Host, the worker and a desk for each chat
connection. It builds them from the installed modules and from
:class:`RuntimeNeeds`, the documented set of dependencies.

The composition is the answer to "what do I pass to start serving?". Nothing
here names a platform: the adapters come from the installed modules, through
the registry.

What the caller supplies:

* ``database``: the relational store (``storage``).
* ``registries`` and ``modules``: the registries and the installed modules,
  from ``registries_at_start(loader.find_modules())``.
* ``secrets``: the secret store the adapters resolve vault references with.
* ``models``: the chat model the drafting service asks.
* ``policies`` and ``moderation``: the organisation's rule and moderation
  stores. The built-in Postgres ones are declared but not wired yet, so an
  install supplies working ones.
* ``http``: the HTTP client. The pinned client is built when it is omitted.
* ``registry``: an adapter registry already built and configured. One is
  built from the modules when it is omitted.
* ``connections``: the chat connections, one desk each. The first desk opens
  approval requests for the flow loop.
* ``clock``, ``allow_private``, ``lease_s``: the worker's clock, the local
  addresses flag for the adapters, and the claim lease in seconds.

``Runtime.start()`` starts the one worker; ``Runtime.stop()`` stops it and
waits for its unit, so nothing stays open or claimed.

Ownership: the caller owns the database, the HTTP client and the registries it
passes in, and closes them when it is done. The runtime owns only the worker's
task, and ``stop`` ends it. A start that fails leaves nothing running.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from kazmax.modules.agent.services.drafting import DraftingService
from kazmax.modules.channels.ports import ChannelConnection
from kazmax.modules.channels.services.desk import ApprovalDesk
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.effects.adapters.effects import PostgresEffectJournal
from kazmax.modules.effects.services.service import EffectService
from kazmax.modules.flows.adapters.postgres import PostgresFlowStore
from kazmax.modules.flows.services.loop import FlowService
from kazmax.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazmax.modules.governor.adapters.postgres import PostgresCircuitStore, PostgresDecisionLog
from kazmax.modules.governor.services.decide import Governor
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.runtime.services.registry import build_registry
from kazmax.modules.runtime.services.worker import RuntimeWorker
from kazmax.modules.security.adapters.http import PinnedHttpClient


@dataclass(frozen=True, slots=True)
class RuntimeNeeds:
    """The documented dependencies of :func:`build_runtime`."""

    database: object
    registries: object
    modules: Sequence[object]
    secrets: object
    models: object
    policies: object
    moderation: object
    http: object | None = None
    registry: object | None = None
    connections: tuple[ChannelConnection, ...] = ()
    clock: Callable[[], datetime] | None = None
    allow_private: bool = False
    lease_s: float = 60.0
    #: The worker's bounded idle check (``runtime.worker.idle_s``).
    idle_s: float | None = None
    #: How many organisations' units run together (``runtime.worker.units``),
    #: lowered to the database pool's limit.
    max_units: int | None = None


@dataclass
class Runtime:
    """The built runtime. ``start`` runs stored work; ``stop`` leaves nothing open."""

    database: object
    registry: object
    store: object
    journal: object
    flows: object
    governor: object
    effects: object
    drafting: object
    flow: object
    host: object
    worker: RuntimeWorker
    desks: dict[str, ApprovalDesk] = field(default_factory=dict)
    started: bool = False

    @property
    def desk(self) -> ApprovalDesk | None:
        """The first connection's desk, which opens the flow loop's requests."""
        return next(iter(self.desks.values()), None)

    def desk_for(self, connection_id) -> ApprovalDesk | None:
        """The desk of one connection id."""
        return self.desks.get(str(connection_id))

    async def start(self) -> None:
        """Start the one worker. Every organisation with stored work is served.

        A start that fails half way leaves nothing running: the runtime is not
        marked started, and a later start tries again.
        """
        if self.started:
            return
        self.worker.start()
        self.started = True

    async def stop(self) -> None:
        """Stop the worker and wait for its unit. Nothing stays claimed or open.

        The runtime owns only the worker's task. The caller owns the database,
        the HTTP client and the registries it supplied, and closes them.
        """
        if not self.started:
            return
        self.started = False
        await self.worker.stop()


def build_runtime(needs: RuntimeNeeds) -> Runtime:
    """Build the whole runtime from the installed modules and *needs*.

    One call is enough. The returned object exposes each part for a caller
    that must reach one (a proof, a desk for another connection), and
    ``start``/``stop`` run it.
    """
    config = {"database": needs.database}
    registry = needs.registry
    if registry is None:
        registry = build_registry(needs.modules, needs.registries, {
            "database": needs.database,
            "http": needs.http if needs.http is not None else PinnedHttpClient(),
            "secrets": needs.secrets,
            "allow_private": needs.allow_private,
        })
    store = PostgresConversationStore(config, registries=needs.registries)
    journal = PostgresEffectJournal(config)
    flow_store = PostgresFlowStore(config)
    switches = PostgresKillSwitch(config)
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), switches,
        needs.policies, None, store, None, needs.moderation, needs.registries,
        needs.database, registry,
    )
    effects = EffectService(journal, switches, None)  # type: ignore[arg-type]
    drafting = DraftingService(None, needs.models)  # type: ignore[arg-type]
    holder: list = []

    def wake(ctx, account_id=None) -> None:
        if holder:
            holder[0].wake(ctx, account_id)

    desks: dict[str, ApprovalDesk] = {}
    for connection in needs.connections:
        desk = ApprovalDesk(
            needs.database, registry.channel(connection.adapter),  # type: ignore[attr-defined]
            governor._open_request, governor._mark_executed,
            adapters=registry, registries=needs.registries, effects=effects, wake=wake,
        )
        desk.connection = connection
        desks[str(connection.id)] = desk
    first = next(iter(desks.values()), None)
    flow = FlowService(
        flow_store, store, needs.registries, governor, effects, None, drafting, first,
        registry, modules=needs.modules,
    )
    host = Host(
        registry, store, flow, clock=needs.clock, wake=wake,
    )
    worker = RuntimeWorker(
        host, flow, clock=needs.clock, lease_s=needs.lease_s,
        tenants=getattr(needs.database, "tenant_ids", None), idle_s=needs.idle_s,
        max_units=_unit_bound(needs),
    )
    holder.append(worker)
    return Runtime(
        database=needs.database, registry=registry, store=store, journal=journal,
        flows=flow_store, governor=governor, effects=effects, drafting=drafting,
        flow=flow, host=host, worker=worker, desks=desks,
    )


def _unit_bound(needs: RuntimeNeeds) -> int:
    """The worker's unit bound: the declared setting, never past the pool."""
    from kazmax.modules.runtime.settings import units_at_once

    bound = units_at_once(needs.max_units)
    limit = getattr(needs.database, "pool_limit", None)
    if isinstance(limit, int) and limit > 0:
        bound = min(bound, limit)
    return bound
