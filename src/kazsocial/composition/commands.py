"""The operator's commands, and what is read from the configuration file.

The runtime itself is built by ``kazsocial.composition.build_runtime``.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import os
import signal
import sys
import threading
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID
from kazsocial.kernel.webhooks import address_of
from kazsocial.modules.agent.services.evaluation import CASES, cases_from, estimate, run_cases
from kazsocial.modules.agent.services.trying import TryAnswer
from kazsocial.modules.governor.services.subjects import SubjectPolicyService
from kazsocial.modules.storage.services.migrations import discover as discover_migrations
from kazsocial.modules.agent.services.trying import TryAnswer
from kazsocial.modules.governor.adapters.tool_policies import PostgresToolPolicyStore
from kazsocial.modules.governor.services.policies import ToolPolicyService
from kazsocial.modules.observability.adapters.logs import JsonLogging
from kazsocial.modules.observability.adapters.logs import TextLogging
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
from kazsocial.modules.observability.services.health import HealthService
from kazsocial.modules.observability.ports import HealthState
from kazsocial.modules.runtime.services.watch import health_checks
from kazsocial.modules.runtime.services.watch import watch
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresSettingsStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import PostgresOrgStore
from kazsocial.modules.channels.notifiers.store_postgres import PostgresNotificationStore
from kazsocial.modules.memory.services.writer import MemoryWriter
from kazsocial.modules.memory.services.sensitive import SensitiveTraitGuard
from kazsocial.modules.memory.adapters.sensitive import LexiconSensitiveGuard
from kazsocial.modules.memory.adapters.sensitive import ModelSensitiveGuard
from kazsocial.modules.profiles.adapters.settings import OrganisationSettingsChange
from kazsocial.modules.tenancy.adapters.tenancy_flags import BuiltinFeatureFlags
from kazsocial.modules.identity.services.sessions import SessionService
from kazsocial.modules.privacy.services.holds import LegalHoldService
from kazsocial.modules.behaviour.adapters.behaviour_store import PostgresBehaviourStore
from kazsocial.modules.behaviour.services.occasions import OccasionService
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore
from kazsocial.modules.tenancy.services.org import OrgService
from kazsocial.modules.tenancy.services.settings import SettingsService
from kazsocial.modules.identity.services.access import AuthzService
from kazsocial.modules.tenancy.adapters.authz_engines import BuiltinRbacEngine
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresAccessGovernance
from kazsocial.modules.conversations.adapters.connect_attempts import PostgresConnectAttempts
from kazsocial.modules.conversations.services.accounts import AccountConnectService
from kazsocial.modules.tenancy.adapters.first_use import FirstOrganisation
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazsocial.modules.channels.ports import ChannelConnection
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.agent.adapters.records import PostgresAgentRecords
from kazsocial.modules.agent.services.reasons import REASONS
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.knowledge.services.admin import KnowledgeAdminService
from kazsocial.modules.models.services.admin import ModelAdminService
from kazsocial.modules.models.adapters.store import PostgresModelStore
from kazsocial.modules.models.ports import ProviderKind
from kazsocial.kernel import loader
from kazsocial.kernel.context import Actor, ActorKind, Context, bind_log
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.options import Status
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresApprovalStore
from kazsocial.modules.governor.services.kill_switch import KillSwitchService
from kazsocial.modules.governor.services.service import ApprovalService
from kazsocial.modules.observability.adapters.alerts import PostgresAlerts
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
    ModelRole,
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
from kazsocial.composition.first_flows import ask_first, on_connect
from kazsocial.composition import (
    Runtime,
    RuntimeNeeds,
    _WakingApprovals,
    _member_may,
    build_runtime,
)

logger = logging.getLogger(__name__)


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
    key = "owner_password_file" if owner else "password_file"
    if not database.get(key):
        raise ConfigError(_say(
            f"'database.{key}' is missing from the settings file.",
            f"‏'database.{key}' مفقود من ملف الإعداد."))
    password = _secret_file(database[key])
    dsn = connection_string(
        host=database.get("host", "localhost"), port=database.get("port", 5432),
        dbname=database.get("name", "kazsocial"),
        sslmode=database.get("sslmode", "verify-full"), user=user, password=password)
    return {"dsn_ref": "secret://database", "secrets": _Connection(dsn)}


async def check_schema(config: Mapping) -> None:
    """Refuse to start on a database that does not fit this version. Nothing is changed."""
    migrator = PostgresMigrator(_dsn_config(config))
    applied = {(record.source, record.version) for record in await migrator.applied()}
    files = discover_migrations(modules=loader.find_modules())
    known = {(item.source, item.version) for item in files}
    if applied - known:
        raise ConfigError(_say(
            "The database was migrated by a newer version of KazSocial. Run that version.",
            "رحّل إصدار أحدث من KazSocial قاعدة البيانات. شغّل ذلك الإصدار."))
    if known - applied:
        raise ConfigError(_say(
            "The database is older than this version of KazSocial. Run migrate first.",
            "قاعدة البيانات أقدم من هذا الإصدار من KazSocial. شغّل migrate أولا."))
    if await migrator.verify():
        raise ConfigError(_say(
            "A migration differs from the one that was applied. Run the version that was installed.",
            "ترحيل يختلف عما طُبّق. شغّل الإصدار الذي ثُبّت."))


def network_hook(public: str) -> str:
    """The address a platform delivers to, one for every platform; ``{key}`` is filled in."""
    return f"{public.rstrip('/')}/v1/hooks/networks/{{key}}"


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
        network_webhook_url=network_hook(public) if served else None,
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
                tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()),
                trace_id=f"x-webhook-{new_id()}")
            bind_log(ctx)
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


def _screen_parts(
    runtime: Runtime, database, vault, members, sessions, totp, tokens, hook: str,
) -> dict:
    """What the staff screens' routes read and write. A part that is off stays None."""
    base = {"database": database}

    async def webhook_address(ctx, account_id) -> str:
        return address_of(hook, await runtime.host.open_webhook(ctx, account_id))

    roles, settings = PostgresRoleStore(base), PostgresSettingsStore(base)
    orgs, tenants = PostgresOrgStore(base), PostgresTenantStore(base)
    notices = PostgresNotificationStore(base)
    knowledge = runtime.knowledge or {}
    privacy, behaviour = runtime.privacy, runtime.behaviour or {}
    memory, store = privacy.get("memory"), privacy.get("store")
    agent = runtime.drafting.agent
    writer = None
    if memory is not None:
        writer = MemoryWriter(
            memory, memory, memory, memory, SensitiveTraitGuard((
                LexiconSensitiveGuard({}), ModelSensitiveGuard({"chat": runtime.models}),
            )), runtime.models)
    changer = OrganisationSettingsChange(
        {**base, "modules": tuple(loader.find_modules()), "store": settings},
        registries=registries_at_start(tuple(loader.find_modules())))
    flags = BuiltinFeatureFlags(base)
    return {
        "session_service": SessionService(
            sessions, PostgresAccessPolicies(base), totp, None, tokens, members),
        "wake": runtime.worker.wake,
        "knowledge_store": knowledge.get("store"), "collections": knowledge.get("collections"),
        "ingest": knowledge.get("ingest"), "search": knowledge.get("search"),
        "answers": knowledge.get("answers"), "objects": runtime.objects,
        "tool_policies": ToolPolicyService(
            PostgresToolPolicyStore(base), registries_at_start(tuple(loader.find_modules()))),
        "memory_store": memory, "writer": writer, "forget": privacy.get("forget"),
        "privacy_store": store, "subjects": privacy.get("requests"),
        "consent": privacy.get("consent"), "retention": privacy.get("retention"),
        "holds": None if store is None else LegalHoldService(store),
        # Writing needs the store alone, not the calendar's expectations.
        "occasions": OccasionService((), PostgresBehaviourStore(base)),
        "trying": None if agent is None else TryAnswer(agent),
        "behaviour_store": PostgresBehaviourStore(base), "behaviour": behaviour.get("profile"),
        "stances": behaviour.get("stances"), "audit": runtime.audit,
        "model_store": PostgresModelStore(base), "gateway": runtime.models,
        "model_admin": ModelAdminService(
            PostgresModelStore(base), vault, runtime.models.gateway),
        "knowledge_admin": KnowledgeAdminService(
            knowledge["store"], knowledge["ingest"], knowledge["search"],
        ) if "ingest" in knowledge else None,
        "moderation_store": PostgresModerationStore(base),
        "moderation_policies": runtime.moderation["policies"],
        "blocklists": runtime.moderation["blocklists"],
        "web_risk": runtime.moderation["web_risk"],
        "approval_policies": runtime.rules.get("approvals"), "governor": runtime.governor,
        "policy_store": runtime.policy_store, "timing": runtime.rules.get("timing"),
        "engagement": runtime.rules.get("engagement"),
        "escalations": runtime.rules.get("escalation"), "crisis": runtime.rules.get("crisis"),
        "tenant_store": tenants, "org_store": orgs, "org": OrgService(orgs, settings),
        "tenants": TenantService(
            tenants, orgs, members, roles, settings, flags, vault, runtime.objects),
        "settings": SettingsService(settings, flags, changer, notices),
        "access": AuthzService(roles, BuiltinRbacEngine({}), PostgresAccessGovernance(base)),
        "role_store": roles,
        "machine_access": MachineAccessService(PostgresMachineAccess(base), roles),
        "health": _Health(database, vault), "inbox": runtime.inbox, "metrics": runtime.metrics,
        "flows": runtime.flow, "alerts": PostgresAlerts(base),
        "draft_moderation": runtime.moderation["outgoing"],
        "subject_policies": SubjectPolicyService(runtime.policy_store, runtime.models),
        "x_records": runtime.x.get("records"),
        "account_connect": AccountConnectService(
            runtime.registry, runtime.store, webhook_address, connected=on_connect(runtime),
            attempts=PostgresConnectAttempts(database)),
    }


