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
import json
import logging
import re
import signal
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from kazsocial.kernel.webhooks import check_address_template
from kazsocial.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.registry import RegistryKind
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
from kazsocial.modules.conversations.ports import DraftState, DraftVersion, Visibility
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
from kazsocial.modules.moderation.adapters.links import UrlhausLinks
from kazsocial.modules.moderation.adapters.pii import PatternPiiDetector
from kazsocial.modules.moderation.services.blocklists import BlocklistService
from kazsocial.modules.moderation.services.incoming import TriageService
from kazsocial.modules.moderation.services.outgoing import DraftModeration
from kazsocial.modules.moderation.services.policies import ModerationPolicyService
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial.modules.profiles.ports import module_of, operation_open, option_on
from kazsocial.modules.runtime.services.jobs import JobRunner, JobSchedule, discover
from kazsocial.kernel import loader
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.options import Status
from kazsocial.kernel.paging import PageRequest
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.audit.adapters.audit import PostgresAuditLog
from kazsocial.modules.channels.adapters.subjects import ChannelSubjects
from kazsocial.modules.conversations.adapters.subjects import ConversationSubjects
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresApprovalStore
from kazsocial.modules.governor.adapters.subjects import GovernorSubjects
from kazsocial.modules.governor.services.kill_switch import KillSwitchService
from kazsocial.modules.governor.services.service import ApprovalService
from kazsocial.modules.memory.adapters.postgres import PostgresMemoryStore
from kazsocial.modules.memory.services.forget import ForgetService
from kazsocial.modules.moderation.adapters.subjects import ModerationSubjects
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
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
from kazsocial.modules.channels.ports import ChannelConnectionId, ChannelKind
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    NetworkId,
    ReplyWindow,
)
from kazsocial.modules.effects.adapters.effects import PostgresIdempotencyStore
from kazsocial.modules.effects.services.idempotency import IdempotencyService
from kazsocial.modules.events.adapters.postgres import PostgresOutbox
from kazsocial.modules.identity.adapters.mail_smtp import SmtpMail
from kazsocial.modules.identity.adapters.machine_postgres import PostgresMachineAccess
from kazsocial.modules.identity.adapters.password_pbkdf2 import Pbkdf2Passwords
from kazsocial.modules.identity.adapters.policies_postgres import PostgresAccessPolicies
from kazsocial.modules.identity.adapters.recovery_codes import BuiltinRecoveryCodes
from kazsocial.modules.identity.adapters.sessions_postgres import PostgresSessionStore
from kazsocial.modules.identity.adapters.tokens import BuiltinOneTimeTokens
from kazsocial.modules.identity.adapters.totp import BuiltinTotp
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.identity.ports import TokenPurpose
from kazsocial.modules.identity.services.accounts import AccountService
from kazsocial.modules.identity.services.machine import MachineAccessService
from kazsocial.modules.identity.services.sign_in import SignInService
from kazsocial.modules.models.ports import (
    ModelProviderConfig,
    ModelProviderId,
    ModelRole,
    ModelRoute,
    ModelRouteId,
    ModelTarget,
)
from kazsocial.modules.profiles.services.profiles import add_module, apply_profile, load_registered
from kazsocial.modules.runtime.ports import NetworkWebhookReply
from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.objects.local import LocalObjectStore
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator, connection_string
from kazsocial.modules.storage.ports import RouteKind
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresMemberStore, PostgresTenantStore
from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest
from kazsocial.modules.tenancy.services.members import MemberService
from kazsocial.modules.tenancy.services.tenants import TenantService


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
_LOOK_BACK = 100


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
        """The draft that carried the question to this person and was sent, or None."""
        page = await self._conversations.interactions(
            ctx, item.account_id, PageRequest(limit=_LOOK_BACK), frozenset({item.kind}))
        for other in page.items:
            if other.person_id != item.person_id or other.id == item.id:
                continue
            for run in await self._flows._runs_for_interaction(ctx, other.id):
                if run.draft_id is None:
                    continue
                draft = await self._conversations.get_draft(ctx, run.draft_id)
                if draft.state is not DraftState.PUBLISHED:
                    continue
                words = (await self._conversations.versions(ctx, draft.id))[-1].text
                if question().en in words or question().ar in words:
                    return draft.id
        return None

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
            await self._requests.receive(ctx, wanted, subject, channel="private_message")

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
        return output if len(text) > _REPLY_ROOM else replace(output, text=text)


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
    #: X's parts by name; empty when X is off.
    x: Mapping[str, object] = field(default_factory=dict)
    #: What is not configured, and why.
    off: Mapping[str, str] = field(default_factory=dict)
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
    if registry is None:
        own = {"module_config": needs.module_config} if needs.module_config else {}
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
    off: dict[str, str] = {}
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
    checks = _moderation(moderation, models)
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
        off["knowledge uploads"] = "they need a file store and a malware scanner"
    x = {}
    if needs.xdk_client is None:
        off["X sign-in"] = "no X client factory is given"
    else:
        x = _build_part(
            off, "X", lambda: _x_parts(needs, secrets, store, tenant_routes),
        ) or {}
    if needs.objects is None:
        off["files"] = "no object store is configured"
    off["staff services"] = "no staff service is built yet"
    for part, why in off.items():
        logger.warning("Off: %s. %s.", part, why)
    behaviour = _build_part(off, "behaviour", lambda: _behaviour(needs, models))
    audit = _build_part(off, "audit", lambda: AuditService(
        PostgresAuditLog({"database": needs.database})))
    # Outside _build_part: a wired eraser left out stops the start.
    privacy = _privacy_parts(needs, store, flow_store)
    if not privacy:
        off["consent and requests"] = "no master key file is given"
    agent = _build_part(off, "agent", lambda: _agent_runtime(
        needs, models, store, effects, policies, checks["outgoing"], behaviour, knowledge,
        privacy,
    ))
    if agent is not None:
        drafting.use(agent)
    jobs = _build_part(off, "periodic jobs", lambda: _jobs(needs, {
        "database": needs.database, "channels": channel_service,
        "notifications": notifications, "audit": audit,
        "privacy_retention": privacy.get("retention"), "memory_forget": privacy.get("forget"),
        "knowledge_lifecycle": None if knowledge is None else knowledge["lifecycle"],
        "knowledge_files": None if knowledge is None or needs.objects is None
        else knowledge["lifecycle"],
        "x_records": x.get("records"), "x_sign_in": x.get("sign_in"),
        "stopped": _stopped(_SwitchesWhileActive(switches, needs.database)),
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
    return Runtime(
        database=needs.database, registry=registry, store=store, journal=journal,
        flows=flow_store, governor=governor, effects=effects, drafting=drafting,
        flow=flow, host=host, worker=worker, directory=directory,
        maintenance=maintenance, channels=channel_service, connections=channel_store,
        notifications=notifications, jobs=jobs, models=models, moderation=checks,
        knowledge=knowledge, behaviour=behaviour, audit=audit,
        privacy=privacy, x=x, off=off, rules=_build_part(off, "rules", lambda: _rule_services(
            policies, moderation, store, needs.registries, PostgresApprovalStore(config),
        )) or {},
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


def _build_part(off: dict, name: str, build):
    """A part, or None with its line: one that cannot be built never stops the rest."""
    try:
        return build()
    except Exception as exc:
        off[name] = f"it could not be built ({type(exc).__name__})"
        logger.warning("Off: %s. %s.", name, off[name])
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

    async def complete(self, ctx, request):
        return await (await self._gateway(ctx)).complete(ctx, request)

    async def embed(self, ctx, request):
        return await (await self._gateway(ctx)).embed(ctx, request)

    async def rerank(self, ctx, *args, **kwargs):
        return await (await self._gateway(ctx)).rerank(ctx, *args, **kwargs)


def _moderation(store, models) -> dict[str, object]:
    """The content checks over one store. The link and bot checks are stubs, so they ask a person."""
    model = ModelClassifier({"models": models})
    rules = ModerationPolicyService(store)
    return {
        "model": model,
        "policies": rules,
        "outgoing": DraftModeration((model,), PatternPiiDetector({}), UrlhausLinks({}), store, rules),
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


def _x_parts(needs: RuntimeNeeds, secrets, store, routes) -> dict[str, object]:
    """X's records, sign-in, app access and quota ledger, when X is installed."""
    if not any(str(getattr(m, "package", "")).endswith(".networks.x") for m in needs.modules):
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
        "store": store, "xdk_client": needs.xdk_client,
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


# -- the operator's commands (kazsocial.config.deployment) -----------------------

_LINK_FOR = timedelta(hours=1)
#: The roles a first model plays.
_FIRST_ROLES = (
    ModelRole.DRAFTING, ModelRole.REPLYING, ModelRole.CLASSIFICATION, ModelRole.MODERATION,
)
_PROVIDERS = ("openai_compatible", "anthropic", "google_gemini")
_NO_MODERATION = (
    "Content checks have no model: every reply will wait for a person. Add one with add-model. "
    "لا نموذج لمراجعة المحتوى: كل رد سينتظر شخصا. أضف نموذجا بالأمر add-model."
)


def _say(en: str, ar: str) -> str:
    return f"{en} {ar}"


def _secret_file(path: object) -> str:
    try:
        value = Path(str(path)).read_text(encoding="utf-8").strip("\r\n")
    except (OSError, UnicodeError):
        value = ""
    if not value:
        raise ConfigError(_say(
            f"The secret file {path} cannot be read or is empty.",
            f"ملف السر {path} فارغ أو تعذرت قراءته."))
    return value


class _Connection:
    """One connection string, kept in memory, as the database adapter asks for it."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    async def reveal_connection(self, ref: str) -> str:
        del ref
        return self._dsn


def _dsn_config(config: Mapping, *, owner: bool = False) -> dict[str, object]:
    database = config.get("database", {})
    user = database.get("owner_user", "kazsocial_owner") if owner else database.get(
        "user", "kazsocial_app")
    password = _secret_file(database.get("owner_password_file" if owner else "password_file"))
    dsn = connection_string(
        host=database.get("host", "localhost"), port=database.get("port", 5432),
        dbname=database.get("name", "kazsocial"),
        sslmode=database.get("sslmode", "verify-full"), user=user, password=password)
    return {"dsn_ref": "secret://database", "secrets": _Connection(dsn)}


def _runtime_needs(config: Mapping, database, modules, registries, vault) -> RuntimeNeeds:
    public = str(config.get("public_url", "")).rstrip("/")
    served = public.startswith("https://")
    objects = config.get("objects", {})
    scanner = config.get("scanner")
    return RuntimeNeeds(
        database=database, registries=registries, modules=modules, secrets=vault,
        objects=None if not objects.get("folder") else LocalObjectStore({
            "folder": objects["folder"],
            "max_bytes": int(objects.get("max_mb", 100)) * 1024 * 1024,
        }),
        scanner=None if not scanner else (str(scanner["host"]), int(scanner["port"])),
        master_key_file=config.get("secrets", {}).get("master_key_file"),
        allow_private=bool(config.get("models", {}).get("allow_private", False)),
        module_config={
            f"networks.{name}": dict(config[name])
            for name in ("instagram", "messenger") if config.get(name)
        } or None,
        network_webhook_url=f"{public}/v1/hooks/x/{{key}}" if served else None,
        channel_webhook_url=f"{public}/v1/hooks/channels/{{key}}" if served else None,
    )


def _open_parts(config: Mapping):
    """The app's database, the vault and the whole runtime, built and not started."""
    modules = tuple(loader.find_modules())
    registries = registries_at_start(modules)
    database = PostgresDatabase(_dsn_config(config))
    vault = BuiltinVault({
        "database": database,
        "master_key_path": config.get("secrets", {}).get("master_key_file"),
    })
    return database, vault, build_runtime(
        _runtime_needs(config, database, modules, registries, vault))


def _app_events(runtime: Runtime):
    """X's deliveries, signed for a whole app: the web route asks this first."""
    events = runtime.x.get("webhooks")
    if events is None:
        return None
    from kazsocial.modules.networks.x.adapters.webhooks import app_route_key
    from kazsocial.modules.networks.x.ports import XAppId
    routes = PostgresTenantRoutes({"database": runtime.database})

    async def take(key, method, query, headers, body):
        try:
            app_id = XAppId(UUID(str(key)))
        except ValueError:
            return None
        tenant = await routes.resolve(RouteKind.NETWORK_WEBHOOK, app_route_key(app_id))
        if tenant is None:
            return None
        try:
            if str(method).upper() in ("GET", "HEAD"):
                answer = await events.answer_crc(
                    app_id, str(query.get("crc_token", "")), headers=dict(headers),
                    nonce=str(query.get("nonce", "")))
                return NetworkWebhookReply(
                    status=200, body=json.dumps({"response_token": answer}).encode(),
                    headers={"content-type": "application/json"}, challenge=True)
            items = await events.receive_delivery(app_id, dict(headers), body)
            ctx = Context(
                tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="x-webhook")
            accounts = {
                account.external_id: account for account in await runtime.store.accounts(
                    ctx, None, NetworkId("x.network"))
            }
            taken = dropped = 0
            for external, account in accounts.items():
                mine = [item for item in items if item.external_account_id == external]
                if mine:
                    await runtime.host.take_delivered(ctx, account, mine)
                    taken += len(mine)
            dropped = len(items) - taken
        except PolicyRefused:
            return NetworkWebhookReply(status=401)
        except Exception as exc:  # anything else: X must send it again
            logger.warning("A delivery from X was not handled: %s", type(exc).__name__)
            return NetworkWebhookReply(status=503, body=b"try again")
        return NetworkWebhookReply(status=200, taken=taken, dropped=dropped)

    return take


def _x_accounts(runtime: Runtime, vault):
    """X's account service, only with a client factory: without one X is off."""
    records, auth = runtime.x.get("records"), runtime.x.get("sign_in")
    if records is None or auth is None or auth.config.get("xdk_client") is None:
        return None
    from kazsocial.modules.networks.x.adapters.capability import DeclaredXPlan
    from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
    from kazsocial.modules.networks.x.services.accounts import XAccountService

    base = {"database": runtime.database, "secrets": vault, **auth.config}
    return XAccountService(
        auth, XdkApiClient(base), records, DeclaredXPlan(base), vault,
        PostgresOutbox(base), PostgresAlerts(base), webhooks=runtime.x.get("webhooks"),
        conversations=runtime.store)


def web_parts(config: Mapping) -> dict[str, object]:
    """What ``api.handlers.Deps`` is built from."""
    public = urlsplit(str(config.get("public_url", "")))
    if public.scheme != "https" or not public.netloc:
        raise ConfigError(_say(
            "The web service needs an https public_url.", "خدمة الويب تحتاج public_url بـ https."))
    database, vault, runtime = _open_parts(config)
    base = {"database": database}
    users, members = PostgresUserStore(base), PostgresMemberStore(base)
    passwords, tokens = Pbkdf2Passwords(base), BuiltinOneTimeTokens(base)
    sessions, recovery = PostgresSessionStore(base), BuiltinRecoveryCodes(base)
    totp = BuiltinTotp({**base, "secrets": vault})
    limiter = InProcessRateLimiter({})
    mail = None
    if config.get("mail"):
        mail = SmtpMail({
            **config["mail"], "link_base": str(config["public_url"]), "secrets": vault,
            "users": users,
        })
    return {
        "public_origin": f"{public.scheme}://{public.netloc}",
        "limiter": limiter, "sessions": sessions, "members": members,
        "may": _member_may(database),
        "idempotency": IdempotencyService(PostgresIdempotencyStore(base)),
        "sign_in": SignInService(
            users, passwords, None, tokens, totp, None, recovery, {}, {}, sessions,
            PostgresAccessPolicies(base), None, members, limiter, mail),
        "accounts": AccountService(
            users, passwords, tokens, sessions, totp, None, recovery, members, limiter),
        "member_service": MemberService(
            members, PostgresRoleStore(base), PostgresOutbox(base), mail),
        "machine": MachineAccessService(PostgresMachineAccess(base), PostgresRoleStore(base)),
        "channel_service": runtime.channels, "channel_store": runtime.connections,
        "channel_links": PostgresChannelLinks(base), "secrets": vault,
        "notifications": runtime.notifications, "conversations": runtime.store,
        "x_accounts": _x_accounts(runtime, vault), "x_auth": runtime.x.get("sign_in"),
        "approvals": _WakingApprovals(ApprovalService(
            PostgresApprovalStore(base), PostgresRoleStore(base), None, {}, database=database,
            drafts=runtime.store, revise=runtime.directory._revise,
            limit=runtime.directory._limit), runtime.worker.wake),
        "kill_switch": KillSwitchService(PostgresKillSwitch(base), database),
        "host": runtime.host,
        "app_events": _app_events(runtime),
        "trusted_proxies": frozenset(config.get("web", {}).get("trusted_proxies", ())),
    }


async def _organisations(database) -> list[tuple[object, object]]:
    """Each organisation that has an owner, with that member."""
    found = []
    for tenant in await database.tenant_ids():
        ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="operator")

        async def work(session, tenant=tenant):
            return await session.fetch_value(
                "select m.id from members m "
                "join member_roles g on g.tenant_id = m.tenant_id and g.member_id = m.id "
                "join roles r on r.tenant_id = g.tenant_id and r.id = g.role_id "
                "where m.tenant_id = %s and r.key = 'owner' and m.status = 'active' "
                "order by m.created_at limit 1",
                (tenant,),
            )

        owner = await database.transaction(ctx, work)
        if owner is not None:
            found.append((tenant, owner))
    return found


async def _owner_context(database, config: Mapping) -> Context:
    """The operator acts as the owner of the one organisation, or of the one the file names."""
    wanted = str(config.get("organisation", {}).get("id", ""))
    found = [
        item for item in await _organisations(database) if not wanted or str(item[0]) == wanted]
    if len(found) != 1:
        raise ConfigError(_say(
            "Make the first organisation with first-org, or name one as organisation.id.",
            "أنشئ الجهة الأولى بالأمر first-org، أو سمها في organisation.id."))
    tenant, owner = found[0]
    ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.MEMBER, owner), trace_id="operator")

    async def work(session):
        return await session.fetch_value(
            "select id from workspaces where tenant_id = %s order by created_at limit 1",
            (tenant,))

    return ctx.in_workspace(await database.transaction(ctx, work))


def _given(args: Mapping[str, str], name: str) -> str:
    value = args.get(name, "").strip()
    if not value:
        raise ConfigError(_say(f"Give --{name}.", f"أعط --{name}."))
    return value


async def operate(command: str, config: Mapping, args: Mapping[str, str], ask, show, stop=None) -> None:
    """Run one operator command.

    ``ask(prompt)`` reads a secret without echo and ``show(text)`` prints to the
    terminal only: a one-time link or code is never logged.
    """
    database, vault, runtime = _open_parts(config)

    def secret(prompt: str) -> str:
        if args.get("secret-file"):
            return _secret_file(args["secret-file"])
        value = ask(prompt)
        if not value:
            raise ConfigError(_say("Nothing was given.", "لم يُعط شيء."))
        return value

    try:
        await _command(command, config, args, ask, show, secret, database, vault, runtime, stop)
    finally:
        await database.close()


async def _command(command, config, args, ask, show, secret, database, vault, runtime, stop):
    if command == "check":
        await _check(config, database, show)
    elif command == "first-org":
        await _first_organisation(config, args, show, database)
    elif command == "set-password":
        await _set_password(args, ask, show, database)
    elif command == "worker":
        await _work(runtime, stop)
    else:
        ctx = await _owner_context(database, config)
        if command == "add-secret":
            ref = await vault.put(
                ctx, f"operator/{_given(args, 'name')}/{new_id()}",
                SecretValue(secret("Secret / السر: ")), purpose="operator.secret")
            show(ref.uri())
        elif command == "add-model":
            await _add_model(args, secret, show, database, vault, ctx)
        elif command == "add-bot":
            await _add_bot(args, secret, show, vault, runtime, ctx)
        elif command == "add-account":
            await _add_account(config, args, ask, secret, show, vault, runtime, ctx)


async def _check(config, database, show) -> None:
    organisations = await _organisations(database)
    if not organisations:
        show(_say("No organisation yet: run first-org.", "لا توجد جهة بعد: شغّل first-org."))
    store = PostgresModelStore({"database": database})
    for tenant, owner in organisations:
        ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.MEMBER, owner), trace_id="operator")
        roles = {route.role for route in await store.routes(ctx, None)}
        if ModelRole.MODERATION not in roles:
            show(f"{tenant}: {_NO_MODERATION}")
        if ModelRole.DRAFTING not in roles:
            show(f"{tenant}: " + _say("No drafting model.", "لا نموذج للصياغة."))
    if not config.get("scanner"):
        show(_say("No malware scanner: files cannot be uploaded.",
                  "لا ماسح للبرمجيات الخبيثة: لا يمكن رفع الملفات."))
    if not config.get("mail"):
        show(_say("No mail: password links are printed here, and invitations cannot be sent.",
                  "لا بريد: تُطبع روابط كلمة المرور هنا، ولا تُرسل الدعوات."))
    show(_say("The database answers.", "قاعدة البيانات تستجيب."))


