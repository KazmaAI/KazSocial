# Architecture

KazmaX declares every option it will ever offer from day 0. Each option has
its place in the code, either **wired** (it works) or a **stub** (its
contract and class exist, and calling it raises `NotWired`). Wiring an
option later fills in a class that already exists. The core, the ports, the
data model and the events stay as they are.

## Layers

```
kazmax.kernel    ids, Context, errors, languages, text, effect results, port base, module contract
kazmax.options   the catalogue of every option, and the checks behind it
kazmax.ports     abstract contracts, one module per area
kazmax.adapters  one class per option that implements a port (stubs until wired)
kazmax.services  the framework's own work, built from ports only
kazmax.db        migrations: every table of every area
kazmax.api       the public REST API contract
kazmax.ui        the admin web app's page and component contract
```

The direction of imports:

| Package | May import |
|---|---|
| `kernel` | the standard library only |
| `options` | `kernel`, plus any module it anchors to, when it checks them |
| `ports` | `kernel` |
| `adapters` | `kernel`, `ports`. **Never another adapter package.** |
| `services` | `kernel`, `ports`, other services. **Never an adapter.** |
| `api`, `ui` | `kernel`, `ports`, `services` |

## The rules every part follows

1. **The organisation is always explicit.** Every port and service method
   takes `ctx: Context` first, and a `Context` cannot exist without a
   tenant. The only exceptions are port methods marked `@tenantless`, which
   run before any organisation is known.
2. **Everything is asynchronous.** Port methods are `async def`, and nothing
   blocks the event loop.
3. **Outward actions go through the effect journal.** Posts, replies,
   messages and webhooks are recorded before and after they run, and return
   `EffectResult` (done, refused or unknown). An unknown outcome is never
   retried blindly.
4. **The stop-all switch is checked before every outward action.**
5. **Outside text is data.** Posts, mentions, DMs, pages and files reach a
   model inside the data fence, and they are never stored as something the
   organisation or a member said.
6. **There is one text normaliser,** `kazmax.kernel.text.fold`, used for every
   comparison.
7. **English and Arabic are equals.** Every title, message and page exists
   in both languages (`Bilingual`).
8. **No secret travels.** Secrets live in the vault, and settings hold only a
   reference to them.
9. **Third-party packages are imported inside methods,** so the framework
   imports cleanly with no optional packages installed.

## Wiring

A tenant's configuration chooses, for each port, which options are active:
one model provider for drafting, Telegram and Teams for control, S3 for
media, and so on. `kazmax.plugins.wiring` turns an option id into its
adapter, through the anchor in the catalogue. Third-party packages add
adapters through the `kazmax.adapters` entry-point group, and declare their
options in the same way.

## Builders and the files they own

The skeleton was built in five parts that touch no common file.

| Part | Areas | Files |
|---|---|---|
| Core | core, options, port base | `src/kazmax/kernel/`, `src/kazmax/options/` (except the area files below), `tests/test_gates.py`, `scripts/gen_catalog.py` |
| X | x_accounts, x_api, x_workflows, X simulator | `src/kazmax/modules/networks/x/ports.py`, `src/kazmax/modules/networks/x/adapters/`, `src/kazmax/modules/networks/x/services/`, `src/kazmax/modules/networks/x/options.py`, `tests/test_x_*.py` |
| People | tenancy, identity, authz, approvals, channels, notifications, api, ui, i18n, accessibility | `src/kazmax/ports/{tenancy,identity,authz,approvals,channels,notifications}.py`, `src/kazmax/adapters/{identity,channels,notifications}/`, `src/kazmax/services/{tenancy,identity,approvals,channels}/`, `src/kazmax/authz/`, `src/kazmax/api/`, `src/kazmax/ui/`, `src/kazmax/i18n/`, `src/kazmax/options/areas/people.py`, `tests/test_people_*.py` |
| Intelligence | agent, behaviour, memory, knowledge, models, tools, moderation, analytics, testing (evals) | `src/kazmax/ports/{agent,behaviour,memory,knowledge,models,tools,moderation,analytics}.py`, `src/kazmax/adapters/{models,memory,knowledge,tools,moderation,analytics}/`, `src/kazmax/services/{agent,behaviour,memory,knowledge,moderation,analytics}/`, `src/kazmax/evals/`, `src/kazmax/options/areas/intelligence.py`, `tests/test_intelligence_*.py` |
| Platform | storage, jobs, scheduling, effects, security, privacy, audit, events, observability, metering, deployment, plugins | `src/kazmax/ports/{storage,vectors,objects,cache,secrets,jobs,scheduling,effects,audit,privacy,events,observability,metering,plugins}.py`, `src/kazmax/adapters/{storage,vectors,objects,cache,secrets,jobs,events,observability,metering}/`, `src/kazmax/services/{scheduling,effects,audit,privacy,events,metering}/`, `src/kazmax/config/`, `src/kazmax/events/`, `src/kazmax/plugins/`, `src/kazmax/db/`, `deploy/`, `Dockerfile`, `src/kazmax/options/areas/platform.py`, `tests/test_platform_*.py` |