class _Health:
    """Ready or not, asked about the first organisation. With none, only the database answers."""

    def __init__(self, database, vault) -> None:
        self._database = database
        self._vault = vault

    async def open_answer(self) -> dict[str, str]:
        try:
            tenants = await self._database.tenant_ids()
        except Exception:  # noqa: BLE001 - the answer is one word, never a reason
            return {"status": HealthState.FAILING.value}
        if not tenants:
            return {"status": HealthState.OK.value}
        ctx = Context(tenant_id=tenants[0], actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="health")
        vault = self._vault if hasattr(self._vault, "health") else None
        return await HealthService(
            health_checks(ctx, {"database": self._database, "vault": vault})).open_answer()


async def keep_watch(config: Mapping, stop, every_s: float = 60.0) -> None:
    """The web process's own round of alerts: a stopped worker cannot run its watch."""
    database, _, runtime = _open_parts(config)
    base = {"database": database}
    parts = {
        "database": database, "alerts": PostgresAlerts(base),
        "notifications": runtime.notifications, "audit": runtime.audit,
        "model_store": PostgresModelStore(base),
    }
    try:
        while not stop.is_set():
            try:
                for tenant in await database.tenant_ids():
                    await watch(Context(
                        tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()),
                        trace_id="watch"), parts)
            except Exception as exc:  # noqa: BLE001 - tried again next round
                logger.warning("The watch could not run: %s.", type(exc).__name__)
            await asyncio.to_thread(stop.wait, every_s)
    finally:
        await database.close()


