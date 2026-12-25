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
  When it is omitted, the built-in vault over ``database`` is built, reading
  the declared local master key file at ``master_key_path``.
* ``master_key_path``: the install's master key file
  (``settings.secrets.master_key_path``). Only the vault is given it.
  Each adapter also gets ``config["settings"]``, which reads its organisation's
  applied settings (``SettingReader``), scoped to the adapter's module.
* ``models``: the chat model the drafting service asks.
* ``policies`` and ``moderation``: the organisation's rule and moderation
  stores. The built-in Postgres stores are the defaults: they read what a
  decision needs, answer with no rule when none is stored, and raise when a
  read fails (the governor then denies). Their writes are still unwired.
* ``http``: the HTTP client. The pinned client is built when it is omitted.
* ``module_config``: each module's or adapter's own configuration, such as the
  platform's real host in ``base_url``. It cannot be given with ``registry``.
* ``registry``: an adapter registry already built and configured. One is
  built from the modules when it is omitted.

A network adapter that needs one of the runtime's own services says so on its
class, and :func:`build_runtime` lends it those calls and no others before it
returns::

    runtime_needs = {"journal": ("get",), "store": ("get_account",)}

Each entry becomes ``config[name]``, an object with only the named methods.
``store`` lends ``save_account``, ``get_account``, ``get_person``,
``get_interaction`` and ``template_name``; ``journal`` lends ``get``; ``flows`` lends
``runs_for_interaction``; ``objects`` lends ``get`` from the ``objects`` store when one
is given, to a channel that sends files. Any other name stops the build. A value the caller
gave in ``module_config`` is kept. An adapter that declares nothing gets
nothing new.
* ``connections``: chat connections to seed before storage is read. The desks
  are found per request by the organisation and the connection it names, and
  storage is read each time, so a connection added or disabled while running
  needs no restart.
* ``clock``, ``allow_private``, ``lease_s``: the worker's clock, the local
  addresses flag for the adapters, and the claim lease in seconds.

``Runtime.start()`` starts the one worker; ``Runtime.stop()`` stops it and
waits for its unit, so nothing stays open or claimed.

Ownership: the caller owns the database, the HTTP client and the registries it
passes in, and closes them when it is done. The runtime owns only the worker's
task, and ``stop`` ends it. A start that fails leaves nothing running.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from kazsocial.kernel.webhooks import check_address_template
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.runtime.services.jobs import job_lender
from kazsocial.modules.runtime.services.streams import ChannelStreams
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
from kazsocial.modules.conversations.services.audience import AudienceService
from kazsocial.modules.conversations.services.upkeep import InboxUpkeep
from kazsocial.modules.conversations.services.inbox import InboxService
from kazsocial.modules.conversations.services.private import ThreadService
from kazsocial.modules.conversations.services.drafts import DraftService
from kazsocial.modules.governor.services.service import ApprovalService
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.analytics.services.metrics import MetricsService
from kazsocial.modules.analytics.adapters.store import PostgresAnalyticsStore
from kazsocial.modules.analytics.adapters.sentiment import ModelSentiment
from kazsocial.modules.analytics.adapters.topics import ModelTopics
from kazsocial.modules.analytics.adapters.counts import PostgresCounts
from kazsocial.modules.channels.adapters.store_postgres import (
    PostgresChannelLinks, PostgresChannelOutbox, PostgresChannelStore,
)
from kazsocial.modules.channels.notifiers.store_postgres import PostgresNotificationStore
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.channels.services.notifications import NotificationService
from kazsocial.modules.channels.services.service import ChannelService
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.adapters.postgres import (
    PostgresCircuitStore, PostgresDecisionLog, PostgresPolicyStore,
)
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.registry import build_registry
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.models.adapters.store import PostgresModelStore
from kazsocial.modules.audit.adapters.audit import PostgresAuditLog
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresApprovalStore
from kazsocial.modules.audit.services.service import AuditService
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.composition.first_flows import on_connect
from kazsocial.modules.agent.adapters.records import PostgresAgentRecords
from kazsocial.composition.desks import DeskDirectory
from kazsocial.composition.switches import _DraftsWhileActive, _SwitchesWhileActive, _WakingApprovals
from kazsocial.composition.lending import _ChannelAdapters, _LENDABLE, _lend, _member_may
from kazsocial.composition.parts import (
    _NO_FILES, _OrganisationModels, _agent_runtime, _behaviour, _build_part, _has_x, _jobs,
    _knowledge, _model_policy, _moderation, _rule_services, _say_off, _stopped, _unit_bound,
    _x_network, _x_parts, policy_from,
)
from kazsocial.composition.privacy import _Privacy, _check_erasers, _privacy_parts
from kazsocial.composition.needs import RuntimeNeeds
from kazsocial.composition.database_role import prepare_runtime_role


