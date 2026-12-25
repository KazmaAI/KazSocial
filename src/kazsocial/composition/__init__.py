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
import functools
import importlib
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from kazsocial.kernel.webhooks import check_address_template
from kazsocial.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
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
from kazsocial.modules.agent.adapters.dialect import ModelDialect
from kazsocial.modules.agent.adapters.prompts import PostgresPromptRegistry
from kazsocial.modules.agent.adapters.records import PostgresAgentRecords
from kazsocial.modules.agent.services.context_window import ContextWindow
from kazsocial.modules.agent.services.grounding import GroundingChecker
from kazsocial.modules.agent.services.injection import InjectionScreen
from kazsocial.modules.agent.services.language import LanguageService
from kazsocial.modules.agent.services.limits import TurnLimiter
from kazsocial.modules.agent.services.prompts import PromptService
from kazsocial.modules.agent.services.review import ReviewerAgent
from kazsocial.modules.agent.services.runtime import AgentRuntime
from kazsocial.modules.agent.services.tools import ToolRegistry
from kazsocial.modules.governor.adapters.tool_policies import PostgresToolPolicyStore
from kazsocial.modules.memory.services.recall import RecallService
from kazsocial.modules.models.adapters.language import ScriptLanguageDetector
from kazsocial.modules.tools.adapters.escalate import EscalateTool
from kazsocial.modules.tools.adapters.knowledge_search import KnowledgeSearchTool
from kazsocial.modules.tools.adapters.memory_recall import MemoryRecallTool
from kazsocial.modules.tools.adapters.shared import ReadConversationTool
from kazsocial.modules.agent.services.drafting import DraftingService
from kazsocial.modules.channels.adapters.store_postgres import (
    PostgresChannelLinks,
    PostgresChannelOutbox,
    PostgresChannelStore,
)
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.channels.notifiers.store_postgres import PostgresNotificationStore
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.channels.services.notifications import NotificationService
from kazsocial.modules.channels.services.service import ChannelService
from kazsocial.modules.conversations.adapters.postgres import PostgresConversationStore
from kazsocial.modules.conversations.ports import DraftVersion, Visibility
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.adapters.postgres import (
    PostgresCircuitStore,
    PostgresDecisionLog,
    PostgresPolicyStore,
)
from kazsocial.modules.governor.services.crisis import CrisisService
from kazsocial.modules.governor.services.decide import Governor
from kazsocial.modules.governor.services.engagement import EngagementService
from kazsocial.modules.governor.services.escalation import EscalationService
from kazsocial.modules.governor.services.policies import ApprovalPolicyService
from kazsocial.modules.governor.services.timing import TimingService
from kazsocial.modules.moderation.adapters.classifiers import ModelClassifier
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.registry import build_registry
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.storage.ports import tenant_active
from kazsocial.modules.knowledge.adapters.postgres import PostgresKnowledgeStore
from kazsocial.modules.knowledge.services.answers import ApprovedAnswerService
from kazsocial.modules.knowledge.services.collections import CollectionService
from kazsocial.modules.knowledge.services.lifecycle import KnowledgeLifecycle
from kazsocial.modules.knowledge.services.search import KnowledgeSearch
from kazsocial.modules.models.adapters.anthropic import AnthropicProvider
from kazsocial.modules.models.adapters.google_gemini import GeminiProvider
from kazsocial.modules.models.adapters.openai_compatible import OpenAICompatibleProvider
from kazsocial.modules.models.adapters.store import PostgresModelStore
from kazsocial.modules.knowledge.adapters.parsers import DocxParser, PdfParser
from kazsocial.modules.knowledge.ports import DocumentFormat
from kazsocial.modules.knowledge.services.ingest import IngestService
from kazsocial.modules.models.ports import ProviderKind
from kazsocial.modules.models.services.model_gateway import ModelGateway, ModelPolicy
from kazsocial.modules.security.adapters.http import PinnedPageReader, open_local_stream
from kazsocial.modules.storage.adapters.objects.scanners import ClamAvScanner
from kazsocial.modules.moderation.adapters.bots import HeuristicBotDetector
from kazsocial.modules.moderation.adapters.injection import HeuristicInjectionDetector
from kazsocial.modules.moderation.adapters.links import BuiltInLinks, GoogleWebRiskLinks
from kazsocial.modules.moderation.adapters.pii import PatternPiiDetector
from kazsocial.modules.moderation.services.blocklists import BlocklistService
from kazsocial.modules.moderation.services.incoming import TriageService
from kazsocial.modules.moderation.services.outgoing import DraftModeration
from kazsocial.modules.moderation.services.policies import ModerationPolicyService
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial.modules.profiles.ports import module_of, operation_open, option_on
from kazsocial.modules.runtime.services.jobs import JobRunner, JobSchedule, discover
from kazsocial.kernel.options import Status
from kazsocial.modules.audit.adapters.audit import PostgresAuditLog
from kazsocial.modules.channels.adapters.subjects import ChannelSubjects
from kazsocial.modules.conversations.adapters.subjects import ConversationSubjects
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresApprovalStore
from kazsocial.modules.governor.adapters.subjects import GovernorSubjects
from kazsocial.modules.memory.adapters.postgres import PostgresMemoryStore
from kazsocial.modules.memory.services.forget import ForgetService
from kazsocial.modules.moderation.adapters.subjects import ModerationSubjects
from kazsocial.modules.privacy.adapters.privacy import PostgresPrivacyStore
from kazsocial.modules.privacy.ports import DataSubject, ErasurePort, SubjectKind
from kazsocial.modules.privacy.services.consent import ConsentService
from kazsocial.modules.privacy.services.retention import RetentionService
from kazsocial.modules.privacy.services.subjects import DataSubjectService
from kazsocial.modules.privacy.words import question, read_answer, read_request
from kazsocial.modules.security.adapters.cipher import AesGcmEnvelopeCipher
from kazsocial.modules.audit.services.service import AuditService
from kazsocial.modules.behaviour.adapters.behaviour_store import PostgresBehaviourStore
from kazsocial.modules.behaviour.adapters.occasions import IslamicOccasions
from kazsocial.modules.behaviour.services.occasions import OccasionService
from kazsocial.modules.behaviour.services.profile import BehaviourService
from kazsocial.modules.behaviour.services.stances import StanceService
from kazsocial.modules.behaviour.services.style import StyleService
from kazsocial.modules.security.adapters.vault import BuiltinVault