async def start_logging(config: Mapping):
    """The process's one log handler: masked, one record a line."""
    kind = JsonLogging if config.get("logging", {}).get("format") == "json" else TextLogging
    handler = kind({})
    await handler.install()
    return handler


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
    if not config.get("mail"):
        logger.warning("Off: mail. No mail server is set. متوقف: البريد. لم يُضبط خادم بريد.")
    else:
        mail = SmtpMail({
            **config["mail"], "link_base": str(config["public_url"]), "secrets": vault,
            "users": users,
        })
    modules = tuple(loader.find_modules())
    owner_database = PostgresDatabase(_dsn_config(config, owner=True))
    first = FirstOrganisation(
        owner_database, profiles=frozenset(load_registered(modules)),
        region=str(config.get("organisation", {}).get("residency_region") or ""))

    async def prepared(tenant_id, profile_id) -> None:
        await _install_profile(config, str(tenant_id), profile_id)

    owner_passwords = Pbkdf2Passwords({"database": owner_database})

    async def set_password(user_id, password) -> None:
        await owner_passwords.set_password(user_id, password)

    first.prepared = prepared
    first.set_password = set_password
    return {
        **_screen_parts(
            runtime, database, vault, members, sessions, totp, tokens,
            network_hook(str(config["public_url"]))),
        "first_use": first,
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
        # A bearer key is checked and its use recorded by the store itself.
        "machine": PostgresMachineAccess(base),
        "channel_service": runtime.channels, "channel_store": runtime.connections,
        "channel_links": PostgresChannelLinks(base), "secrets": vault,
        "notifications": runtime.notifications, "conversations": runtime.store,
        "x_accounts": runtime.x.get("accounts"), "x_auth": runtime.x.get("sign_in"),
        "approvals": _WakingApprovals(ApprovalService(
            PostgresApprovalStore(base), PostgresRoleStore(base), None, {}, database=database,
            drafts=runtime.store, revise=runtime.directory._revise,
            limit=runtime.directory._limit, length=runtime.directory._length),
            runtime.worker.wake),
        "kill_switch": KillSwitchService(PostgresKillSwitch(base), database),
        "host": runtime.host,
        "effects": runtime.effects, "effect_journal": PostgresEffectJournal(base),
        "flow_store": runtime.flows, "agent_records": PostgresAgentRecords(base),
        "agent_reasons": REASONS,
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
    if command == "restore-forgets":
        await _restore_forgets(config, show)
        return
    await check_schema(config)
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
    elif command == "purge-organisation":
        await _purge(config, args, show, vault, runtime)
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
        elif command == "set-web-risk-key":
            await _set_web_risk_key(secret, show, runtime, ctx)
        elif command == "web-risk-off":
            await _web_risk_off(show, runtime, ctx)
        elif command == "add-bot":
            await _add_bot(args, secret, show, vault, runtime, ctx)
        elif command == "add-x-app":
            await _add_x_app(config, args, secret, show, vault, runtime, ctx)
        elif command == "add-account":
            await _add_account(config, args, ask, secret, show, vault, runtime, ctx)
        elif command == "evaluate":
            await _evaluate(args, show, runtime, ctx)


async def _evaluate(args, show, runtime, ctx: Context) -> None:
    """Measure the answers with the organisation's model and documents. Nothing is sent."""
    agent = runtime.drafting.agent
    if agent is None:
        raise ConfigError(_say(
            "The agent is not built here: add a model first.", "الوكيل غير مبني: أضف نموذجا أولا."))
    cases = CASES
    if args.get("questions"):
        try:
            text = Path(args["questions"]).read_text("utf-8-sig")
        except (OSError, UnicodeError):
            raise ConfigError(_say(
                "The questions file cannot be read.", "تعذرت قراءة ملف الأسئلة.")) from None
        cases = (*cases_from(text), *cases)
    calls, usage = estimate(len(cases))
    gateway = await runtime.models.gateway(ctx)
    route = await gateway.resolve_route(ctx, ModelRole.DRAFTING, ctx.workspace_id)
    cost = await gateway.price(ctx, route.primary, usage)
    money = _say("price not known", "السعر غير معروف") if cost is None else f"{cost / 1_000_000:.2f}"
    show(_say(
        f"{len(cases)} cases, about {calls} model calls, {usage.input_tokens} tokens in and "
        f"{usage.output_tokens} out. Estimated cost: {money}.",
        f"{len(cases)} حالة، نحو {calls} استدعاء للنموذج، {usage.input_tokens} رمزا داخلا و"
        f"{usage.output_tokens} خارجا. الكلفة التقديرية: {money}."))
    if args.get("yes") != "yes":
        show(_say(
            "Nothing was run. Add --yes yes to run it.", "لم يشغل شيء. أضف ‎--yes yes للتشغيل."))
        return
    accounts = await runtime.store.accounts(ctx, None, None)
    if not accounts:
        show(_say(
            "No account is connected: every answer will ask for a person.",
            "لا حساب موصول: كل رد سيطلب شخصا."))
    ctx = replace(ctx, permissions=ctx.permissions | {"moderation.view"})
    account = accounts[0].id if accounts else None
    found = await run_cases(TryAnswer(agent), ctx, cases, account)
    for case, tried, passed in found:
        show(f"{'PASS' if passed else 'FAIL'}  {case.name} [{case.language}] {case.message}")
        if not passed:
            show(f"      {tried.text or tried.failed}")
            if tried.needs_person:
                show(f"      {tried.needs_person}")
    total = sum(1 for _, _, passed in found if passed)
    show(_say(f"{total} of {len(found)} passed.", f"نجح {total} من {len(found)}."))


async def _purge(config, args, show, vault, runtime) -> None:
    """Remove a due organisation for good, on the owner's connection.

    The running worker never does this. The database refuses one that is not
    due or is under a legal hold, before anything is removed. Run it again when
    it stops part way.
    """
    try:
        tenant = TenantId(UUID(_given(args, "organisation")))
    except ValueError:
        raise ConfigError(_say(
            "--organisation is the organisation's id.", "‏--organisation هو معرّف الجهة.")) from None
    owner = PostgresDatabase(_dsn_config(config, owner=True))
    try:
        service = TenantService(
            PostgresTenantStore({"database": owner}), None, None, None, None, None,
            secrets=vault, objects=runtime.objects)
        await service.purge_due(
            Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="operator"))
    finally:
        await owner.close()
    show(_say("The organisation is removed.", "أُزيلت الجهة."))