async def _first_organisation(config, args, show, database) -> None:
    name, email = _given(args, "name"), _given(args, "email")
    profile_id = args.get("profile") or "profiles.personal"
    try:
        kind = TenantKind(args.get("kind") or "individual")
        locale = Locale(args.get("language") or "en")
    except ValueError:
        raise ConfigError(_say(
            "--kind is company, government, non_profit, education or individual, "
            "--language en or ar.",
            "‏--kind هو company أو government أو non_profit أو education أو individual، "
            "و--language هو en أو ar.")) from None
    if await _organisations(database):
        raise ConfigError(_say(
            "An organisation is already there.", "توجد جهة من قبل."))
    modules = tuple(loader.find_modules())
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    if profile_id not in profiles:
        raise ConfigError(_say(
            f"Profiles: {', '.join(sorted(profiles))}.", f"الملفات: {', '.join(sorted(profiles))}."))
    region = config.get("organisation", {}).get("residency_region")
    supplied = {"privacy.residency.region": region} if region else None
    statements: list[str] = []

    def apply(tenant: str) -> None:
        apply_profile(
            profiles[profile_id], profiles, modules, registries, tenant, statements.append,
            supplied=supplied)

    apply(str(new_id()))  # refuse a bad profile before anything is made
    statements.clear()
    owner = _dsn_config(config, owner=True)
    owner_database = PostgresDatabase(owner)
    try:
        service = TenantService(
            PostgresTenantStore({"database": owner_database}), None, None, None, None, None)
        tenant = await service.provision(TenantRequest(
            name=name, kind=kind, owner_email=email, name_ar=args.get("name-ar", ""),
            default_locale=locale))
    finally:
        await owner_database.close()
    apply(str(tenant.id))
    await PostgresMigrator(owner).execute(statements[0])
    show(_say(f"Organisation made: {tenant.id}", f"أُنشئت الجهة: {tenant.id}"))
    base = {"database": database}
    user = await PostgresUserStore(base).find_by_email(email)
    token = await BuiltinOneTimeTokens(base).issue_token(
        user.id, TokenPurpose.PASSWORD_RESET, _LINK_FOR)
    public = str(config.get("public_url", "")).rstrip("/")
    show(_say(
        "Set the owner's password within one hour. This is shown once:",
        "اضبط كلمة مرور المالك خلال ساعة. يظهر هذا مرة واحدة:"))
    show(f"{public}/reset-password#token={token}")


