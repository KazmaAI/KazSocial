"""Platform catalogues and options: events, alerts, feature flags, law profiles, holiday presets and the
platform's option declarations.
"""

from __future__ import annotations

import re
from pathlib import Path

from kazsocial.config.flags import FLAGS
from kazsocial.kernel.i18n import Bilingual
from kazsocial.events.catalog import EVENT_TYPES, is_known
from kazsocial.kernel.registry import RegistryKind, registries_at_start
from kazsocial.options.anchors import ID_PATTERN, problems
from kazsocial.options.areas.platform import OPTIONS
from kazsocial.options.registry import all_options
from kazsocial.options.model import Area, Status
from kazsocial.modules.observability.ports import ALERT_CATALOGUE
from kazsocial.modules.privacy.ports import SENSITIVE_CATEGORIES
from kazsocial.modules.privacy.services.law_profiles import PROFILES, VERIFY
from kazsocial.modules.jobs.services.holidays import PRESETS

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "06-architecture.md").read_text(encoding="utf-8")

PREFIX_AREA = {
    "storage": Area.STORAGE, "vector": Area.STORAGE, "objects": Area.STORAGE, "cache": Area.STORAGE,
    "secrets": Area.SECURITY, "security": Area.SECURITY, "jobs": Area.JOBS, "schedule": Area.SCHEDULING,
    "effects": Area.EFFECTS, "privacy": Area.PRIVACY, "audit": Area.AUDIT, "events": Area.EVENTS,
    "observability": Area.OBSERVABILITY, "metering": Area.METERING, "config": Area.DEPLOYMENT,
    "deploy": Area.DEPLOYMENT, "plugins": Area.PLUGINS,
}


def documented_events() -> set[str]:
    section = DOC.split("## Events", 1)[1].split("\n## ", 1)[0]
    return {name for line in section.splitlines() if line.startswith("- **")
            for name in re.findall(r"`([a-z_]+\.[a-z_]+)`", line)}


def missing_events(catalogue: dict[str, Bilingual]) -> list[str]:
    return sorted(documented_events() - set(catalogue))


def test_every_documented_event_is_catalogued() -> None:
    assert len(documented_events()) > 50
    assert missing_events(EVENT_TYPES) == []


def test_event_types_are_dotted_and_bilingual() -> None:
    for name, title in EVENT_TYPES.items():
        assert ID_PATTERN.fullmatch(name), name
        assert isinstance(title, Bilingual), name
    assert is_known("conversations.publication_published") and not is_known("post.vanished")


def test_negative_control_missing_event_is_reported() -> None:
    catalogue = dict(EVENT_TYPES)
    del catalogue["x.chat_received"]
    assert missing_events(catalogue) == ["x.chat_received"]


def test_alerts_and_flags_are_bilingual() -> None:
    assert len(ALERT_CATALOGUE) > 30
    for alert_id, alert in ALERT_CATALOGUE.items():
        assert alert.id == alert_id and ID_PATTERN.fullmatch(alert_id)
        assert isinstance(alert.title, Bilingual) and isinstance(alert.advice, Bilingual)
    for key, flag in FLAGS.items():
        assert flag.key == key and isinstance(flag.title, Bilingual)
    assert "community_notes" not in FLAGS
    assert "x.community_notes" in registries_at_start().ids(RegistryKind.FLAGS)


def test_platform_options_hold() -> None:
    assert problems(all_options()) == []


def test_platform_options_use_platform_prefixes_and_areas() -> None:
    for opt in OPTIONS:
        prefix = opt.id.split(".")[0]
        assert prefix in PREFIX_AREA, opt.id
        assert opt.area is PREFIX_AREA[prefix], opt.id
        assert isinstance(opt.title, Bilingual)


def test_ownership_moved_out_of_the_platform() -> None:
    ids = {opt.id for opt in OPTIONS}
    assert not any(i.startswith(("privacy.x_compliance", "effects.stop_switch")) for i in ids)
    assert not any("x_compliance" in opt.anchor or "StopSwitch" in opt.anchor for opt in OPTIONS)