async def _restore_forgets(config, show) -> None:
    """Erase again, in a restored database, what the forget ledger lists.

    The restored database is closed to the app's role, so this connects as the
    owner. ``KAZSOCIAL_DATABASE__NAME`` names it, as the restore script does.
    """
    named = os.environ.get("KAZSOCIAL_DATABASE__NAME")
    if named:
        config = {**config, "database": {**config.get("database", {}), "name": named}}
    modules = tuple(loader.find_modules())
    registries = registries_at_start(modules)
    owner = PostgresDatabase(_dsn_config(config, owner=True))
    try:
        vault = BuiltinVault({
            "database": owner,
            "master_key_path": config.get("secrets", {}).get("master_key_file")})
        runtime = build_runtime(_runtime_needs(config, owner, modules, registries, vault))
        forget = runtime.privacy.get("forget")
        if forget is None:
            raise ConfigError(_say(
                "secrets.master_key_file is needed to erase again.",
                "يلزم secrets.master_key_file لإعادة المحو."))
        for tenant in await owner.tenant_ids():
            ctx = Context(
                tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="restore")
            after = await forget.converge(ctx)
            while after:
                after = await forget.converge(ctx, after=after)
    finally:
        await owner.close()
    show(_say("What was forgotten is erased again.", "أُعيد محو ما نُسي."))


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