async def _set_password(args, ask, show, database) -> None:
    link = _secret_file(args["link-file"]) if args.get("link-file") else ask(
        "Link or token / الرابط أو الرمز: ")
    token = link.strip().rsplit("#token=", 1)[-1]
    if args.get("password-file"):
        password = _secret_file(args["password-file"])
    else:
        password = ask("New password / كلمة المرور الجديدة: ")
        if password != ask("Again / مرة أخرى: "):
            raise ConfigError(_say("The two differ.", "الكلمتان مختلفتان."))
    base = {"database": database}
    service = SignInService(
        PostgresUserStore(base), Pbkdf2Passwords(base), None, BuiltinOneTimeTokens(base), None,
        None, None, {}, {}, None, None, None, None, InProcessRateLimiter({}), None)
    if not await service.reset_password(token, password):
        raise ConfigError(_say(
            "That link cannot be used. It works once, for an hour.",
            "لا يمكن استخدام هذا الرابط. يعمل مرة واحدة ولمدة ساعة."))
    show(_say("The password is set.", "ضُبطت كلمة المرور."))


async def _add_model(args, secret, show, database, vault, ctx) -> None:
    kind, name, model = _given(args, "type"), _given(args, "name"), _given(args, "model")
    if kind not in _PROVIDERS:
        raise ConfigError(_say(f"--type is one of {', '.join(_PROVIDERS)}.",
                               f"‏--type أحد {', '.join(_PROVIDERS)}."))
    local = args.get("local", "no") == "yes"
    ref = None
    # A local server may take no key.
    if not local or args.get("secret-file"):
        ref = await vault.put(
            ctx, f"model/{name}/{new_id()}", SecretValue(secret("API key / المفتاح: ")),
            purpose="model.api_key")
    store = PostgresModelStore({"database": database})
    provider = ModelProviderId(new_id())
    await store.save_provider(ctx, ModelProviderConfig(
        id=provider, option_id=f"model.provider.{kind}", name=name,
        kind=ProviderKind.SELF_HOSTED if local else ProviderKind.HOSTED,
        base_url=args.get("url") or None, secret_ref=ref, region=args.get("region") or None))
    wanted = [(role, model) for role in _FIRST_ROLES]
    if args.get("embedding-model"):
        wanted.append((ModelRole.EMBEDDINGS, args["embedding-model"]))
    taken = {route.role for route in await store.routes(ctx, None) if route.workspace_id is None}
    for role, chosen in wanted:
        if role in taken:
            show(_say(f"{role.value} already has a model.", f"للدور {role.value} نموذج من قبل."))
            continue
        await store.save_route(ctx, ModelRoute(
            id=ModelRouteId(new_id()), role=role, primary=ModelTarget(provider, chosen),
            max_output_tokens=1024))
    show(_say(f"Model added: {provider}", f"أُضيف النموذج: {provider}"))