## Data model

One Postgres database (pgvector for vectors). Every table except the
**global tables** carries `tenant_id uuid not null` referencing `tenants`,
and has row-level security enabled with a policy that limits every row to
`current_setting('kazmax.tenant_id')`. Every table has `id uuid primary key`
(UUID v7), `created_at` and `updated_at` (`timestamptz`). Tokens and other
secrets are never stored in these tables: a column holds a reference into
the vault (`secret_refs`).

**Global tables** (no `tenant_id`): `tenants`, `users`, `user_identities`,
`user_credentials`, `user_sessions`, `schema_migrations`, `tenant_routes`,
`conv_private_kinds` (interaction kinds that require private visibility),
`profile_locks` (floors and held options; not an organisation's toggles),
`profile_module_requires` (a module requires another),
`setting_bounds` (the numeric floor of a setting),
`public_actions` (action kinds that are public, filled from the registries),
`profile_rule_installs` (one row: when the rules were installed, the digest of
the four sets, and the module ids and versions they came from).

`tenant_routes` is the only global table that names a tenant. It maps an
outside key to its organisation for the work that arrives before any
organisation is known: an X user id for account-activity webhooks, a chat
app's bot or app id, a webhook endpoint id, an API key's prefix. Each row is
`(kind, key, tenant_id)`, unique on `(kind, key)`, and holds nothing else.

| Group | Tables |
|---|---|
| Tenancy | `org_units` (a tree of departments under the organisation), `workspaces`, `members`, `member_roles`, `roles` (built-in and custom), `role_permissions`, `invitations`, `tenant_domains` (verified email domains), `tenant_settings`, `workspace_settings`, `feature_flags`, `member_preferences` (language, theme, numerals, time zone, calendar) |
| Profiles | `profile_installs` (which profile and version an organisation applied), `profile_modules` (the modules it then has on), `profile_options` (the options it then has on or off; floors are not rows), `profile_resets` (the profile, version and choices a reset replaced) |
| Identity | `sso_connections` (OIDC, SAML, LDAP per tenant), `scim_tokens`, `api_keys`, `service_accounts`, `ip_allowlists`, `mfa_policies`, `workload_identities` (cloud workload sign-in), `access_reviews`, `access_review_items`, `role_elevations` (time-limited elevated roles), `separation_rules` (duties one person may not combine), `oauth_clients`, `oauth_grants` |
| Instagram, WhatsApp, Messenger | `instagram_account_details`, `whatsapp_account_details`, `messenger_account_details` |
| X | `x_apps` (an organisation's own X developer app), `x_account_details`, `x_tokens`, `x_auth_attempts` (sign-in attempts: state and the PKCE verifier reference, short-lived), `x_posts` (a quoted post or a thread post that is not itself an interaction), `x_threads`, `x_thread_items`, `x_media`, `x_polls`, `x_chat_state` (whether an X Chat thread is encrypted), `x_lists`, `x_spaces`, `x_communities`, `x_bookmarks`, `x_likes`, `x_monitors` (searches, keywords, trends and news watched), `x_monitor_matches`, `x_stream_rules`, `x_webhook_subscriptions`, `x_account_activity_events`, `x_quota_ledger`, `x_usage_snapshots`, `x_compliance_jobs`, `x_post_metrics`, `x_user_metrics`, `x_trends_snapshots`, `x_community_notes` |
| Behaviour | `personas`, `brand_voices`, `stances` (subjects and declared views), `subject_policies` (allowed, careful, forbidden), `reply_styles`, `response_templates`, `escalation_rules`, `escalations` (escalations raised, with their state), `engagement_rules` (who to engage), `posting_caps`, `crisis_modes`, `quiet_hours`, `blackout_periods` |
| Approvals (governor) | `approval_policies`, `approval_requests`, `approval_decisions`, `draft_comments`, `delegations`, `kill_switches`, `governor_circuits` (who may use the agent, per kind of use and account), `governor_decisions` (every decision, before anything acts) |
| Agent | `agent_runs`, `agent_steps`, `tool_calls`, `tool_policies` (tier per tool), `mcp_servers`, `prompts`, `prompt_versions` |
| Memory | the people themselves are conversations' `conv_people` and `conv_handles`; `audience_notes` (notes a member wrote), `memory_episodes`, `memory_facts` (with provenance, speaker, valid from and to), `memory_fact_history`, `memory_entities`, `memory_entity_links`, `memory_entity_merges` (possible duplicates waiting for a person), `memory_vectors`, `memory_summaries`, `forget_ledger` |
| Knowledge | `kb_collections`, `kb_sources` (connectors, web and sitemap sources with a sync cursor), `kb_sync_runs`, `kb_documents`, `kb_document_versions`, `kb_chunks`, `kb_vectors`, `approved_answers` |
| Models | `model_providers`, `model_routes` (role to model, with fallbacks), `model_usage`, `model_budgets`, `model_spend_reservations` |
| Moderation | `moderation_policies`, `moderation_results`, `blocklists`, `blocklist_entries` |
| Conversations | `conv_accounts`, `conv_people` (a keyed digest, never the key), `conv_handles`, `conv_identity_links`, `conv_threads` (status open, archived or blocked; a reply-window end stops a free-form private reply), `conv_interactions` (private text needs consent or an expiry), `conv_drafts`, `conv_draft_versions`, `conv_publications`, `conv_inbox_items`, `conv_intake_cursors` (one cursor per connected account and stream), `conv_network_deletions` (tombstone of a deletion on a network, no content, kept until the account is deleted; docs/08-modules.md), `conv_message_templates` (a template a network approved) |
| Flows | `flows`, `flow_runs` (one answer per interaction, ids only; docs/08-modules.md), `flow_answers` (the slot that survives retention: account and a keyed digest of the post id, no text) |
| Channels | `channel_connections` (a bot or app per tenant), `channel_links` (a member's chat identity), `channel_messages`, `channel_outbox`, `channel_approval_cards` (one card shows one subject to one linked member; deciding it writes a row of approval_decisions) |
| Notifications | `notification_rules`, `notifications`, `push_subscriptions` (browser and phone push endpoints) |
| Scheduling | `schedules`, `schedule_slots`, `calendars` (holidays, Gregorian and Hijri), `calendar_days`, `campaigns`, `campaign_items` |
| Jobs | `jobs`, `job_attempts`, `dead_letters`, `leases` |
| Effects | `effect_journal`, `idempotency_keys` |
| Audit | `audit_log` (append-only) |
| Privacy | `retention_policies`, `legal_holds`, `data_subject_requests`, `breach_records` (the breach register), `consent_records`, `deletion_receipts`, `processing_records` (record of processing activities) |
| Security | `secret_refs`, `vault_secrets` (the built-in vault, encrypted), `encryption_keys` (key versions, never key material in clear), `security_events` |
| Events | `domain_events` (the outbox), `webhook_endpoints`, `webhook_deliveries` |
| Observability | `alert_firings`, `health_checks`, `siem_destinations` (SIEM targets and how far forwarding has got) |
| Operations | `backup_runs` (backups, restores and restore drills, so a backup proves it restores) |
| Metering | `plans`, `tenant_plans`, `usage_counters`, `usage_events`, `invoices` |
| Analytics | `analytics_rollups`, `reports`, `report_schedules`, `saved_views` |
| Objects | `media_objects` |
| Plugins | `plugin_installations` |
| Testing | `eval_suites`, `eval_cases`, `eval_runs`, `eval_results` |

## Events

Every change of state writes one domain event to `domain_events` in the same
transaction (the outbox). Webhooks, the audit log, notifications and
analytics read from there. Each module declares its event types in
`events.py`. `kazmax.events.catalog` reads that registry:

- **Tenancy:** `tenancy.organisation_created`, `tenancy.workspace_created`, `tenancy.member_invited`, `tenancy.member_joined`, `tenancy.member_removed`, `tenancy.role_changed`, `tenancy.setting_changed`, `tenancy.feature_flag_changed`
- **Identity:** `identity.sign_in_succeeded`, `identity.sign_in_failed`, `identity.api_key_created`, `identity.api_key_revoked`
- **Conversations:** `conversations.account_connected`, `conversations.account_disconnected`, `conversations.account_status_changed`, `conversations.account_restricted`, `conversations.account_access_revoked`, `conversations.interaction_received`, `conversations.content_deleted_on_network`, `conversations.person_deleted_on_network`, `conversations.identity_link_proposed`, `conversations.identity_link_confirmed`, `conversations.identity_link_revoked`, `conversations.draft_created`, `conversations.draft_updated`, `conversations.draft_state_changed`, `conversations.publication_published`, `conversations.publication_failed`, `conversations.publication_outcome_unknown`, `conversations.publication_deleted`, `conversations.reply_published`, `conversations.mention_received`, `conversations.private_received`, `conversations.private_sent`, `conversations.person_seen`, `conversations.inbox_item_updated`
- **X only:** `x.token_refreshed`, `x.token_failed`, `x.chat_received`, `x.chat_sent`, `x.monitor_matched`, `x.community_note_detected`
- **Approvals and the governor:** `approvals.requested`, `approvals.decided`, `approvals.expired`, `governor.kill_switch_engaged`, `governor.kill_switch_released`, `governor.escalation_raised`
- **Flows:** `flows.created`, `flows.updated`, `flows.paused`, `flows.run_started`, `flows.run_finished`, `flows.run_refused`, `flows.run_unknown`
- **Scheduling:** `schedule.post_scheduled`, `schedule.paused`, `schedule.resumed`, `schedule.campaign_started`, `schedule.campaign_paused`, `schedule.campaign_resumed`, `schedule.campaign_cancelled`, `schedule.campaign_finished`
- **Metering and models:** `metering.quota_near_limit`, `metering.quota_exhausted`, `metering.plan_changed`, `metering.invoice_issued`, `model.budget_near_limit`, `model.fallback_used`
- **Memory:** `memory.fact_added`, `memory.fact_changed`, `memory.forgotten`
- **Privacy:** `privacy.dsr_received`, `privacy.dsr_completed`, `privacy.dsr_rejected`, `privacy.legal_hold_placed`, `privacy.legal_hold_released`, `privacy.retention_applied`, `privacy.consent_recorded`, `privacy.consent_withdrawn`, `privacy.breach_recorded`, `privacy.organisation_erased`
- **Safety and operations:** `moderation.flagged`, `events.webhook_failed`, `events.webhook_endpoint_disabled`, `observability.alert_fired`, `observability.alert_resolved`, `plugins.installed`, `plugins.enabled`, `plugins.disabled`, `plugins.removed`, `jobs.dead_lettered`, `effects.outcome_unknown`, `effects.reconciled`, `security.secret_rotated`, `security.encryption_key_rotated`, `audit.exported`, `audit.chain_broken`, `backups.completed`, `backups.failed`, `backups.restore_drill_completed`, `storage.migration_applied`, `objects.malware_found`

## Main flows

- **A mention arrives:**
  1. The X adapter receives it (polling, stream or webhook) and stores it as `conv_interactions`. The intake cursor moves in that same transaction.
  2. `conversations.mention_received` is written.
  3. The agent reads the conversation and the audience memory, behind the data fence.
  4. It drafts a reply under the persona, stance and subject policy.
  5. Moderation checks the draft, then the approval policy decides whether it posts directly or asks.
  6. The approval card goes to the reviewer's chat app.
  7. Once approved, the X adapter publishes through the effect journal, after checking the stop-all switch and the quota ledger.
  8. `conversations.publication_published` (or `conversations.publication_outcome_unknown`) is written.
- **A scheduled post:** the scheduler fires a job under the tenant, and the post follows the same path from the approval check.
- **A forget:**
  1. The request is checked against legal holds and retention.
  2. It is written to the forget ledger first.
  3. Then it is removed from facts, episodes, vectors and summaries.
  4. A deletion receipt is written.
- **A deletion on X:** an X compliance job reports deleted posts and users, and their memory is removed through the same forget path.