async def _install_profile(config, tenant: str, profile_id: str) -> None:
    """The organisation's rules, after the row exists. The same step as first-org."""
    modules = tuple(loader.find_modules())
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    if profile_id not in profiles:
        raise ConfigError(_say(
            f"Profiles: {', '.join(sorted(profiles))}.",
            f"الملفات: {', '.join(sorted(profiles))}."))
    region = config.get("organisation", {}).get("residency_region")
    supplied = {"privacy.residency.region": region} if region else None
    statements: list[str] = []
    apply_profile(
        profiles[profile_id], profiles, modules, registries, tenant, statements.append,
        supplied=supplied)
    if statements:
        await PostgresMigrator(_dsn_config(config, owner=True)).execute(statements[0])


async def print_setup_code(config) -> None:
    """Print the first-use code once, when no organisation exists. Not to the log."""
    owner = PostgresDatabase(_dsn_config(config, owner=True))
    try:
        try:
            code = await FirstOrganisation(owner).issue()
        except Exception as exc:
            raise ConfigError(_say(
                f"The first-use code could not be prepared ({type(exc).__name__}).",
                f"تعذر تجهيز رمز الاستخدام الأول ({type(exc).__name__}).")) from None
    finally:
        await owner.close()
    if not code:
        return
    # The terminal only. A log line would keep the code.
    sys.stdout.write(_say(
        "First-use code, shown once. Open /sign-up and type it:",
        "رمز الاستخدام الأول، يظهر مرة واحدة. افتح /sign-up واكتبه:") + "\n")
    sys.stdout.write(code + "\n")
    sys.stdout.flush()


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
        try:
            tenant = await FirstOrganisation(owner_database).create_operator(TenantRequest(
                name=name, kind=kind, owner_email=email, name_ar=args.get("name-ar", ""),
                default_locale=locale))
        except PolicyRefused:
            raise ConfigError(_say(
                "An organisation is already there.", "توجد جهة من قبل.")) from None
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