logger = logging.getLogger(__name__)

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


class _Suspended:
    """What the send path is told while the organisation is suspended."""

    scope = "suspended"


class _SwitchesWhileActive:
    """The stop switch, with the organisation's status asked first.

    The effect service and the approval cards ask it before anything leaves, so
    a suspension during a run stops the send. A failed read raises, which they
    take as "could not tell". The governor keeps the plain switch: a suspension
    keeps work waiting and refuses nothing for good.
    """

    def __init__(self, switches, database) -> None:
        self._switches = switches
        self._database = database

    async def engaged_for(self, ctx, **asked):
        if not await tenant_active(self._database, ctx):
            return _Suspended()
        return await self._switches.engaged_for(ctx, **asked)


class _DraftsWhileActive(DraftingService):
    """No draft is generated for a suspended organisation.

    The first reply to a person in private carries the consent question, so it
    goes the one send path, approval included. ``ask`` is set when privacy is on.
    """

    def __init__(self, database, models) -> None:
        super().__init__(None, models)  # type: ignore[arg-type]
        self._database = database
        self.ask = None

    def use(self, runtime) -> None:
        """Draft through the checked agent run. Without one the plain path asks a person."""
        self._runtime = runtime

    async def draft_reply(self, ctx, request):
        if not await tenant_active(self._database, ctx):
            raise KillSwitchEngaged("suspended")
        output = await super().draft_reply(ctx, request)
        return output if self.ask is None else await self.ask(ctx, request, output)


class _MemoryConsent:
    """What the agent asks before it reads what is remembered about a person."""

    def __init__(self, conversations, consent) -> None:
        self._conversations = conversations
        self._consent = consent

    async def granted(self, ctx, person_id) -> bool:
        person = await self._conversations.get_person(ctx, person_id)
        return await self._consent.has_consent(ctx, DataSubject(
            SubjectKind.AUDIENCE_PERSON, f"{person.network}:{person.external_user_id}",
        ), "audience_memory")


def _agent_runtime(
    needs, models, store, effects, subjects, moderation, behaviour, knowledge, privacy,
    governor, approvals,
) -> AgentRuntime:
    """The checked turn over the composed parts. A part not given makes a draft need a person.

    Reply language of a message that names none needs a wired language detector.
    """
    config = {"database": needs.database}
    records = PostgresAgentRecords(config)
    search = None if knowledge is None else knowledge["search"]
    memory = consent = None
    if privacy:
        kept = privacy["memory"]
        memory = RecallService(kept, kept, kept, models, models)
        consent = _MemoryConsent(store, privacy["consent"])
    tools = {
        "search_knowledge": KnowledgeSearchTool({"search": search}),
        "recall_person": MemoryRecallTool({"recall": memory, "consent": consent}),
        "read_conversation": ReadConversationTool({"store": store}),
        "hand_to_person": EscalateTool({}),
    }
    registry = ToolRegistry(
        PostgresToolPolicyStore(config), records, tools, None, effects=effects,
        governor=governor, approvals=approvals,
    )
    return AgentRuntime(
        records, models, registry,
        PromptService(PostgresPromptRegistry(config), records),
        ContextWindow(models), TurnLimiter(),
        screen=InjectionScreen((HeuristicInjectionDetector({}),)),
        language=LanguageService(
            ScriptLanguageDetector({}), ModelDialect({"models": models}), None),
        grounding=None if search is None else GroundingChecker(models, search),
        reviewer=ReviewerAgent(models), moderation=moderation,
        behaviour=None if behaviour is None else behaviour["profile"],
        subjects=subjects, memory=memory, knowledge=search, consent=consent,
    )


#: The wired erasers a request about a person reaches, by option id.
_ERASER_MODULES = (
    "channels", "conversations", "flows", "governor", "knowledge", "memory", "moderation",
)
#: With the question, a reply stays within the shortest limit of a private message.
_REPLY_ROOM = 1000
#: How far back the message that carried the question is looked for.


def _check_erasers(modules, erasers) -> None:
    """Refuse to start when a wired eraser is left out: a request would miss its data."""
    given = {eraser.option_id for eraser in erasers}
    left = []
    for module in modules:
        try:
            options = importlib.import_module(f"{module.package}.options").OPTIONS
        except ModuleNotFoundError:
            continue
        for option in options:
            path, _, name = option.anchor.removeprefix("py:").partition(":")
            if option.status is not Status.WIRED or ".adapters" not in path or "." in name:
                continue
            found = getattr(importlib.import_module(path), name)
            if issubclass(found, ErasurePort) and option.id not in given:
                left.append(option.id)
    if left:
        names = ", ".join(sorted(left))
        raise ConfigError(
            f"These erasers are not composed: {names}. أدوات المحو هذه غير مركبة: {names}.")