logger = logging.getLogger(__name__)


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
    directory: DeskDirectory
    maintenance: object
    #: The one channel service: webhooks in, by their routed connection.
    channels: object
    #: Chat connections, read and written the one way.
    connections: object
    #: Notices to members.
    notifications: object = None
    #: The periodic jobs, started and stopped with the worker.
    jobs: object = None
    models: object = None
    moderation: object = None
    knowledge: object = None
    #: The organisation's voice: the profile, stances, styles and occasions services.
    behaviour: object = None
    #: The audit record's service.
    audit: object = None
    #: Consent, requests, retention and forgetting by name; empty without the master key.
    privacy: Mapping[str, object] = field(default_factory=dict)
    #: The services that write approval, timing, engagement, escalation and crisis rules.
    rules: Mapping[str, object] = field(default_factory=dict)
    #: The staff's inbox, private threads and drafts.
    inbox: Mapping[str, object] = field(default_factory=dict)
    #: The numbers of the home screen and the reports.
    metrics: object = None
    #: The stores the rules are read from, and the file store, when there is one.
    policy_store: object = None
    objects: object = None
    #: X's API client, closed with the runtime.
    x_client: object = None
    #: X's parts by name; empty when X is off.
    x: Mapping[str, object] = field(default_factory=dict)
    #: What is not configured, and why.
    off: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    started: bool = False

    @property
    def desks(self) -> dict[str, ApprovalDesk]:
        """The desks built so far, by connection id."""
        return self.directory.desks

    @property
    def desk(self) -> ApprovalDesk | None:
        """The only desk built so far, or None."""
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
        if self.jobs is not None:
            self.jobs.start()
        self.started = True

    async def stop(self) -> None:
        """Stop the worker and wait for its unit. Nothing stays claimed or open.

        The runtime owns only the worker's task. The caller owns the database,
        the HTTP client and the registries it supplied, and closes them.
        """
        if not self.started:
            return
        self.started = False
        if self.jobs is not None:
            await self.jobs.stop()
        await self.worker.stop()
        if self.x_client is not None:
            self.x_client.close()


#: Added to a clearing's time: a cancelled statement may need it to end.
_CANCEL_GRACE_S = 15.0


class _Clearings:
    """Every due clearing of one organisation, each in its own time.

    One that fails or hangs does not stop the others. A job in *self_timed*
    bounds its own parts and is not cut off here.
    """

    def __init__(self, *jobs, self_timed=()) -> None:
        self.jobs = jobs
        self.self_timed = self_timed

    async def __call__(self, ctx) -> None:
        failed = None
        for job in self.jobs:
            try:
                await asyncio.wait_for(
                    job(ctx), None if job in self.self_timed else intake.CLEARING_TIMEOUT_S)
            except Exception as exc:  # a timeout included
                failed = exc
        if failed is not None:
            raise failed