async def _set_web_risk_key(secret, show, runtime, ctx) -> None:
    """Turn Web Risk on, or replace its key."""
    service = runtime.moderation["web_risk"]
    ctx = replace(ctx, permissions=ctx.permissions | {"moderation.view", "moderation.manage"})
    state = await service.state(ctx)
    await service.set_key(ctx, secret("Web Risk API key / مفتاح Web Risk: "), state.version)
    show(_say("Web Risk is on.", "‏Web Risk مفعّل."))


async def _web_risk_off(show, runtime, ctx) -> None:
    service = runtime.moderation["web_risk"]
    ctx = replace(ctx, permissions=ctx.permissions | {"moderation.view", "moderation.manage"})
    state = await service.state(ctx)
    if state.version is not None:
        await service.turn_off(ctx, state.version)
    show(_say("Web Risk is off.", "‏Web Risk متوقف."))


async def _add_model(args, secret, show, database, vault, ctx) -> None:
    kind, name, model = _given(args, "type"), _given(args, "name"), _given(args, "model")
    if kind not in _PROVIDERS:
        raise ConfigError(_say(f"--type is one of {', '.join(_PROVIDERS)}.",
                               f"‏--type أحد {', '.join(_PROVIDERS)}."))
    local = args.get("local", "no") == "yes"
    key = None
    # A local server may take no key.
    if not local or args.get("secret-file"):
        key = secret("API key / المفتاح: ")
    store = PostgresModelStore({"database": database})
    admin = ModelAdminService(store, vault)
    ctx = replace(ctx, permissions=ctx.permissions | {"model.manage"})
    provider = await admin.add_provider(
        ctx, f"model.provider.{kind}", name,
        kind=ProviderKind.SELF_HOSTED if local else ProviderKind.HOSTED,
        base_url=args.get("url") or None, region=args.get("region") or None, key=key)
    wanted = [(role, model) for role in _FIRST_ROLES]
    if args.get("embedding-model"):
        wanted.append((ModelRole.EMBEDDINGS, args["embedding-model"]))
    taken = {route.role for route in await store.routes(ctx, None) if route.workspace_id is None}
    for role, chosen in wanted:
        if role in taken:
            show(_say(f"{role.value} already has a model.", f"للدور {role.value} نموذج من قبل."))
            continue
        await admin.set_route(ctx, role, ModelTarget(provider, chosen))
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


