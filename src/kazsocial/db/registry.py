"""The register of every table: its group, its data class and whether it holds personal data.

One answer to "what is this table?". Retention, legal holds, data subject requests and
offboarding read it to reach every table that holds a data class, and
``tests/test_platform_schema.py`` holds it to the migrations: a table in one and not the other
fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from kazsocial.modules.privacy.ports import DataClass as D

#: The tenant that owns install-wide rows (platform alerts, health checks, backup records, the plan
#: catalogue, install-level secrets). It is a real tenant, so row security applies to it as well.
PLATFORM_TENANT_ID = UUID("00000000-0000-7000-8000-000000000001")


@dataclass(frozen=True, slots=True)
class TableInfo:
    """What one table is."""

    group: str
    data_class: D
    #: It holds data about natural persons (members, the audience, users).
    personal: bool
    #: It carries tenant_id with row security; ``False`` for the global tables.
    tenant_scoped: bool = True


def _t(group: str, data_class: D, personal: bool = False) -> TableInfo:
    return TableInfo(group, data_class, personal)


def _g(group: str, data_class: D, personal: bool = False) -> TableInfo:
    return TableInfo(group, data_class, personal, tenant_scoped=False)


#: Every table the migrations create.
TABLES: dict[str, TableInfo] = {
    "tenants": _g("tenancy", D.ORGANISATION),
    "users": _g("identity", D.MEMBERS, True),
    "user_identities": _g("identity", D.CREDENTIALS, True),
    "user_credentials": _g("identity", D.CREDENTIALS, True),
    "user_sessions": _g("identity", D.SESSIONS, True),
    "schema_migrations": _g("storage", D.SYSTEM),
    "tenant_routes": _t("storage", D.SYSTEM),
    "encryption_keys": _t("security", D.SECURITY),
    "secret_refs": _t("security", D.SECURITY),
    "vault_secrets": _t("security", D.SECURITY),
    "security_events": _t("security", D.SECURITY, True),
    "org_units": _t("tenancy", D.ORGANISATION),
    "workspaces": _t("tenancy", D.ORGANISATION),
    "roles": _t("tenancy", D.ORGANISATION),
    "role_permissions": _t("tenancy", D.ORGANISATION),
    "members": _t("tenancy", D.MEMBERS, True),
    "member_roles": _t("tenancy", D.MEMBERS),
    "invitations": _t("tenancy", D.MEMBERS, True),
    "tenant_domains": _t("tenancy", D.ORGANISATION),
    "tenant_settings": _t("tenancy", D.ORGANISATION),
    "workspace_settings": _t("tenancy", D.ORGANISATION),
    "feature_flags": _t("tenancy", D.ORGANISATION),
    "profile_installs": _t("profiles", D.ORGANISATION),
    "profile_modules": _t("profiles", D.ORGANISATION),
    "profile_options": _t("profiles", D.ORGANISATION),
    "profile_locks": _g("profiles", D.SYSTEM),
    "profile_module_requires": _g("profiles", D.SYSTEM),
    "profile_module_catalog": _g("profiles", D.SYSTEM),
    "setting_bounds": _g("profiles", D.SYSTEM),
    "profile_resets": _t("profiles", D.ORGANISATION),
    "public_actions": _g("profiles", D.SYSTEM),
    "profile_rule_installs": _g("profiles", D.SYSTEM),
    "member_preferences": _t("tenancy", D.MEMBERS, True),
    "service_accounts": _t("identity", D.CREDENTIALS),
    "workload_identities": _t("identity", D.CREDENTIALS),
    "sso_connections": _t("identity", D.CREDENTIALS),
    "scim_tokens": _t("identity", D.CREDENTIALS),
    "api_keys": _t("identity", D.CREDENTIALS),
    "access_reviews": _t("identity", D.ORGANISATION),
    "access_review_items": _t("identity", D.ORGANISATION),
    "role_elevations": _t("identity", D.MEMBERS),
    "separation_rules": _t("identity", D.ORGANISATION),
    "ip_allowlists": _t("identity", D.ORGANISATION),
    "mfa_policies": _t("identity", D.ORGANISATION),
    "oauth_clients": _t("identity", D.CREDENTIALS),
    "oauth_grants": _t("identity", D.CREDENTIALS),
    "media_objects": _t("objects", D.MEDIA),
    "effect_journal": _t("effects", D.EFFECTS),
    "idempotency_keys": _t("effects", D.EFFECTS),
    "jobs": _t("jobs", D.JOBS),
    "job_attempts": _t("jobs", D.JOBS),
    "runtime_jobs": _t("jobs", D.JOBS),
    "dead_letters": _t("jobs", D.JOBS),
    "leases": _t("jobs", D.JOBS),
    "domain_events": _t("events", D.EVENTS),
    "webhook_endpoints": _t("events", D.EVENTS),
    "webhook_deliveries": _t("events", D.EVENTS),
    "audit_log": _t("audit", D.AUDIT, True),
    "siem_destinations": _t("observability", D.AUDIT),
    "x_apps": _t("x", D.CONNECTED_ACCOUNTS),
    "x_account_details": _t("x", D.CONNECTED_ACCOUNTS),
    "x_tokens": _t("x", D.CREDENTIALS),
    "x_auth_attempts": _t("x", D.CREDENTIALS),
    "x_monitors": _t("x", D.CONNECTED_ACCOUNTS),
    "x_stream_rules": _t("x", D.CONNECTED_ACCOUNTS),
    "x_webhook_subscriptions": _t("x", D.CONNECTED_ACCOUNTS),
    "x_quota_entries": _t("x", D.NETWORK_METRICS),
    "x_quota_ledger": _t("x", D.NETWORK_METRICS),
    "x_quota_policies": _t("x", D.NETWORK_METRICS),
    "x_quota_reads": _t("x", D.NETWORK_METRICS),
    "x_usage_snapshots": _t("x", D.NETWORK_METRICS),
    "x_compliance_jobs": _t("x", D.PRIVACY_RECORDS),
    "calendars": _t("jobs", D.SCHEDULING),
    "calendar_days": _t("jobs", D.SCHEDULING),
    "personas": _t("behaviour", D.BEHAVIOUR),
    "brand_voices": _t("behaviour", D.BEHAVIOUR),
    "stances": _t("behaviour", D.BEHAVIOUR),
    "subject_policies": _t("governor", D.BEHAVIOUR),
    "reply_styles": _t("behaviour", D.BEHAVIOUR),
    "response_templates": _t("behaviour", D.BEHAVIOUR),
    "behaviour_occasions": _t("behaviour", D.BEHAVIOUR),
    "behaviour_versions": _t("behaviour", D.BEHAVIOUR),
    "escalation_rules": _t("governor", D.BEHAVIOUR),
    "escalations": _t("governor", D.BEHAVIOUR, True),
    "engagement_rules": _t("governor", D.BEHAVIOUR),
    "posting_caps": _t("governor", D.BEHAVIOUR),
    "crisis_modes": _t("governor", D.BEHAVIOUR),
    "quiet_hours": _t("governor", D.BEHAVIOUR),
    "blackout_periods": _t("governor", D.BEHAVIOUR),
    "model_providers": _t("models", D.MODEL_USAGE),
    "model_routes": _t("models", D.MODEL_USAGE),
    "prompts": _t("agent", D.PROMPTS),
    "prompt_versions": _t("agent", D.PROMPTS),
    "tool_policies": _t("governor", D.PROMPTS),
    "mcp_servers": _t("agent", D.PROMPTS),
    "agent_runs": _t("agent", D.AGENT_TRACES),
    "agent_steps": _t("agent", D.AGENT_TRACES),
    "tool_calls": _t("agent", D.AGENT_TRACES, True),
    "model_usage": _t("models", D.MODEL_USAGE),
    "model_budgets": _t("models", D.MODEL_USAGE),
    "model_spend_reservations": _t("models", D.MODEL_USAGE),
    "x_posts": _t("x", D.NETWORK_CONTENT, True),
    "x_threads": _t("x", D.DRAFTS),
    "x_thread_items": _t("x", D.DRAFTS),
    "x_media": _t("x", D.MEDIA),
    "x_polls": _t("x", D.DRAFTS),
    "x_chat_state": _t("x", D.PRIVATE_MESSAGES),
    "x_lists": _t("x", D.NETWORK_CONTENT),
    "x_spaces": _t("x", D.NETWORK_CONTENT),
    "x_communities": _t("x", D.NETWORK_CONTENT),
    "x_bookmarks": _t("x", D.NETWORK_CONTENT),
    "x_likes": _t("x", D.NETWORK_CONTENT, True),
    "x_account_activity_events": _t("x", D.NETWORK_CONTENT, True),
    "x_post_metrics": _t("x", D.NETWORK_METRICS),
    "x_user_metrics": _t("x", D.NETWORK_METRICS, True),
    "x_trends_snapshots": _t("x", D.NETWORK_CONTENT),
    "x_community_notes": _t("x", D.NETWORK_CONTENT),
    "x_monitor_matches": _t("x", D.NETWORK_CONTENT),
    # The conversations module (docs/08-modules.md).
    "conv_accounts": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_people": _t("conversations", D.AUDIENCE_MEMORY, True),
    "conv_handles": _t("conversations", D.AUDIENCE_MEMORY, True),
    "conv_identity_links": _t("conversations", D.AUDIENCE_MEMORY, True),
    "conv_threads": _t("conversations", D.NETWORK_CONTENT),
    "conv_interactions": _t("conversations", D.NETWORK_CONTENT, True),
    "conv_drafts": _t("conversations", D.DRAFTS),
    "conv_draft_versions": _t("conversations", D.DRAFTS),
    "conv_publications": _t("conversations", D.PUBLISHED),
    "conv_inbox_items": _t("conversations", D.NETWORK_CONTENT, True),
    "conv_intake_cursors": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_intake_work": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_poll_schedule": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_reply_tokens": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_delivery_reports": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_opt_out_words": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_opt_out_reports": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_private_kinds": _g("conversations", D.SYSTEM),
    "conv_network_deletions": _t("conversations", D.NETWORK_CONTENT, True),
    "conv_account_holders": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_edit_ids": _t("conversations", D.NETWORK_CONTENT),
    "conv_platform_notes": _t("conversations", D.CONNECTED_ACCOUNTS),
    "conv_message_templates": _t("conversations", D.NETWORK_CONTENT),
    "conv_connect_attempts": _t("conversations", D.CONNECTED_ACCOUNTS),
    "instagram_account_details": _t("instagram", D.CONNECTED_ACCOUNTS),
    "whatsapp_account_details": _t("whatsapp", D.CONNECTED_ACCOUNTS),
    "messenger_account_details": _t("messenger", D.CONNECTED_ACCOUNTS),
    "schedules": _t("scheduling", D.SCHEDULING),
    "schedule_slots": _t("scheduling", D.SCHEDULING),
    "campaigns": _t("scheduling", D.SCHEDULING),
    "campaign_items": _t("scheduling", D.SCHEDULING),
    "approval_policies": _t("governor", D.APPROVALS),
    "approval_policy_steps": _t("governor", D.APPROVALS),
    "approval_policy_changes": _t("governor", D.APPROVALS),
    "approval_step_claims": _t("governor", D.APPROVALS),
    "approval_closure_notices": _t("governor", D.APPROVALS),
    "approval_requests": _t("governor", D.APPROVALS),
    "draft_comments": _t("governor", D.APPROVALS, True),
    "approval_decisions": _t("governor", D.APPROVALS, True),
    "delegations": _t("governor", D.APPROVALS),
    "kill_switches": _t("governor", D.APPROVALS),
    "governor_circuits": _t("governor", D.APPROVALS),
    "governor_decisions": _t("governor", D.APPROVALS, True),
    "audience_notes": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_entities": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_episodes": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_facts": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_fact_history": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_entity_links": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_entity_merges": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_vectors": _t("memory", D.AUDIENCE_MEMORY, True),
    "memory_summaries": _t("memory", D.AUDIENCE_MEMORY, True),
    "forget_ledger": _t("memory", D.FORGET_LEDGER),
    "kb_collections": _t("knowledge", D.KNOWLEDGE),
    "kb_sources": _t("knowledge", D.KNOWLEDGE),
    "kb_sync_runs": _t("knowledge", D.KNOWLEDGE),
    "kb_documents": _t("knowledge", D.KNOWLEDGE),
    "kb_document_versions": _t("knowledge", D.KNOWLEDGE),
    "kb_chunks": _t("knowledge", D.KNOWLEDGE),
    "kb_vectors": _t("knowledge", D.KNOWLEDGE),
    "kb_file_deletions": _t("knowledge", D.KNOWLEDGE),
    "approved_answers": _t("knowledge", D.KNOWLEDGE),
    "moderation_policies": _t("moderation", D.MODERATION),
    "moderation_results": _t("moderation", D.MODERATION),
    "moderation_link_keys": _t("moderation", D.MODERATION),
    "blocklists": _t("moderation", D.MODERATION),
    "blocklist_entries": _t("moderation", D.MODERATION),
    "channel_connections": _t("channels", D.CHAT_MESSAGES),
    "channel_links": _t("channels", D.MEMBERS, True),
    "channel_link_attempts": _t("channels", D.MEMBERS, True),
    "channel_messages": _t("channels", D.CHAT_MESSAGES, True),
    "channel_outbox": _t("channels", D.CHAT_MESSAGES, True),
    "channel_approval_cards": _t("channels", D.APPROVALS, True),
    "channel_card_cleanups": _t("channels", D.CHAT_MESSAGES),
    "channel_pending_edits": _t("channels", D.APPROVALS, True),
    "channel_streams": _t("channels", D.CHAT_MESSAGES),
    "notification_rules": _t("notifications", D.NOTIFICATIONS),
    "notifications": _t("notifications", D.NOTIFICATIONS, True),
    "notification_preferences": _t("notifications", D.MEMBERS, True),
    "push_subscriptions": _t("notifications", D.MEMBERS, True),
    "retention_policies": _t("privacy", D.PRIVACY_RECORDS),
    "legal_holds": _t("privacy", D.PRIVACY_RECORDS),
    "data_subject_requests": _t("privacy", D.PRIVACY_RECORDS, True),
    "consent_records": _t("privacy", D.PRIVACY_RECORDS, True),
    "deletion_receipts": _t("privacy", D.PRIVACY_RECORDS),
    "processing_records": _t("privacy", D.PRIVACY_RECORDS),
    "breach_records": _t("privacy", D.PRIVACY_RECORDS),
    "alert_firings": _t("observability", D.OBSERVABILITY),
    "health_checks": _t("observability", D.OBSERVABILITY),
    "plans": _t("metering", D.METERING),
    "tenant_plans": _t("metering", D.METERING),
    "usage_counters": _t("metering", D.METERING),
    "usage_events": _t("metering", D.METERING),
    "invoices": _t("metering", D.METERING),
    "analytics_rollups": _t("analytics", D.ANALYTICS),
    "reports": _t("analytics", D.ANALYTICS),
    "report_schedules": _t("analytics", D.ANALYTICS),
    "saved_views": _t("analytics", D.MEMBERS),
    "eval_suites": _t("testing", D.EVALS),
    "eval_cases": _t("testing", D.EVALS),
    "eval_runs": _t("testing", D.EVALS),
    "eval_results": _t("testing", D.EVALS),
    "flows": _t("flows", D.FLOWS, True),
    "flow_runs": _t("flows", D.FLOWS, True),
    "flow_answers": _t("flows", D.FLOWS, True),
    "flow_reconciliations": _t("flows", D.FLOWS),
    "flow_holds": _t("flows", D.FLOWS),
    "plugin_installations": _t("plugins", D.PLUGINS),
    "backup_runs": _t("operations", D.BACKUPS),
}

#: Tables added beyond the data model in docs/06-architecture.md, and why.
ADDED_TABLES: dict[str, str] = {
    "conv_connect_attempts": "A platform sign-in bound to the member and the browser session.",
}

#: Append-heavy tables to partition by month in a later migration; retention then detaches whole
#: partitions instead of deleting rows.
PARTITION_CANDIDATES: tuple[str, ...] = (
    "audit_log", "domain_events", "webhook_deliveries", "usage_events", "model_usage", "security_events",
    "health_checks", "job_attempts", "channel_messages", "x_account_activity_events", "x_post_metrics",
    "x_user_metrics",
)


def global_tables() -> frozenset[str]:
    """Tables with no tenant row security: they carry no tenant_id."""
    return frozenset(name for name, info in TABLES.items() if not info.tenant_scoped)


def tenant_tables() -> frozenset[str]:
    """Tables with tenant_id and row security, enabled and forced."""
    return frozenset(name for name, info in TABLES.items() if info.tenant_scoped)


def personal_tables() -> frozenset[str]:
    """Tables that hold data about natural persons: what subject requests must reach."""
    return frozenset(name for name, info in TABLES.items() if info.personal)


def tables_of(data_class: D) -> frozenset[str]:
    """Tables of one data class: what its retention rule acts on."""
    return frozenset(name for name, info in TABLES.items() if info.data_class is data_class)