class _Privacy:
    """What is done about a person's consent and requests, message by message."""

    def __init__(self, database, conversations, flows, store, consent, requests) -> None:
        self._database = database
        self._conversations = conversations
        self._flows = flows
        self._store = store
        self._consent = consent
        self._requests = requests

    async def _subject(self, ctx, item) -> DataSubject:
        person = await self._conversations.get_person(ctx, item.person_id)
        return DataSubject(
            SubjectKind.AUDIENCE_PERSON, f"{item.network}:{person.external_user_id}")

    async def _asked_in(self, ctx, item):
        """The draft that carried the question to this person and was sent, or None.

        A sent reply's words may be erased by now: then the note is what is known.
        """
        found = await self._conversations.consent_question_sent(ctx, item.person_id)
        if found is None:
            return None
        draft, words = found
        if words and question().en not in words and question().ar not in words:
            return None  # a person took the question out before it was sent
        return draft

    async def read(self, ctx, item) -> None:
        """Before the agent sees a private message. The words are never logged."""
        if item.visibility is not Visibility.PRIVATE or item.person_id is None or not item.text:
            return
        subject = await self._subject(ctx, item)
        asked = None
        if read_answer(item.text) is not None:
            asked = await self._asked_in(ctx, item)
        await self._consent.answer(
            ctx, subject, item.text, private=True,
            question_ref="" if asked is None else str(asked), answer_ref=str(item.id))
        wanted = read_request(item.text)
        if wanted is not None:
            await self._requests.receive(
                ctx, wanted, subject, channel="private_message", source_ref=item.id)

    async def ask(self, ctx, request, output):
        """Add the question to the reply of a person's first private message, once.

        Only where the organisation turned memory on and nothing about consent
        is recorded for the person.
        """
        if request.account_id is None or not request.outside:
            return output
        item = await self._conversations.interaction_by_external_id(
            ctx, request.account_id, request.outside[0].origin)
        if item is None or item.visibility is not Visibility.PRIVATE or item.person_id is None:
            return output
        if not await operation_open(self._database, ctx, "memory", "memory.store.postgres"):
            return output
        if await self._conversations.person_interactions(
                ctx, item.person_id, frozenset({item.kind})) != 1:
            return output
        if await self._store.consents(ctx, await self._subject(ctx, item)):
            return output
        words = question()
        asked = words.ar if str(output.language or "").startswith("ar") else words.en
        text = f"{output.text}\n\n{asked}"
        if len(text) > _REPLY_ROOM:
            return output
        await self._conversations.mark_consent_asked(ctx, item.id)
        return replace(output, text=text)


def _privacy_parts(
    needs: RuntimeNeeds, conversations, flow_store,
) -> dict[str, object]:
    """Consent, requests, retention and forgetting over one set of erasers."""
    base = {"database": needs.database}
    cipher = None
    if needs.master_key_file:
        cipher = AesGcmEnvelopeCipher({**base, "master_key_path": needs.master_key_file})
    subjects = ConversationSubjects({**base, "cipher": cipher})
    memory = PostgresMemoryStore({**base, "cipher": cipher, "people": conversations})
    store = PostgresPrivacyStore({
        **base, "digest": subjects.digest, "audit": PostgresAuditLog(base)})
    erasers = (
        subjects, flow_store, GovernorSubjects(base), ModerationSubjects(base),
        ChannelSubjects(base), memory, PostgresKnowledgeStore(base),
    )
    _check_erasers(
        [module for module in needs.modules if module.id in _ERASER_MODULES], erasers)
    if cipher is None:
        return {}
    return {
        "store": store,
        "consent": ConsentService(store),
        "memory": memory,
        "requests": DataSubjectService(store, erasers),
        "retention": RetentionService(store, erasers),
        "forget": ForgetService(memory, memory, memory, store, cipher=cipher),
    }


class _WakingApprovals:
    """The web's approvals: after a decision or an edit the worker is woken, as after a chat."""

    def __init__(self, approvals, wake) -> None:
        self._approvals = approvals
        self._wake = wake

    def __getattr__(self, name: str):
        return getattr(self._approvals, name)

    async def decide(self, ctx, *args, **kwargs):
        found = await self._approvals.decide(ctx, *args, **kwargs)
        self._wake(ctx)
        return found

    async def revise(self, ctx, *args, **kwargs):
        version = await self._approvals.revise(ctx, *args, **kwargs)
        self._wake(ctx)
        return version


_ROLE_NAME = re.compile(r"(?!pg_)[a-z_][a-z0-9_]{0,62}")

#: Tables that belong to no organisation and hold what only the owner reads:
#: people's addresses, how they sign in and their sessions.
_OWNER_ONLY = "users, user_identities, user_credentials, user_sessions"


def _no_shared_writes(name: str) -> str:
    """Take every write from each table with no ``tenant_id``.

    Such a table is shared by every organisation: the catalogue of rules and
    floors, the private kinds, the applied migrations. Only the owner writes
    one, and a table added later is covered without being named here.
    """
    return (
        "do $$ declare shared regclass; begin for shared in "
        "select c.oid from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relkind in ('r', 'p') and not exists ("
        "select 1 from pg_attribute a where a.attrelid = c.oid "
        "and a.attname = 'tenant_id' and not a.attisdropped) loop "
        f"execute format('revoke insert, update, delete on %s from {name}', shared); "
        "end loop; end $$"
    )


