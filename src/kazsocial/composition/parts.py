"""The services ``build_runtime`` puts together, one function for each group."""

from __future__ import annotations

import functools
import logging
from collections.abc import Mapping

from kazsocial.kernel.errors import ConfigError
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
from kazsocial.modules.memory.adapters.consent import MemoryConsent
from kazsocial.modules.memory.services.recall import RecallService
from kazsocial.modules.models.adapters.language import ScriptLanguageDetector
from kazsocial.modules.tools.adapters.escalate import EscalateTool
from kazsocial.modules.tools.adapters.knowledge_search import KnowledgeSearchTool
from kazsocial.modules.tools.adapters.memory_recall import MemoryRecallTool
from kazsocial.modules.tools.adapters.shared import ReadConversationTool
from kazsocial.modules.governor.services.crisis import CrisisService
from kazsocial.modules.governor.services.engagement import EngagementService
from kazsocial.modules.governor.services.escalation import EscalationService
from kazsocial.modules.governor.services.policies import ApprovalPolicyService
from kazsocial.modules.governor.services.timing import TimingService
from kazsocial.modules.moderation.adapters.classifiers import ModelClassifier
from kazsocial.modules.storage.ports import tenant_active
from kazsocial.modules.events.adapters.postgres import PostgresOutbox
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
from kazsocial.modules.knowledge.adapters.postgres import PostgresKnowledgeStore
from kazsocial.modules.knowledge.services.answers import ApprovedAnswerService
from kazsocial.modules.knowledge.services.collections import CollectionService
from kazsocial.modules.knowledge.services.lifecycle import KnowledgeLifecycle
from kazsocial.modules.knowledge.services.search import KnowledgeSearch
from kazsocial.modules.models.adapters.anthropic import AnthropicProvider
from kazsocial.modules.models.adapters.google_gemini import GeminiProvider
from kazsocial.modules.models.adapters.openai_compatible import OpenAICompatibleProvider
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
from kazsocial.modules.moderation.services.web_risk import WebRiskService
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial.modules.profiles.ports import module_of, operation_open, option_on
from kazsocial.modules.runtime.services.jobs import JobRunner, JobSchedule, discover
from kazsocial.modules.behaviour.adapters.behaviour_store import PostgresBehaviourStore
from kazsocial.modules.behaviour.adapters.occasions import IslamicOccasions
from kazsocial.modules.behaviour.services.occasions import OccasionService
from kazsocial.modules.behaviour.services.profile import BehaviourService
from kazsocial.modules.behaviour.services.stances import StanceService
from kazsocial.modules.behaviour.services.style import StyleService
from kazsocial.composition.needs import RuntimeNeeds

logger = logging.getLogger(__name__)


def _agent_runtime(
    needs, models, store, effects, subjects, moderation, behaviour, knowledge, privacy,
    governor, approvals,
) -> AgentRuntime:
    """The checked turn over the composed parts. A part not given makes a draft need a person.
    """
    config = {"database": needs.database}
    records = PostgresAgentRecords(config)
    search = None if knowledge is None else knowledge["search"]
    memory = consent = None
    if privacy:
        kept = privacy["memory"]
        memory = RecallService(kept, kept, kept, models, models)
        consent = MemoryConsent(needs.database)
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
    links = BuiltInLinks({
        "store": store, "documents": PostgresKnowledgeStore({"database": needs.database}),
        "outside": GoogleWebRiskLinks({"http": http, "secrets": secrets, "keys": store}),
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
        "web_risk": WebRiskService(store, secrets),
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


def _x_network(x: Mapping, client, config) -> dict[str, object]:
    """What X's adapter is given beside what every adapter is: the client and X's own parts."""
    from kazsocial.modules.networks.x.adapters.quota_ledger import PostgresXQuotaLedger

    given = {"api": client, "quota": PostgresXQuotaLedger(config)}
    if x:
        records = x["records"]

        async def app_id(ctx):
            """The organisation's one app. With none or several the sign-in names it itself."""
            apps = await records.list_apps(ctx)
            if len(apps) != 1:
                raise ConfigError(
                    "Connect X with exactly one app, or name the app. "
                    "اربط X بتطبيق واحد فقط أو حدد التطبيق.")
            return apps[0].id

        given |= {
            "signin": x["accounts"], "app_id": app_id, "activity": x["webhooks"],
            "auth": x["sign_in"],
        }
    return given


def _x_parts(
    needs: RuntimeNeeds, secrets, store, routes, factory, client=None,
) -> dict[str, object]:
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
    from kazsocial.modules.networks.x.adapters.capability import DeclaredXPlan
    from kazsocial.modules.networks.x.services.accounts import XAccountService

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
    parts = {
        "records": records, "sign_in": sign_in, "app_bearer": app_bearer, "webhooks": events,
        "ledger": PostgresXQuotaLedger({"database": needs.database}),
    }
    if client is not None:
        base = {**shared, "database": needs.database}
        parts["accounts"] = XAccountService(
            sign_in, client, records, DeclaredXPlan(base), secrets, PostgresOutbox(base),
            PostgresAlerts(base), webhooks=events, conversations=store)
    return parts


def _stopped(switches):
    """``(ctx, action) -> bool``: whether the organisation's stop switch holds *action*."""
    async def stopped(ctx, action: str) -> bool:
        return await switches.engaged_for(
            ctx, workspace_id=None, account_id=None, action=action, autonomous=True,
        ) is not None

    return stopped


def _jobs(needs: RuntimeNeeds, parts: Mapping[str, object], lend=None) -> JobRunner:
    database = needs.database

    async def active(ctx) -> bool:
        return await tenant_active(database, ctx)

    async def open_for(ctx, option_id: str) -> bool:
        module_id = module_of(needs.registries, option_id)
        return module_id is not None and await operation_open(database, ctx, module_id, option_id)

    limit = getattr(database, "pool_limit", None)
    return JobRunner(
        discover(needs.modules, lend), parts, tenants=getattr(database, "tenant_ids", None),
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