def build_runtime(needs: RuntimeNeeds) -> Runtime:
    """Build the whole runtime from the installed modules and *needs*.

    One call is enough. The returned object exposes each part for a caller
    that must reach one (a proof, a desk for another connection), and
    ``start``/``stop`` run it.
    """
    for address in (needs.network_webhook_url, needs.channel_webhook_url):
        if address is not None:
            check_address_template(address)
    config = {"database": needs.database}
    secrets = needs.secrets
    if secrets is None:
        secrets = BuiltinVault({
            "database": needs.database, "master_key_path": needs.master_key_path,
        })
    http = needs.http if needs.http is not None else PinnedHttpClient()
    store = PostgresConversationStore(config, registries=needs.registries)
    tenant_routes = PostgresTenantRoutes(config)
    off: dict[str, tuple[str, str]] = {}
    x_client = None
    if needs.registry is None and _has_x(needs.modules):
        from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
        from kazsocial.modules.networks.x.adapters.rate_limit import HeaderRateLimiter

        x_client = XdkApiClient({
            **config, "http": http, "secrets": secrets, "rate_limit": HeaderRateLimiter({}),
        })
    x = {}
    factory = needs.xdk_client
    if factory is None and x_client is not None:
        factory = x_client.xdk_client
    if factory is None:
        off["X sign-in"] = ("no X client factory is given", "لم يُعط مصنع عميل X")
    else:
        x = _build_part(off, "X", lambda: _x_parts(
            needs, secrets, store, tenant_routes, factory, x_client)) or {}
    if x_client is not None and x:
        x_client.config["accounts"] = x["records"]
    registry = needs.registry
    if registry is None:
        given = {key: dict(value) for key, value in (needs.module_config or {}).items()}
        if x_client is not None:
            given["x.network"] = {**_x_network(x, x_client, config), **given.get("x.network", {})}
        own = {"module_config": given} if given else {}
        registry = build_registry(needs.modules, needs.registries, {
            "database": needs.database,
            "http": http,
            "secrets": secrets,
            "allow_private": needs.allow_private,
        }, **own)
    elif needs.module_config:
        raise ConfigError(
            "Give module_config or a built registry, not both. "
            "أعط module_config أو سجلا مبنيا، لا الاثنين."
        )
    models = needs.models
    if models is None:
        models = _OrganisationModels(
            PostgresModelStore(config), http, secrets, needs.allow_private,
            needs.model_policy or _model_policy(needs),
        )
    journal = PostgresEffectJournal(config)
    flow_store = PostgresFlowStore(config)
    lent = {"store": store, "journal": journal, "flows": flow_store}
    if needs.objects is not None:
        lent["objects"] = needs.objects
    _lend(registry, needs.registries, lent)
    switches = PostgresKillSwitch(config)
    policies = needs.policies if needs.policies is not None else PostgresPolicyStore(config)
    moderation = (
        needs.moderation if needs.moderation is not None else PostgresModerationStore(config)
    )
    checks = _moderation(moderation, models, needs, http, secrets)
    governor = Governor(
        PostgresCircuitStore(config), PostgresDecisionLog(config), switches,
        policies, None, store, None, moderation, needs.registries,
        needs.database, registry, words=checks["model"], publish=checks["outgoing"],
    )
    effects = EffectService(  # type: ignore[arg-type]
        journal, _SwitchesWhileActive(switches, needs.database), None,
    )
    drafting = _DraftsWhileActive(needs.database, models)
    holder: list = []

    def wake(ctx, account_id=None) -> None:
        if holder:
            holder[0].wake(ctx, account_id)

    directory = DeskDirectory(
        needs.database, store, registry, governor._open_request, governor._mark_executed,
        registries=needs.registries, effects=effects, wake=wake,
    )
    for connection in needs.connections:
        directory.seed(connection)
    drafting._length, drafting._limit = directory._length_of, directory._limit_of
    channel_store = PostgresChannelStore({
        "database": needs.database, "routes": tenant_routes,
        "registries": needs.registries,
    })
    channel_service = ChannelService(
        channel_store, PostgresChannelLinks(config), PostgresChannelOutbox(config),
        _ChannelAdapters(registry), desks=directory, webhook_url=needs.channel_webhook_url,
        secrets=secrets, effects=effects, may=_member_may(needs.database),
        registries=needs.registries,
    )
    notifications = NotificationService(
        PostgresNotificationStore(config), {}, channel_service, effects,
    )
    knowledge = _build_part(off, "knowledge", lambda: _knowledge(needs, models, http))
    if knowledge is not None and "ingest" not in knowledge:
        off["knowledge uploads"] = (
            "they need a file store and a malware scanner",
            "يحتاج إلى مخزن ملفات وماسح للبرمجيات الخبيثة")
    if needs.objects is None:
        off["files"] = _NO_FILES
    behaviour = _build_part(off, "behaviour", lambda: _behaviour(needs, models))
    audit = _build_part(off, "audit", lambda: AuditService(
        PostgresAuditLog({"database": needs.database})))
    # Outside _build_part: a wired eraser left out stops the start.
    privacy = _privacy_parts(needs, store, flow_store)
    if not privacy:
        off["consent and requests"] = ("no master key file is given", "لم يُعط ملف المفتاح الرئيسي")
    approvals = ApprovalService(
        PostgresApprovalStore(config), PostgresRoleStore(config), None, {},
        database=needs.database, drafts=store, revise=directory._revise, limit=directory._limit,
        length=directory._length)
    agent = _build_part(off, "agent", lambda: _agent_runtime(
        needs, models, store, effects, policies, checks["outgoing"], behaviour, knowledge,
        privacy, governor, approvals,
    ))
    if agent is not None:
        drafting.use(agent)
    jobs = _build_part(off, "periodic jobs", lambda: _jobs(needs, {
        "channels": channel_service,
        "notifications": notifications, "audit": audit,
        "privacy_retention": privacy.get("retention"), "memory_forget": privacy.get("forget"),
        "knowledge_lifecycle": None if knowledge is None else knowledge["lifecycle"],
        "knowledge_files": None if knowledge is None or needs.objects is None
        else knowledge["lifecycle"],
        "x_records": x.get("records"), "x_sign_in": x.get("sign_in"),
        "stopped": _stopped(_SwitchesWhileActive(switches, needs.database)),
        "database": needs.database, "alerts": PostgresAlerts(config),
        "model_store": PostgresModelStore(config), "inbox_upkeep": InboxUpkeep(needs.database),
    }, job_lender(registry, needs.registries, http, secrets)))
    flow = FlowService(
        flow_store, store, needs.registries, governor, effects, None, drafting,
        directory, registry, modules=needs.modules, triage=checks["incoming"],
    )
    flow.on_approval_move = notifications.tell_approval
    host = Host(
        registry, store, flow, effects, clock=needs.clock, wake=wake, routes=tenant_routes,
        webhook_url=needs.network_webhook_url,
    )
    if jobs is not None:
        jobs.parts["host"] = host
    if privacy:
        reader = _Privacy(
            needs.database, store, flow, privacy["store"], privacy["consent"], privacy["requests"])
        host.before_agent, drafting.ask = reader.read, reader.ask
    # One send has the same time whether a message or an approval started it.
    flow.item_deadline_s = host.item_deadline_s
    maintenance = PrivateTextService(store)
    housekeeping = _Clearings(
        maintenance.clear_expired_private_text, host.apply_content_limits, host.erase_due,
        PostgresAgentRecords(config).close_cut_off_runs,
        self_timed=(host.apply_content_limits,),
    )
    # The worker's limit on one run leaves every clearing and every network its time.
    limited = getattr(registry, "content_limits", None)
    parts = len(housekeeping.jobs) + (0 if limited is None else len(limited()))
    worker = RuntimeWorker(
        host, flow, clock=needs.clock, lease_s=needs.lease_s,
        tenants=getattr(needs.database, "tenant_ids", None), idle_s=needs.idle_s,
        max_units=_unit_bound(needs), maintenance=housekeeping,
        maintenance_s=needs.maintenance_s, poll_s=needs.poll_s,
        maintenance_timeout_s=parts * (intake.CLEARING_TIMEOUT_S + _CANCEL_GRACE_S),
        poll_deadline_s=needs.poll_deadline_s,
        pool_limit=getattr(needs.database, "pool_limit", None),
        streams=(ChannelStreams(channel_store, directory, registry.streaming_channels),),
    )
    holder.append(worker)
    inbox = {
        "items": InboxService(store, needs.database, flow.reply_now, needs.registries),
        "threads": ThreadService(store, needs.database, needs.registries),
        "drafts": DraftService(store, needs.registries, needs.database, approvals, flows=flow),
        "audience": AudienceService(needs.database),
    }
    metrics = _build_part(off, "numbers", lambda: MetricsService(
        PostgresAnalyticsStore(config), ModelSentiment({"models": models}),
        ModelTopics({"models": models}), None, counts=PostgresCounts(config)))
    rules = _build_part(off, "rules", lambda: _rule_services(
        policies, moderation, store, needs.registries, PostgresApprovalStore(config),
    )) or {}
    _say_off(off)
    made = Runtime(
        inbox=inbox, metrics=metrics,
        database=needs.database, registry=registry, store=store, journal=journal,
        flows=flow_store, governor=governor, effects=effects, drafting=drafting,
        flow=flow, host=host, worker=worker, directory=directory,
        maintenance=maintenance, channels=channel_service, connections=channel_store,
        notifications=notifications, jobs=jobs, models=models, moderation=checks,
        knowledge=knowledge, behaviour=behaviour, audit=audit,
        privacy=privacy, x=x, x_client=x_client, off=off, policy_store=policies,
        objects=needs.objects, rules=rules,
    )
    if "accounts" in made.x:
        made.x["accounts"].connected = on_connect(made)
    return made