async def _add_bot(args, secret, show, vault, runtime, ctx) -> None:
    if runtime.channels.webhook_url is None:
        raise ConfigError(_say(
            "Telegram is received by webhook: set an https public_url.",
            "يصل تيليجرام عبر الويب هوك: اضبط public_url بـ https."))
    name = _given(args, "name")
    ref = await vault.put(
        ctx, f"channel/{name}/{new_id()}", SecretValue(secret("Bot token / رمز البوت: ")),
        purpose="channel.bot_token")
    check = await runtime.channels.connect(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="telegram", name=name,
        adapter="channel.telegram", secret_refs={"bot_token": ref.uri()}))
    if not check.ok:
        raise ConfigError(" ".join(check.problems) or _say("Telegram refused.", "رفض تيليجرام."))
    code = await runtime.channels.issue_link_code(ctx, ctx.actor.id, ChannelKind.TELEGRAM)
    show(_say(
        "Connected. Send this code to the bot in a direct chat, once the web service runs:",
        "تم الربط. أرسل هذا الرمز إلى البوت في محادثة خاصة بعد تشغيل خدمة الويب:"))
    show(code.code)


async def _turn_on(config: Mapping, module_id: str, ctx: Context) -> None:
    """Turn a platform's module on for the organisation, with its wired options.

    No profile turns a messaging platform on. The database runs the change as its
    owner and has the last word; the same call again writes nothing.
    """
    modules = tuple(loader.find_modules())
    package = next(module.package for module in modules if module.id == module_id)
    wired = tuple(
        option.id for option in importlib.import_module(f"{package}.options").OPTIONS
        # The floors are on by themselves.
        if option.status is Status.WIRED and ".floor." not in option.id
    )
    owner = PostgresMigrator(_dsn_config(config, owner=True))
    tenant = str(ctx.tenant_id)
    read = {
        name: await owner.fetch_text(f"select {name}('{UUID(tenant)}'::uuid)::text")
        for name in (
            "kazsocial_tenant_settings_json", "kazsocial_tenant_option_choices_json")
    }
    statements: list[str] = []
    add_module(
        module_id, load_registered(modules), modules, registries_at_start(modules), tenant,
        statements.append, options_on=wired,
        query=lambda sql: next(text for name, text in read.items() if name in sql),
    )
    for statement in statements:
        await owner.execute(statement)