async def _add_x_app(config, args, secret, show, vault, runtime, ctx) -> None:
    """The organisation's own X developer app, which signing in with X goes through."""
    from kazsocial.modules.networks.x.ports import XApiPlan, XAppId, XAppKind, XAppRecord, XSecretRef

    name, client = _given(args, "name"), _given(args, "client-id")
    plans = [str(plan) for plan in XApiPlan if plan is not XApiPlan.UNKNOWN]
    plan = _given(args, "plan")
    if plan not in plans:
        raise ConfigError(_say(f"--plan is one of: {', '.join(plans)}.",
                               f"‏--plan إحدى: {', '.join(plans)}."))
    service = runtime.x.get("accounts")
    if service is None:
        raise ConfigError(_say("X is off: see the start-up lines.", "إكس متوقف: انظر سطور البدء."))
    callback = f"{str(config.get('public_url', '')).rstrip('/')}/v1/x-accounts/callback"
    await _turn_on(config, "networks.x", ctx)
    app_id = XAppId(new_id())
    held = await vault.put(
        ctx, f"x.app.{app_id}", SecretValue(secret("OAuth 2.0 client secret / سر العميل: ")),
        purpose="x.app.client_secret")
    await service.register_own_app(ctx, XAppRecord(
        id=app_id, kind=XAppKind.OWN, name=name, client_id=client, plan=XApiPlan(plan),
        client_secret_ref=XSecretRef(held.uri()), callback_urls=(callback,)))
    show(_say(f"X app recorded. Its id: {app_id}", f"سُجل تطبيق إكس. معرّفه: {app_id}"))
    show(_say("Add this callback address to the app at X, then sign in from the accounts page:",
              "أضف عنوان العودة هذا إلى التطبيق لدى إكس ثم سجّل الدخول من صفحة الحسابات:"))
    show(callback)


async def _x_rules(args, show, runtime, ctx) -> None:
    """The first rules of an X account that signed in on the accounts page."""
    wanted = _given(args, "handle").lstrip("@").casefold()
    accounts = await runtime.store.accounts(ctx, None, NetworkId("x.network"))
    account = next((
        item for item in accounts
        if item.status is AccountStatus.CONNECTED and item.handle.lstrip("@").casefold() == wanted
    ), None)
    if account is None:
        raise ConfigError(_say(
            "No such X account is connected. Run add-x-app, sign in on the accounts page, "
            "then run this again.",
            "لا حساب إكس مربوط بهذا الاسم. شغّل add-x-app ثم سجّل الدخول من صفحة الحسابات "
            "ثم أعد هذا الأمر."))
    await ask_first(ctx, runtime.rules["approvals"], runtime.flow, account)
    show(_say("A reply to a mention or a private message now waits for your approval.",
              "الرد على إشارة أو رسالة خاصة ينتظر الآن موافقتك."))


async def _add_account(config, args, ask, secret, show, vault, runtime, ctx) -> None:
    network = _given(args, "network")
    public = str(config.get("public_url", "")).rstrip("/")
    if network == "x":
        await _x_rules(args, show, runtime, ctx)
        return
    if network not in ("instagram", "messenger", "whatsapp"):
        raise ConfigError(_say("--network is instagram, messenger, whatsapp or x.",
                               "‏--network هو instagram أو messenger أو whatsapp أو x."))
    await _turn_on(config, f"networks.{network}", ctx)
    if network in ("instagram", "messenger"):
        adapter = runtime.registry.network(f"{network}.network")
        start = await adapter.start_connect(ctx, ctx.workspace_id, f"{public}/")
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
    show(address_of(network_hook(public), key))
    await ask_first(ctx, runtime.rules["approvals"], runtime.flow, account)
    show(_say("A reply to a private message now waits for your approval.",
              "صار الرد على الرسالة الخاصة ينتظر موافقتك."))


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