def _still_narrow(name: str) -> str:
    """Fail when the role would still reach what it must not.

    A revoke takes back only what was granted to the role itself. PostgreSQL
    gives a role more than that: through another role it inherits from or may
    ``set role`` to, to everyone, on single columns, by owning an object, and by
    default privileges on tables made later. So every role this one is a member
    of, itself included, is asked in turn. A view or a foreign table reads with
    rights of its own, so any reach to one is too much.
    """
    owner_only = ", ".join(f"'{table.strip()}'" for table in _OWNER_ONLY.split(","))
    member = f"pg_has_role('{name}', r.oid, 'member')"
    shared = (
        "not exists (select 1 from pg_attribute a where a.attrelid = c.oid "
        "and a.attname = 'tenant_id' and not a.attisdropped)"
    )
    own_schema = (
        "n.nspname not in ('pg_catalog', 'information_schema') "
        "and not starts_with(n.nspname, 'pg_toast') and not starts_with(n.nspname, 'pg_temp')"
    )
    reaches = (
        # An attribute or a predefined role that no grant on a table shows.
        f"select 1 from pg_roles r where {member} and (r.rolsuper or r.rolbypassrls "
        "or r.rolcreaterole or r.rolreplication or starts_with(r.rolname, 'pg_'))",
        # Ownership of anything: an owner grants to itself and lifts row security.
        f"select 1 from pg_roles r join pg_shdepend d on d.refobjid = r.oid where {member} "
        "and d.refclassid = 'pg_authid'::regclass and d.deptype = 'o' and d.dbid in "
        "(0, (select oid from pg_database where datname = current_database()))",
        # A table or a schema made later would be granted before the next call here.
        "select 1 from pg_default_acl d cross join lateral aclexplode(d.defaclacl) x "
        "where d.defaclobjtype in ('r', 'n') and case when x.grantee = 0 then true "
        f"else pg_has_role('{name}', x.grantee, 'member') end",
        f"select 1 from pg_roles r where {member} "
        "and has_database_privilege(r.oid, current_database(), 'create')",
        f"select 1 from pg_roles r cross join pg_namespace n where {member} "
        f"and {own_schema} and has_schema_privilege(r.oid, n.oid, 'create')",
        "select 1 from pg_roles r cross join pg_class c "
        f"join pg_namespace n on n.oid = c.relnamespace where {member} and ("
        "n.nspname = 'public' and c.relkind in ('r', 'p') and ("
        "has_table_privilege(r.oid, c.oid, 'truncate, trigger') "
        f"or (c.relname in ({owner_only}) and ("
        "has_table_privilege(r.oid, c.oid, 'select, insert, update, delete, references') "
        "or has_any_column_privilege(r.oid, c.oid, 'select, insert, update, references'))) "
        f"or ({shared} and ("
        "has_table_privilege(r.oid, c.oid, 'insert, update, delete') "
        "or has_any_column_privilege(r.oid, c.oid, 'insert, update')))) "
        f"or {own_schema} and c.relkind in ('v', 'm', 'f') "
        "and not exists (select 1 from pg_depend e where e.classid = 'pg_class'::regclass "
        "and e.objid = c.oid and e.deptype = 'e') "
        "and not coalesce((select o.option_value::boolean from pg_options_to_table("
        "c.reloptions) o where o.option_name = 'security_invoker'), false) "
        "and (has_table_privilege(r.oid, c.oid, 'select, insert, update, delete') "
        "or has_any_column_privilege(r.oid, c.oid, 'select, insert, update')))",
    )
    found = " or ".join(f"exists ({query})" for query in reaches)
    return (
        f"do $$ begin if {found} "
        "then raise exception 'the runtime role reaches too much'; end if; end $$"
    )


async def prepare_runtime_role(migrations: object, name: str, password: str) -> None:
    """Create, or update, the database role the runtime connects as.

    *migrations* is the migrator connected as the database's owner. The role can
    log in, is no superuser and does not bypass row security. It may read and
    write the tables and call the functions that exist now, so call this again
    after an upgrade. A table that belongs to no organisation it may only read,
    and it has no right at all on users, their identities, credentials and
    sessions: identity reaches them through narrow functions. The owner and a
    superuser are never turned into it. The whole change is one transaction, and
    a role that would still reach those tables through another role is refused.

    Refusals carry no statement: a statement here holds the password.
    """
    if _ROLE_NAME.fullmatch(name) is None:
        raise ConfigError(
            "A role name is a-z, 0-9 and _, and does not start with pg_. "
            "اسم الدور من a-z و0-9 و_ ولا يبدأ بـ pg_."
        )
    if not password or "\\" in password or "\0" in password:
        raise ConfigError(
            "The password is empty or holds a backslash. كلمة المرور فارغة أو فيها شرطة مائلة."
        )
    quoted = "'" + password.replace("'", "''") + "'"
    state = await migrations.fetch_text(
        "select case when r.rolsuper or r.rolname = current_user or pg_has_role("
        "r.oid, (select relowner from pg_class where oid = 'tenants'::regclass), 'member') "
        "then 'owner' when r.rolbypassrls then 'bypass' else 'role' end "
        f"from pg_roles r where r.rolname = '{name}'"
    )
    if state == "owner":
        raise ConfigError(
            "That role owns the database. The runtime needs its own. "
            "هذا الدور يملك قاعدة البيانات، ووقت التشغيل يحتاج دوره الخاص."
        )
    change = "alter" if state in ("role", "bypass") else "create"
    # Only a superuser may name these attributes on a role that exists, so an
    # owner who is none names them when there is something to take away, and is
    # refused if it may not.
    superuser = await migrations.fetch_text(
        "select rolsuper from pg_roles where rolname = current_user")
    attributes = (
        "" if state == "role" and superuser != "t" else " nosuperuser nobypassrls"
    )
    # One transaction: the grant on every table is never seen without what takes
    # the shared and the owner's tables back, and a change that stops in the
    # middle leaves the role as it was.
    statements = (
        "begin",
        f"{change} role {name} login password {quoted}{attributes}",
        f"grant usage on schema public to {name}",
        f"grant select, insert, update, delete on all tables in schema public to {name}",
        f"grant execute on all functions in schema public to {name}",
        # Only a migration calls it: it changes what a table does.
        f"revoke all on function kazsocial_keep_copy(regclass, text[]) from {name}",
        _no_shared_writes(name),
        f"revoke all on {_OWNER_ONLY} from {name}",
        _still_narrow(name),
        "commit",
    )
    try:
        await migrations.execute(";\n".join(statements))
    except Exception:
        raise ConfigError(
            "The runtime's role could not be prepared, and nothing was changed. "
            "تعذر إعداد دور وقت التشغيل، ولم يتغير شيء."
        ) from None