async def _add_account(config, args, ask, secret, show, vault, runtime, ctx) -> None:
    network = _given(args, "network")
    public = str(config.get("public_url", "")).rstrip("/")
    if network == "x":
        raise ConfigError(_say(
            "X cannot be connected yet: no X client factory is built, so X is off.",
            "لا يمكن ربط X بعد: لم يُبن مصنع عميل X، فوحدة X متوقفة."))
    if network not in ("instagram", "messenger", "whatsapp"):
        raise ConfigError(_say("--network is instagram, messenger, whatsapp or x.",
                               "‏--network هو instagram أو messenger أو whatsapp أو x."))
    await _turn_on(config, f"networks.{network}", ctx)
    if network in ("instagram", "messenger"):
        adapter = runtime.registry.network(f"{network}.network")
        start = await adapter.start_connect(ctx, ctx.workspace_id, f"{public}/connected")
        show(start.authorization_url)
        answered = ask(_say(
            "Sign in, then paste the address you were sent to (hidden): ",
            "سجّل الدخول ثم الصق العنوان الذي وصلت إليه (مخفي): "))
        query = parse_qs(urlsplit(answered.strip()).query)
        state, code = query.get("state", [""])[0], query.get("code", [""])[0]
        if state != start.state or not code:
            raise ConfigError(_say("That address does not answer this sign-in.",
                                   "هذا العنوان لا يخص تسجيل الدخول هذا."))
        account = await adapter.finish_connect(ctx, state, code)
    else:
        phone, business = _given(args, "phone-id"), _given(args, "messaging-id")
        handle = _given(args, "handle")

        async def keep(name: str, prompt: str):
            path = args.get(f"{name}-file")
            value = _secret_file(path) if path else ask(prompt)
            if not value:
                raise ConfigError(_say("Nothing was given.", "لم يُعط شيء."))
            return await vault.put(
                ctx, f"whatsapp/{phone}/{name}/{new_id()}", SecretValue(value),
                purpose="network.webhook" if name != "secret" else "network.token")

        ref = await keep("secret", "Access token / رمز الوصول: ")
        signing = await keep("app-secret", "App secret / سر التطبيق: ")
        challenge = await keep("verify-token", "Verify token / رمز التحقق: ")
        saved = await runtime.store.save_account(ctx, ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
            network=NetworkId("whatsapp.network"), external_id=phone, handle=handle,
            status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
            reply_window=ReplyWindow.TIMED, webhook_secret_ref=signing.id,
            webhook_challenge_ref=challenge.id))
        await runtime.registry.network("whatsapp.network").save_account_details(
            ctx, saved, business, ref)
        account = await runtime.store.get_account(ctx, saved)
    show(_say(f"Account connected: {account.handle}", f"رُبط الحساب: {account.handle}"))
    key = await runtime.host.open_webhook(ctx, account.id)
    show(_say(
        "Register this callback address at Meta and subscribe to messages. It is shown once:",
        "سجّل عنوان الاستدعاء هذا لدى ميتا واشترك في الرسائل. يظهر مرة واحدة:"))
    show(f"{public}/v1/hooks/x/{key}")


async def _work(runtime: Runtime, stop) -> None:
    """Run the worker and the periodic jobs until asked to stop."""
    done = threading.Event() if stop is None else stop
    if stop is None:
        for name in (signal.SIGINT, signal.SIGTERM):
            signal.signal(name, lambda *_: done.set())
    await runtime.start()
    try:
        logger.info("The worker runs. العامل يعمل.")
        while not done.is_set():
            await asyncio.sleep(1)
    finally:
        await runtime.stop()