def test_wired_options_are_few_and_real() -> None:
    wired = {opt.id for opt in all_options() if opt.status is Status.WIRED}
    assert "plugins.wiring" in wired and "events.catalog" in wired
    wired_adapters = sorted(
        opt.id for opt in all_options()
        if opt.status is Status.WIRED and ".adapters." in opt.anchor
    )
    assert wired_adapters == [
        "agent.dialect.model",
        "agent.engine.own",
        "agent.prompts.postgres",
        "agent.records.postgres",
        "analytics.counts.postgres",
        "approvals.kill_switch.postgres",
        "approvals.store.postgres",
        "audit.log.append",
        "audit.log.export",
        "audit.log.head",
        "audit.log.query",
        "audit.log.verify",
        "authz.store.roles",
        "behaviour.occasions.islamic",
        "behaviour.store.postgres",
        "channel.erasure.subjects",
        "channel.links.postgres",
        "channel.outbox.postgres",
        "channel.store.postgres",
        "channel.telegram",
        "conversations.erasure.subjects",
        "conversations.store.postgres",
        "effects.idempotency.postgres",
        "effects.journal.postgres",
        "flows.store.postgres",
        "governor.circuits.postgres",
        "governor.decisions.postgres",
        "governor.erasure.subjects",
        "governor.store.postgres",
        "governor.tool_policies.postgres",
        "identity.mail.smtp",
        "identity.mfa.recovery_codes",
        "identity.mfa.totp",
        "identity.password.pbkdf2",
        "identity.sessions.postgres",
        "identity.store.access_policies",
        "identity.store.machine_access",
        "identity.store.users",
        "identity.tokens.builtin",
        "instagram.network",
        "knowledge.parser.csv",
        "knowledge.parser.docx",
        "knowledge.parser.html",
        "knowledge.parser.json",
        "knowledge.parser.markdown",
        "knowledge.parser.pdf",
        "knowledge.parser.text",
        "knowledge.store.postgres",
        "memory.sensitive_guard.lexicon",
        "memory.sensitive_guard.model",
        "memory.store.postgres",
        "messenger.network",
        "model.language.script",
        "model.provider.anthropic.complete",
        "model.provider.google_gemini.complete",
        "model.provider.google_gemini.embed",
        "model.provider.ollama",
        "model.provider.openai_compatible.complete",
        "model.provider.openai_compatible.embed",
        "model.store.postgres",
        "moderation.bots.heuristic",
        "moderation.erasure.subjects",
        "moderation.injection.heuristic",
        "moderation.links.builtin",
        "moderation.links.google_web_risk",
        "moderation.pii.patterns",
        "moderation.provider.model",
        "moderation.store.postgres",
        "objects.local",
        "objects.scan.clamav",
        "observability.alerts.postgres",
        "observability.logs.json",
        "observability.logs.text",
        "privacy.store.postgres",
        "profiles.settings.change",
        "profiles.settings.read",
        "secrets.envelope.aes_gcm",
        "secrets.kms.local",
        "secrets.vault.builtin",
        "security.http.pinned",
        "security.rate_limit.memory",
        "security.read_url.pinned",
        "security.signing.ed25519",
        "security.signing.hmac_sha256",
        "storage.migrations.postgres",
        "storage.postgres",
        "storage.tenant_routes.postgres",
        "tenancy.hosting.multi_tenant",
        "tenancy.store.members",
        "tenancy.store.org",
        "tenancy.store.settings",
        "tool.escalate",
        "tool.knowledge_search",
        "tool.memory_recall",
        "tool.read",
        "whatsapp.account.connect",
        "whatsapp.account.renew",
        "whatsapp.account.token",
        "whatsapp.disconnect",
        "whatsapp.reconcile",
        "whatsapp.send_private",
        "whatsapp.webhook.challenge",
        "whatsapp.webhook.receive",
        "whatsapp.webhook.verify",
        "x.account.records.postgres",
        "x.api.quota.ledger_postgres",
        "x.api.rate_limit.local",
        "x.api.records.postgres",
        "x.api.webhooks.account_activity",
        "x.auth.app_bearer",
        "x.auth.oauth2_pkce",
        "x.network",
        "x.network.fetch_new",
        "x.sim.fake_x",
    ]


def test_law_profiles_must_be_verified_before_wiring() -> None:
    assert {"gdpr", "sa_pdpl", "ae_pdpl", "kw_dppr", "qa_pdppl", "bh_pdpl", "om_pdpl"} <= set(PROFILES)
    for profile in PROFILES.values():
        assert VERIFY in profile.notes and profile.verified is False
    law_options = [
        opt for opt in all_options() if opt.id.startswith("privacy.law.") and opt.id != "privacy.law.custom"
    ]
    assert law_options and all(VERIFY in opt.notes for opt in law_options)


def test_gulf_presets() -> None:
    assert set(PRESETS) == {"KW", "SA", "AE", "QA", "BH", "OM"}
    assert PRESETS["AE"].weekend == (5, 6)
    assert all(p.weekend == (4, 5) for code, p in PRESETS.items() if code != "AE")


def test_sensitive_categories_are_the_one_list() -> None:
    added = {"disability", "sect", "tribe_or_lineage", "nationality", "gender_identity"}
    assert added <= SENSITIVE_CATEGORIES
    assert {"health", "religion", "politics"} <= SENSITIVE_CATEGORIES