@dataclass(frozen=True, slots=True)
class RuntimeNeeds:
    """The documented dependencies of :func:`build_runtime`."""

    database: object
    registries: object
    modules: Sequence[object]
    #: The models. None: the gateway over the organisation's own provider rows.
    models: object | None = None
    #: ``(host, port)`` of clamd. Without it no file is uploaded.
    scanner: tuple[str, int] | None = None
    #: The master key's file. Without it nobody can be identified, so no consent
    #: is asked and no request is recorded.
    master_key_file: str | None = None
    #: ``(ctx) -> ModelPolicy``: where an organisation lets its text go. Without
    #: one the built gateway asks local models only.
    model_policy: Callable | None = None
    #: X's client factory (docs/progress-x-signin.md). Without one X sign-in,
    #: app access and token refresh are off.
    xdk_client: Callable | None = None
    #: The secret store. The built-in vault over ``database`` and
    #: ``master_key_path`` is built when it is omitted.
    secrets: object | None = None
    #: The declared local master key file (``settings.secrets.master_key_path``):
    #: only the built vault is given it.
    master_key_path: str | None = None
    policies: object | None = None
    moderation: object | None = None
    http: object | None = None
    registry: object | None = None
    connections: tuple[ChannelConnection, ...] = ()
    clock: Callable[[], datetime] | None = None
    #: The object store a channel sends files from. Without one it refuses files.
    objects: object | None = None
    allow_private: bool = False
    lease_s: float = 60.0
    #: The worker's bounded idle check (``runtime.worker.idle_s``).
    idle_s: float | None = None
    #: How often each organisation's housekeeping runs
    #: (``runtime.worker.maintenance_s``).
    maintenance_s: float | None = None
    #: Seconds between polls of one account (``runtime.poll.interval_s``).
    poll_s: float | None = None
    #: The longest one poll may take.
    poll_deadline_s: float | None = None
    #: How many organisations' units run together (``runtime.worker.units``),
    #: lowered to the database pool's limit.
    max_units: int | None = None
    #: Each module's or adapter's own configuration, by module id or by
    #: network or channel id (``base_url``, ``endpoint``, ``secret``, ``now``,
    #: ``http``). The adapter id wins. No adapter sees another's entry.
    module_config: Mapping[str, Mapping[str, object]] | None = None
    #: The public https addresses of the two webhook routes, each with ``{key}``
    #: once in its path, as registered with the platform. Needed only by a
    #: platform whose signature covers the address.
    network_webhook_url: str | None = None
    channel_webhook_url: str | None = None


class DeskDirectory:
    """The runtime's desks, one per stored chat connection, found by organisation.

    A request belongs to the organisation, not to one desk: it is opened once,
    and its cards go to every eligible reviewer through the connection where
    that reviewer is linked, across every active connection. A desk is chosen
    by the account's workspace only when a request is opened. The connections
    are read from storage on every call, so one added or disabled while
    running takes effect without a restart. No active connection is a readable
    refusal, never silence.
    """

    def __init__(
        self, database, conversations, adapters, opener, executed, *,
        registries=None, effects=None, wake=None,
    ) -> None:
        self._database = database
        self._conversations = conversations
        self._adapters = adapters
        self._opener = opener
        self._executed = executed
        self._registries = registries
        self._effects = effects
        self._wake = wake
        self._cards_changed = None
        self._desks: dict[str, ApprovalDesk] = {}
        self._owners: dict[str, str] = {}

    @property
    def desks(self) -> dict[str, ApprovalDesk]:
        """The desks built so far, by connection id."""
        return self._desks

    def seed(self, connection: ChannelConnection) -> ApprovalDesk:
        """A connection the caller supplied, before storage has it."""
        return self._bind(connection, owner=None)

    async def for_connection(self, ctx, connection: ChannelConnection) -> ApprovalDesk:
        """The desk of one routed connection (its store already read it for this organisation)."""
        return self._bind(connection, owner=str(ctx.tenant_id))

    def set_cards_changed(self, callback) -> None:
        """Every desk, now and later, tells the flow loop that reviewers changed."""
        self._cards_changed = callback
        for desk in self._desks.values():
            desk._cards_changed = callback

    async def _limit(self, ctx, draft_id) -> int | None:
        """The longest text the draft's network says it takes."""
        draft = await self._conversations.get_draft(ctx, draft_id)
        account = await self._conversations.get_account(ctx, draft.account_id)
        network = self._adapters.network(str(account.network))
        return (await network.capabilities(ctx, account.id)).max_text_length

    async def _revise(self, ctx, draft_id, expected: int, text: str, member_id) -> int | None:
        """A member's words as the draft's next version; None when it has moved on.

        ``(draft_id, number)`` is unique, so of two edits of one version only one is stored.
        """
        draft = await self._conversations.get_draft(ctx, draft_id)
        if draft.current_version != expected:
            return None
        old = next(
            item for item in await self._conversations.versions(ctx, draft_id)
            if item.number == expected
        )
        await self._conversations.add_version(ctx, DraftVersion(
            id=new_id(), draft_id=draft_id, number=expected + 1, text=text,
            language=old.language, written_at=datetime.now(timezone.utc),
            written_by=member_id, by_agent=False, extras=old.extras,
        ))
        return expected + 1

    def _bind(self, connection: ChannelConnection, owner: str | None) -> ApprovalDesk:
        key = str(connection.id)
        desk = self._desks.get(key)
        if desk is None:
            # The desk asks the adapters when it needs one, so a connection whose
            # adapter is missing fails alone, not every desk with it.
            desk = ApprovalDesk(
                self._database, None,
                self._opener, self._executed,
                adapters=self._adapters, registries=self._registries,
                effects=self._effects, wake=self._wake, revise=self._revise,
                limit=self._limit,
            )
            desk._cards_changed = self._cards_changed
            self._desks[key] = desk
        desk.connection = connection
        if owner is not None:
            self._owners[key] = owner
        return desk

    async def _stored(self, ctx) -> tuple[ApprovalDesk, ...]:
        """This organisation's active connections, read now."""
        from kazsocial.modules.channels.adapters.store_postgres import (
            CONNECTION_COLUMNS,
            connection_from_row,
        )

        transaction = getattr(self._database, "transaction", None)
        if transaction is None:
            return tuple(self._desks.values())

        async def work(session):
            return await session.fetch_all(
                f"select {CONNECTION_COLUMNS} from channel_connections "
                "where tenant_id = %s and status = 'active' order by created_at, id",
                (ctx.tenant_id,),
            )

        rows = await transaction(ctx, work)
        owner = str(ctx.tenant_id)
        found = []
        seen = set()
        for row in rows:
            connection = connection_from_row(row)
            found.append(self._bind(connection, owner))
            seen.add(str(row["id"]))
        for key, held in list(self._owners.items()):
            if held == owner and key not in seen:
                self._owners.pop(key)
                self._desks.pop(key, None)
        return tuple(found)

    async def desk_for(self, ctx, *, account_id=None) -> ApprovalDesk:
        """The one desk that serves this organisation and account, or a refusal.

        Used to open a request. Sending its cards uses every desk
        (:meth:`send_card`): the request names no single connection. A desk
        that is switched off is passed over for the next one that may serve
        the account. When none is on, the first is returned and refuses as
        closed. A desk that cannot be read raises: it is not one that is off.
        """
        desks = {str(desk.connection.id): desk for desk in await self._stored(ctx)}
        workspace = None
        if account_id is not None and self._conversations is not None:
            account = await self._conversations.get_account(ctx, account_id)
            workspace = account.workspace_id
        # The connection whose workspace is the request's own, then one that
        # names no workspace and so serves every one of its organisation. The
        # first stored is the same answer every time.
        exact = [
            desk for desk in desks.values()
            if workspace is not None and desk.connection.workspace_id == workspace
        ]
        general = [desk for desk in desks.values() if desk.connection.workspace_id is None]
        matching = exact + general
        if not matching and workspace is None:
            matching = list(desks.values())
        # With one there is nothing to choose: it refuses for itself.
        if len(matching) > 1:
            for desk in matching:
                if await desk._open(ctx):
                    return desk
        if matching:
            return matching[0]
        raise PolicyRefused(
            "No approval desk serves this request. لا مكتب اعتماد يخدم هذا الطلب.",
            policy_id="approval.desk",
        )

    async def open_request(
        self, ctx, interaction, draft, version, proposed=None, policy_id=None,
    ):
        """Open (or reuse) the request of this proposal once.

        The request is the organisation's. The desk only reaches the governor
        that stores it, so a request names no single connection.
        """
        desk = await self.desk_for(ctx, account_id=interaction.account_id)
        return await desk.open_request(
            ctx, interaction, draft, version, proposed, policy_id,
        )

    async def send_card(self, ctx, interaction, request_id, draft, version):
        """Send each eligible reviewer's card through their own connection.

        Every active connection of the organisation is asked, in stored
        order. A reviewer linked on a connection receives the card there;
        the request-and-link journal key means a second call sends nothing
        twice. A connection that is switched off is passed over, and logged.
        One that is stopped, cannot be read or cannot send does not keep the
        others waiting: they are all asked first, then its fault is raised, so
        the call is made again. A stop of the organisation or of the account
        stops every one. A call that passed one over and reached nobody
        refuses: no reviewer is skipped in silence.
        """
        desks = await self._stored(ctx)
        if not desks:
            raise PolicyRefused(
                "No approval desk serves this request. لا مكتب اعتماد يخدم هذا الطلب.",
                policy_id="approval.desk",
            )
        delivered = []
        failed = []
        off = 0
        for desk in desks:
            try:
                if len(desks) > 1 and not await desk._open(ctx):
                    off += 1
                    logger.warning(
                        "Chat connection %s is switched off and passed over for a card.",
                        desk.connection.id,
                    )
                    continue
                delivered.extend(
                    await desk.send_card(ctx, interaction, request_id, draft, version)
                )
            except Exception as exc:
                logger.warning(
                    "Chat connection %s did not send all its cards: %s.",
                    desk.connection.id, type(exc).__name__,
                )
                failed.append(exc)
        if failed:
            raise failed[0]
        if off and not delivered:
            raise PolicyRefused(
                "The channel is switched off. القناة متوقفة.", policy_id="channels.desk",
            )
        return tuple(delivered)

    async def clear_cards(self, ctx) -> int:
        """Each connection replaces its own cards whose words are gone."""
        cleared = 0
        for desk in await self._stored(ctx):
            cleared += await desk.clear_cards(ctx)
        return cleared

    async def next_card_cleanup_at(self, ctx):
        """When a clean-up is next due on any active connection, or None."""
        moments = [await desk.next_card_cleanup_at(ctx) for desk in await self._stored(ctx)]
        return min((moment for moment in moments if moment is not None), default=None)

    async def mark_sent(self, ctx, request_id) -> None:
        """The decision is executed; no chat connection is needed for it."""
        await self._executed(ctx, request_id)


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
    registry = needs.registry
    x_client = None
    if registry is None:
        given = {key: dict(value) for key, value in (needs.module_config or {}).items()}
        if _has_x(needs.modules):
            from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
            from kazsocial.modules.networks.x.adapters.quota_ledger import PostgresXQuotaLedger

            x_client = XdkApiClient({**config, "http": http, "secrets": secrets})
            given["x.network"] = {
                "api": x_client, "quota": PostgresXQuotaLedger(config),
                **given.get("x.network", {}),
            }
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
    off: dict[str, tuple[str, str]] = {}
    models = needs.models
    if models is None:
        models = _OrganisationModels(
            PostgresModelStore(config), http, secrets, needs.allow_private,
            needs.model_policy or _model_policy(needs),
        )
    store = PostgresConversationStore(config, registries=needs.registries)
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
    tenant_routes = PostgresTenantRoutes(config)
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
    x = {}
    factory = needs.xdk_client
    if factory is None and x_client is not None:
        factory = x_client.xdk_client
    if factory is None:
        off["X sign-in"] = ("no X client factory is given", "لم يُعط مصنع عميل X")
    else:
        x = _build_part(
            off, "X", lambda: _x_parts(needs, secrets, store, tenant_routes, factory),
        ) or {}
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
        database=needs.database, drafts=store, revise=directory._revise, limit=directory._limit)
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
    }))
    flow = FlowService(
        flow_store, store, needs.registries, governor, effects, None, drafting,
        directory, registry, modules=needs.modules, triage=checks["incoming"],
    )
    host = Host(
        registry, store, flow, effects, clock=needs.clock, wake=wake, routes=tenant_routes,
        webhook_url=needs.network_webhook_url,
    )
    if privacy:
        reader = _Privacy(
            needs.database, store, flow, privacy["store"], privacy["consent"], privacy["requests"])
        host.before_agent, drafting.ask = reader.read, reader.ask
    # One send has the same time whether a message or an approval started it.
    flow.item_deadline_s = host.item_deadline_s
    maintenance = PrivateTextService(store)
    housekeeping = _Clearings(
        maintenance.clear_expired_private_text, host.apply_content_limits, host.erase_due,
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
    )
    holder.append(worker)
    inbox = {
        "items": InboxService(store, needs.database, flow.reply_now, needs.registries),
        "threads": ThreadService(store, needs.database, needs.registries),
        "drafts": DraftService(store, needs.registries, needs.database, approvals),
    }
    metrics = _build_part(off, "numbers", lambda: MetricsService(
        PostgresAnalyticsStore(config), ModelSentiment({"models": models}),
        ModelTopics({"models": models}), None, counts=PostgresCounts(config)))
    rules = _build_part(off, "rules", lambda: _rule_services(
        policies, moderation, store, needs.registries, PostgresApprovalStore(config),
    )) or {}
    _say_off(off)
    return Runtime(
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


def _behaviour(needs: RuntimeNeeds, models) -> dict[str, object]:
    store = PostgresBehaviourStore({"database": needs.database})
    occasions = OccasionService((IslamicOccasions(),), store)
    return {
        "profile": BehaviourService(store, occasions),
        "occasions": occasions,
        "stances": StanceService(store),
        "styles": StyleService(store, models),
    }


def _rule_services(policies, moderation, people, registries, approvals=None) -> dict[str, object]:
    """What an organisation's rules for sending and for trouble are written through."""
    return {
        "approvals": ApprovalPolicyService(approvals, registries),
        "timing": TimingService(policies, people, registries),
        "engagement": EngagementService(policies, HeuristicBotDetector({}), moderation, people),
        "escalation": EscalationService(policies),
        "crisis": CrisisService(policies),
    }


_NO_FILES = ("no object store is configured", "لم يُضبط مخزن ملفات")
_PART_NAMES = {
    "knowledge": "المعرفة", "knowledge uploads": "رفع ملفات المعرفة", "X": "منصة X",
    "X sign-in": "تسجيل الدخول إلى X", "files": "الملفات", "behaviour": "صوت الجهة",
    "audit": "سجل التدقيق", "consent and requests": "الموافقات والطلبات", "agent": "الوكيل",
    "periodic jobs": "المهام الدورية", "rules": "القواعد", "numbers": "الأرقام",
}


def _say_off(off: Mapping[str, tuple[str, str]]) -> None:
    """Each part that does not run, and why, in both languages."""
    for name, (en, ar) in off.items():
        logger.warning("Off: %s. %s. متوقف: %s. %s.", name, en, _PART_NAMES.get(name, name), ar)


def _build_part(off: dict, name: str, build):
    """A part, or None with its line: one that cannot be built never stops the rest."""
    try:
        return build()
    except Exception as exc:
        kind = type(exc).__name__
        off[name] = (f"it could not be built ({kind})", f"تعذر بناؤه ({kind})")
        return None


class _OrganisationModels:
    """The model gateway over one organisation's provider rows, read for each call."""

    def __init__(self, store, http, secrets, allow_private: bool, policy) -> None:
        self._store = store
        self._http = http
        self._secrets = secrets
        self._allow_private = allow_private
        self._policy = policy

    async def _gateway(self, ctx) -> ModelGateway:
        kinds = {
            kind.option_id: kind
            for kind in (OpenAICompatibleProvider, AnthropicProvider, GeminiProvider)
        }
        providers = {
            row.id: kinds[row.option_id]({
                "http": self._http, "secrets": self._secrets, "secret_ref": row.secret_ref,
                "base_url": row.base_url, "allow_private": self._allow_private,
                # One that is not hosted is held to private addresses.
                "local_only": row.kind is not ProviderKind.HOSTED,
            })
            for row in await self._store.providers(ctx)
            if row.enabled and row.option_id in kinds
        }
        return ModelGateway(self._store, providers, policy=self._policy)

    async def gateway(self, ctx) -> ModelGateway:
        """The organisation's gateway, for a test of one of its providers."""
        return await self._gateway(ctx)

    async def complete(self, ctx, request):
        return await (await self._gateway(ctx)).complete(ctx, request)

    async def call_with_fallbacks(self, ctx, route, request):
        return await (await self._gateway(ctx)).call_with_fallbacks(ctx, route, request)

    async def usage_report(self, ctx, start, end, group_by):
        return await (await self._gateway(ctx)).usage_report(ctx, start, end, group_by)

    async def embed(self, ctx, request):
        return await (await self._gateway(ctx)).embed(ctx, request)

    async def rerank(self, ctx, *args, **kwargs):
        return await (await self._gateway(ctx)).rerank(ctx, *args, **kwargs)


def _moderation(store, models, needs, http, secrets) -> dict[str, object]:
    """The content checks over one store."""
    settings = OrganisationSettings(
        {"database": needs.database, "modules": needs.modules, "module_id": "moderation"},
        registries=needs.registries,
    )
    links = BuiltInLinks({
        "store": store, "documents": PostgresKnowledgeStore({"database": needs.database}),
        "outside": GoogleWebRiskLinks({"http": http, "secrets": secrets, "settings": settings}),
    })
    model = ModelClassifier({"models": models})
    rules = ModerationPolicyService(store)
    return {
        "model": model,
        "policies": rules,
        "outgoing": DraftModeration((model,), PatternPiiDetector({}), links, store, rules),
        "incoming": TriageService(
            (model,), (HeuristicInjectionDetector({}),), HeuristicBotDetector({}), store, rules,
        ),
        "blocklists": BlocklistService(store),
    }


def policy_from(
    *, applied: bool, local_only: bool, redact: bool, enforce: bool, region: str | None,
) -> ModelPolicy:
    """Where an organisation's text may go, from what its settings say.

    With no profile applied, and with residency enforced and no region named,
    nothing leaves the machine.
    """
    regions = frozenset({region}) if enforce and region else frozenset()
    return ModelPolicy(
        local_only=not applied or local_only or (enforce and not regions),
        regions=regions, redact_pii=redact,
    )


def _model_policy(needs: RuntimeNeeds):
    """The policy reader over the profile's options and settings, read for every call.

    A floor of the profile is on whatever the organisation chose. A read that
    fails raises, and then no model is asked.
    """
    async def policy(ctx) -> ModelPolicy:
        database = needs.database
        if not await operation_open(database, ctx, "models"):
            return ModelPolicy(local_only=True)
        enforce = await option_on(database, ctx, "privacy.residency.enforce") or await option_on(
            database, ctx, "model.policy.residency")
        region = None
        if enforce:
            settings = OrganisationSettings(
                {"database": database, "modules": needs.modules, "module_id": "privacy"},
                registries=needs.registries,
            )
            region = await settings.value(ctx, "privacy.residency.region")
        return policy_from(
            applied=True, enforce=enforce, region=None if region is None else str(region),
            local_only=await option_on(database, ctx, "model.policy.local_only"),
            redact=await option_on(database, ctx, "model.policy.pii_redaction"),
        )

    return policy


def _knowledge(needs: RuntimeNeeds, models, http) -> dict[str, object]:
    store = PostgresKnowledgeStore({"database": needs.database})
    parts: dict[str, object] = {
        "store": store,
        "collections": CollectionService(store),
        "answers": ApprovedAnswerService(store, store),
        "search": KnowledgeSearch(store, models, models),
        "lifecycle": KnowledgeLifecycle(store, store, needs.objects),
    }
    if needs.objects is not None and needs.scanner is not None:
        files = {"objects": needs.objects}
        parts["ingest"] = IngestService(
            store, store,
            {DocumentFormat.PDF: PdfParser(files), DocumentFormat.DOCX: DocxParser(files)},
            None, PinnedPageReader({"http": http}), {}, models, None,
            ClamAvScanner({"connect": functools.partial(open_local_stream, *needs.scanner)}),
            needs.objects,
        )
    return parts


def _has_x(modules) -> bool:
    return any(str(getattr(m, "package", "")).endswith(".networks.x") for m in modules)


def _x_parts(needs: RuntimeNeeds, secrets, store, routes, factory) -> dict[str, object]:
    """X's records, sign-in, app access and quota ledger, when X is installed."""
    if not _has_x(needs.modules):
        return {}
    from kazsocial.modules.networks.x.adapters.app_bearer import AppBearerAuth
    from kazsocial.modules.networks.x.adapters.oauth2_pkce import OAuth2PkceAuth
    from kazsocial.modules.networks.x.adapters.quota_ledger import PostgresXQuotaLedger
    from kazsocial.modules.networks.x.adapters.records import (
        PostgresXAccountRecords, PostgresXIntegrationRecords,
    )
    from kazsocial.modules.networks.x.adapters.webhooks import AccountActivityWebhooks

    records = PostgresXAccountRecords({
        "database": needs.database, "routes": routes, "secrets": secrets, "store": store,
    })
    shared = {
        "database": needs.database, "secrets": secrets, "records": records, "routes": routes,
        "store": store, "xdk_client": factory,
    }
    sign_in, app_bearer = OAuth2PkceAuth(shared), AppBearerAuth(shared)
    events = AccountActivityWebhooks({
        **shared, "integration": PostgresXIntegrationRecords({"database": needs.database}),
        "auth": app_bearer,
    })
    return {
        "records": records, "sign_in": sign_in, "app_bearer": app_bearer, "webhooks": events,
        "ledger": PostgresXQuotaLedger({"database": needs.database}),
    }


def _stopped(switches):
    """``(ctx, action) -> bool``: whether the organisation's stop switch holds *action*."""
    async def stopped(ctx, action: str) -> bool:
        return await switches.engaged_for(
            ctx, workspace_id=None, account_id=None, action=action, autonomous=True,
        ) is not None

    return stopped


def _jobs(needs: RuntimeNeeds, parts: Mapping[str, object]) -> JobRunner:
    database = needs.database

    async def active(ctx) -> bool:
        return await tenant_active(database, ctx)

    async def open_for(ctx, option_id: str) -> bool:
        module_id = module_of(needs.registries, option_id)
        return module_id is not None and await operation_open(database, ctx, module_id, option_id)

    limit = getattr(database, "pool_limit", None)
    return JobRunner(
        discover(needs.modules), parts, tenants=getattr(database, "tenant_ids", None),
        active=active, schedule=JobSchedule(database), open_for=open_for,
        together=min(2, limit - 1) if isinstance(limit, int) and limit > 1 else 1,
    )


def _unit_bound(needs: RuntimeNeeds) -> int:
    """The worker's unit bound: the declared setting, never past the pool."""
    from kazsocial.modules.runtime.settings import units_at_once

    bound = units_at_once(needs.max_units)
    limit = getattr(needs.database, "pool_limit", None)
    if isinstance(limit, int) and limit > 0:
        bound = min(bound, limit)
    return bound
