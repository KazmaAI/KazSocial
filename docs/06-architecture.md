# Architecture

KazSocial is a set of modules on a small kernel. A module owns its contract,
its tables, its options and the ids it registers. Nothing here is wired
yet: a stub raises `NotWired` from
[`kazsocial.kernel.errors`](../src/kazsocial/kernel/errors.py). Wiring fills in a
class that already exists. It does not change the kernel, a port, a table
or an event id.

## Layers

Layer 0 is the kernel, [`kazsocial.kernel`](../src/kazsocial/kernel/). It imports
nothing but itself. A module is a folder under
[`kazsocial.modules`](../src/kazsocial/modules/) with a `module.toml`
([`kazsocial.kernel.manifest`](../src/kazsocial/kernel/manifest.py)). Its id is
its folder path, dotted. `networks/x` is `networks.x`.

| Layer | Modules | What they own |
|---|---|---|
| 1 | storage, backups, security, events, effects, jobs, audit, observability, i18n | the database, vault, outbox, journal, jobs, audit log, health, languages |
| 2 | tenancy, identity, privacy, metering, profiles, plugins | the organisation, sign-in, consent, plans, profiles, plugin installs |
| 3 | conversations | accounts, people, interactions, drafts, publications, the inbox, tombstones |
| 4 | models, knowledge, moderation, memory, governor, behaviour, tools, agent, scheduling | the model, the knowledge, the checks, the memory, the decision, the voice, the tools, the loop, the calendar of posts |
| 5 | flows, analytics, evals | "when this happens, do that", rollups, test suites |
| 6 | networks.x, networks.instagram, networks.whatsapp, networks.messenger, channels | one network, or the staff chat apps |
| 7 | not modules yet | [`kazsocial.api`](../src/kazsocial/api/) and [`kazsocial.ui`](../src/kazsocial/ui/) stay where they are. The web UI stack is not chosen. |

A module imports the kernel and the `ports.py` of modules it requires. It
does not import another module's services or adapters. A lower layer never
depends on a higher one. The checks are
[`kazsocial.kernel.gates`](../src/kazsocial/kernel/gates.py).

[`kazsocial.plugins`](../src/kazsocial/plugins/) is the loader: discovery,
compatibility, signatures and wiring. The installation record is the
plugins module. [`kazsocial.options`](../src/kazsocial/options/) is the catalogue
checker. [`kazsocial.testing`](../src/kazsocial/testing/) holds the conformance
checks for a network and a channel. [`kazsocial.db`](../src/kazsocial/db/) keeps
the legacy migration files, which no longer create tables, and the table
register.

## The kernel

[`kazsocial.kernel.context`](../src/kazsocial/kernel/context.py) is `Context`.
Every port and service method takes it first. A context cannot exist
without a tenant. Methods marked `@tenantless` run before any organisation
is known.

[`kazsocial.kernel.text.fold`](../src/kazsocial/kernel/text.py) is the only text
normaliser. [`kazsocial.kernel.i18n`](../src/kazsocial/kernel/i18n.py) is
`Bilingual`: English and Arabic are both required on a title.
[`kazsocial.kernel.fence`](../src/kazsocial/kernel/fence.py) is the data fence.
Text a person wrote is data. It is not stored as something the organisation
or a member said.

## Registries

[`kazsocial.kernel.registry`](../src/kazsocial/kernel/registry.py) is the lists a
new module extends. A module declares them in its own files: `options.py`,
`events.py`, `permissions.py`, `settings.py`, `api.py`, `ui.py`,
`profiles.py`, `flags.py`, and `kinds.py` for tools, triggers, actions,
networks, floors, held ids and metrics. An id is dotted, starts with a
prefix the module owns, and is declared once. Tables store the id as text.
They do not copy the list.

`kazsocial.events.catalog` is not a closed list. It reads the event registry.

## How a module is found

[`kazsocial.kernel.loader`](../src/kazsocial/kernel/loader.py) finds built-in
modules by walking `module.toml`, and outside modules by the entry-point
group `kazsocial.modules`. An outside package names a folder that holds a
`module.toml`. The entry point's name is the module id.
[`kazsocial.modules.storage.services.migrations`](../src/kazsocial/modules/storage/services/migrations.py)
applies migrations in dependency order: layers 1 and 2, then the legacy
files, then layer 3 and above.

## The rules

1. The organisation is explicit. `ctx: Context` comes first.
2. Everything the ports do is `async`. Nothing blocks the event loop.
3. An outward action goes through the effect journal and returns
   `EffectResult` (done, refused, unknown) from
   [`kazsocial.kernel.effects`](../src/kazsocial/kernel/effects.py). Unknown is
   never retried.
4. The stop-all switch is asked first. It is the governor's
   `KillSwitchPort` in
   [`kazsocial.modules.governor.ports`](../src/kazsocial/modules/governor/ports.py).
5. Outside text stays inside the data fence.
6. One normaliser: `kazsocial.kernel.text.fold`.
7. English and Arabic are equals.
8. A secret stays in the vault. Settings hold a reference
   ([`kazsocial.modules.security`](../src/kazsocial/modules/security/)).
9. A third-party package is imported only inside an adapter method, and
   only by the module that lists that SDK.
10. A floor cannot be loosened by a profile, a setting or an organisation.
    A guard that cannot read its rule refuses the write.

## Effect journal and permits

[`kazsocial.modules.effects.ports`](../src/kazsocial/modules/effects/ports.py)
is the journal (`effect_journal`) and the idempotency keys.
[`kazsocial.modules.effects.services.service`](../src/kazsocial/modules/effects/services/service.py)
is the door: stop switch, then the journal, then the action.
[`kazsocial.modules.effects.permit`](../src/kazsocial/modules/effects/permit.py)
says which kinds need a permit. A network action needs one. An approval
card, a staff alert and a webhook do not.
[`kazsocial.kernel.permit`](../src/kazsocial/kernel/permit.py) is the permit
itself. `Governor.permit` in
[`kazsocial.modules.governor.services.decide`](../src/kazsocial/modules/governor/services/decide.py)
is the only issuer, and it is not wired.

## Governor and approvals

The governor decides before an action. `Governor.decide` writes
`governor_decisions`. Circuits are open, allowlist, closed, or per kind of
use.

An approval request becomes approved only from its decision rows.
[`0004_approval_tally.sql`](../src/kazsocial/modules/governor/migrations/0004_approval_tally.sql)
counts `approve` and `edit_and_approve` for the live text. A direct update
of `approved` or `approvals_count` fails. `required_approvals` 0 is a
policy auto-approval recorded on the request. It does not waive a floor
and it does not set `executed_at`.
`kazsocial_request_permits` in
[`0001_governor.sql`](../src/kazsocial/modules/governor/migrations/0001_governor.sql)
is what `executed_at` requires. A changed subject supersedes the request
(`ApprovalService.supersede_on_change`). A decision is not rewritten.

An approval card is one subject shown to one linked member
(`channel_approval_cards` in
[`kazsocial.modules.channels.migrations`](../src/kazsocial/modules/channels/migrations/0001_channels.sql)).
Accepting it writes `approval_decisions` in the same statement. The card
is accepted once, by the member who may approve, for the version shown.

## Floors and held options

A floor is a rule no profile can turn off. A module declares it in
`kinds.py` as `FLOORS`. A held id is declared and stays off until the owner
of that rule says otherwise (`HELD`). Neither is a `profile_options` row.
The database refuses a floor written as a toggle and a held option turned
on. The same check is in the profile service.

## Profiles and the rule install

A profile is a file `profiles.<id>.toml` in the module that ships it
([`kazsocial.modules.profiles.profiles`](../src/kazsocial/modules/profiles/profiles/)).
The loader and the validator are
[`kazsocial.modules.profiles.services.profiles`](../src/kazsocial/modules/profiles/services/profiles.py).
They do not import the modules a profile names. They check ids through
the registries.

The four shipped profiles are Personal, Company / Small business,
Corporate and Government. Each extends the one before it, except Personal.
Instagram, WhatsApp and Messenger stay off. An outside model stays off.
The options that wait for X stay off.

`install_rules` fills `profile_locks`, `profile_module_requires`,
`setting_bounds`, `public_actions` and `profile_module_catalog` from the
registries and the profiles a module ships. It is not called
from `MigrationRunner.upgrade` yet. That call is the first task of step 9.
Until it has run, a guard fails closed: a missing install row refuses the
write, in English and Arabic.

## Deletions on a network

`conv_network_deletions` is the tombstone. The subject is content or a
person. The kind is deleted, withheld, protected or suspended. The row
holds no content. It stays until the connected account is deleted.
`deleted_on_network_at` is never cleared.

`lifted_at` is set when the network says the person or the content is
available again. Suspended, protected and withheld can be lifted. Deleted
content cannot. A deleted person can, when the account is reactivated.
Old text stays empty. Text from after the lift may be stored. Consent
recorded before the lift does not authorise private text or an account
watch. Clearing `lifted_at` hides it again, and the clears run again.

conversations, memory, flows and networks.x each clear their own rows in
their own trigger. The trigger listens for `update of kind, lifted_at`.
The 24-hour job is `conversations.job.deletion_deadline`. It reads the
tombstone for every network.

## Private text and consent

Private text on `conv_interactions` needs a consent row that is granted
and not withdrawn, for that purpose and that person, or an expiry.
[`0001_conversations.sql`](../src/kazsocial/modules/conversations/migrations/0001_conversations.sql)
and [`0002_rules_cap.sql`](../src/kazsocial/modules/conversations/migrations/0002_rules_cap.sql)
hold the guard. The cap is `conversations.private_text.max_days`, counted
from the earlier of `received_at` and now. `received_at` cannot be in the
future. Withdrawing consent clears the text that cites it and stops an
account watch. A private kind is one of `conv_private_kinds`, and it
requires private visibility.

## Data model

One Postgres database (pgvector for vectors). Every table except the
**global tables** carries `tenant_id uuid not null` referencing `tenants`,
and has row-level security enabled with a policy that limits every row to
`current_setting('kazsocial.tenant_id')`. Every table has `id uuid primary key`
(UUID v7), `created_at` and `updated_at` (`timestamptz`). Tokens and other
secrets are never stored in these tables: a column holds a reference into
the vault (`secret_refs`).

**Global tables** (no `tenant_id`): `tenants`, `users`, `user_identities`,
`user_credentials`, `user_sessions`, `schema_migrations`,
`conv_private_kinds` (interaction kinds that require private visibility),
`profile_locks` (floors and held options; not an organisation's toggles),
`profile_module_requires` (a module requires another),
`profile_module_catalog` (the options, required inputs, networks and profiles of a module),
`setting_bounds` (the numeric floor of a setting, and its declared value type when it has one),
`public_actions` (action kinds that are public, filled from the registries),
`profile_rule_installs` (one row: when the rules were installed, the digest of
the rule sets, and the module ids and versions they came from).

`tenant_routes` is a tenant table: an organisation reads and changes only its
own rows. It maps an outside key to its organisation for the work that arrives
before any organisation is known: an X user id for account-activity webhooks, a chat
app's bot or app id, a webhook endpoint id, an API key's prefix. Each row is
`(kind, key, tenant_id)`, unique on `(kind, key)` across every organisation,
and holds nothing else. Before an organisation is bound the one reader is
`kazsocial_route_tenant`, which runs as the owner and answers one key with the id
of its organisation, only when that organisation is active.
`kazsocial_route_state` also answers for a suspended one, saying so, for what
people withdraw.

**One webhook address serves one organisation and one platform,** with any number
of that organisation's accounts of it. The reason: a delivery then never has to
be divided between organisations that cannot see each other, or between
platforms that read it differently. The cost: two organisations cannot share one
developer app on a platform that allows one address per app.
An address that has served two accounts stores no report that names none.

| Group | Tables |
|---|---|
| Tenancy | `tenant_routes` (outside key to organisation), `org_units` (a tree of departments under the organisation), `workspaces`, `members`, `member_roles`, `roles` (built-in and custom), `role_permissions`, `invitations`, `tenant_domains` (verified email domains), `tenant_settings`, `workspace_settings`, `feature_flags`, `member_preferences` (language, theme, numerals, time zone, calendar) |
| Profiles | `profile_installs` (which profile and version an organisation applied), `profile_modules` (the modules it then has on), `profile_options` (the options it then has on or off; floors are not rows), `profile_resets` (the profile, version and choices a reset replaced) |
| Identity | `sso_connections` (OIDC, SAML, LDAP per tenant), `scim_tokens`, `api_keys`, `service_accounts`, `ip_allowlists`, `mfa_policies`, `workload_identities` (cloud workload sign-in), `access_reviews`, `access_review_items`, `role_elevations` (time-limited elevated roles), `separation_rules` (duties one person may not combine), `oauth_clients`, `oauth_grants` |
| Instagram, WhatsApp, Messenger | `instagram_account_details`, `whatsapp_account_details`, `messenger_account_details` |
| X | `x_apps` (an organisation's own X developer app), `x_account_details`, `x_tokens`, `x_auth_attempts` (sign-in attempts: state and the PKCE verifier reference, short-lived), `x_posts` (a quoted post or a thread post that is not itself an interaction), `x_threads`, `x_thread_items`, `x_media`, `x_polls`, `x_chat_state` (whether an X Chat thread is encrypted), `x_lists`, `x_spaces`, `x_communities`, `x_bookmarks`, `x_likes`, `x_monitors` (searches, keywords, trends and news watched), `x_monitor_matches`, `x_stream_rules`, `x_webhook_subscriptions`, `x_account_activity_events`, `x_quota_entries`, `x_quota_ledger`, `x_quota_policies`, `x_quota_reads`, `x_usage_snapshots`, `x_compliance_jobs`, `x_post_metrics`, `x_user_metrics`, `x_trends_snapshots`, `x_community_notes` |
| Behaviour | `personas`, `brand_voices`, `stances` (subjects and declared views), `subject_policies` (allowed, careful, forbidden), `reply_styles`, `response_templates`, `escalation_rules`, `escalations` (escalations raised, with their state), `engagement_rules` (who to engage), `posting_caps`, `crisis_modes`, `quiet_hours`, `blackout_periods`, `behaviour_occasions` (dates staff confirmed), `behaviour_versions` (every version of a behaviour record, only added to) |
| Approvals (governor) | `approval_policies`, `approval_policy_steps` (who is asked, in order, and the minutes each has), `approval_policy_changes` (who changed a policy and what was saved; ids and minutes, append only), `approval_step_claims` (each step is asked once), `approval_closure_notices` (the asker hears once of a refusal or an expiry), `approval_requests`, `approval_decisions`, `draft_comments`, `delegations`, `kill_switches`, `governor_circuits` (who may use the agent, per kind of use and account), `governor_decisions` (every decision, before anything acts) |
| Agent | `agent_runs`, `agent_steps`, `tool_calls`, `tool_policies` (tier per tool), `mcp_servers`, `prompts`, `prompt_versions` |
| Memory | the people themselves are conversations' `conv_people` and `conv_handles`; `audience_notes` (notes a member wrote), `memory_episodes`, `memory_facts` (with provenance, speaker, valid from and to), `memory_fact_history`, `memory_entities`, `memory_entity_links`, `memory_entity_merges` (possible duplicates waiting for a person), `memory_vectors`, `memory_summaries`, `forget_ledger` |
| Knowledge | `kb_collections`, `kb_sources` (connectors, web and sitemap sources with a sync cursor), `kb_sync_runs`, `kb_documents`, `kb_document_versions`, `kb_chunks`, `kb_vectors`, `approved_answers`, `kb_file_deletions` (files of deleted documents, until the object store has removed them) |
| Models | `model_providers`, `model_routes` (role to model, with fallbacks), `model_usage`, `model_budgets`, `model_spend_reservations` |
| Moderation | `moderation_policies`, `moderation_results`, `blocklists`, `blocklist_entries`, `moderation_link_keys` |
| Conversations | `conv_accounts`, `conv_account_holders` (one organisation holds a platform account, kept by a trigger; a digest only), `conv_people` (a keyed digest, never the key), `conv_handles`, `conv_identity_links`, `conv_threads` (status open, archived or blocked; a reply-window end stops a free-form private reply), `conv_interactions` (private text needs consent or an expiry), `conv_drafts`, `conv_draft_versions`, `conv_publications`, `conv_inbox_items`, `conv_intake_cursors` (one cursor per connected account and stream), `conv_intake_work` (one pending hand-off per stored interaction, claimed by one worker), `conv_poll_schedule` (when each polled account is read next, and the claim of the worker reading it), `conv_network_deletions` (tombstone of a deletion on a network, no content, kept until the account is deleted; docs/08-modules.md), `conv_message_templates` (a template a network approved), `conv_reply_tokens` (a platform's reply token, sealed, taken once and emptied when used, expired or erased), `conv_platform_notes` (a platform said consent is withdrawn or a message is gone; ids only), `conv_delivery_reports` (a platform's report that a send it accepted was not delivered, held until its publication has the id), `conv_opt_out_words` (the organisation's own opt-out words), `conv_opt_out_reports` (a public request to stop that waits for the id of the post it answers; no words), `conv_connect_attempts` (a sign-in at a platform, bound to the member and the browser session that began it; a digest of the state, used once), `conv_edit_ids` (the id a platform gave an edit, so that a deletion of it reaches the message; ids and times only; one of a message that is not stored expires after 30 days)|
| Flows | `flows`, `flow_runs` (one answer per interaction, ids only; docs/08-modules.md), `flow_answers` (the slot that survives retention: account and a keyed digest of the post id, no text), `flow_reconciliations` (how often an unsettled send has been asked about, and when to ask again), `flow_holds` (since when quiet hours hold a reply) |
| Runtime | `runtime_jobs` (when each periodic job is next due for an organisation, and who holds it) |
| Channels | `channel_connections` (a bot or app per tenant), `channel_links` (a member's chat identity), `channel_link_attempts` (how many codes one sender tried), `channel_messages`, `channel_outbox`, `channel_approval_cards` (one card shows one subject to one linked member; deciding it writes a row of approval_decisions), `channel_card_cleanups` (staff cards whose words are gone, still to be replaced), `channel_pending_edits` (a member who asked to edit a draft and has not yet sent the words), `channel_streams` (the claim and place of a connection that is read over a socket or by polling), `notification_rules`, `notifications`, `notification_preferences` (a member's choices), `push_subscriptions` |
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

**A connection and its end.** A `conv_accounts` row is one connection of a
platform account. Renewing its sign-in keeps the row. When the owner withdraws
consent the answer is noted first (below), the row is marked `withdrawn_at`,
never opens again, takes no message and no send, nothing is asked
of the platform through it, and what people wrote in it is erased. Connecting
again makes a new row (`first_connection_id`).

Facts are of the **platform account** (all its connections in the organisation)
or of **one connection**:

| Of the platform account | Of one connection |
|---|---|
| requests to stop, blocks, restrictions | words |
| deletions the platform said, of a message or a person | people's names |
| when a message's words were last edited (ids and times only) | |
| what was published there, what still has no id or outcome, its delivery reports and the requests to stop that wait | cursors |
| answer reservations, and attempts that may still land | credentials |
| | work |

The first kind is reached through `kazsocial_connections` (conversations 0049),
or copied by triggers to every connection. A tombstone written only to erase an
account has no `platform_at` and is not copied: the same message delivered to a
new connection may be stored.

**One lock per platform account.** A message's, a person's and a publication's
id are locked under the first connection's id by `kazsocial_hold_ids`
(conversations 0049), the application and the triggers alike, so one lock serves
every connection. The order: the account row, then those ids sorted, then rows.
Each of these facts has one write that keeps the strictest or latest of what it
is told. A platform id is stored and compared in one form
(`kazsocial_platform_id`); the effect journal keeps it as the platform gave it.

**A reservation** (`flow_answers`) lives exactly as long as something may still
be, or was, delivered: a run that can still send or did, or a send of its effect
that may still land or has. `kazsocial_flows_release_if_unsent` (flows 0018) ends
it. It locks the reservation first and decides afterwards.

**What a platform said** (`conv_platform_notes`: consent withdrawn, or a
message gone) is written first, alone, before the publication, the journal and
the closing. From that commit the account, or that message on every connection,
sends nothing (`kazsocial_platform_noted`), and a noted account takes in no
message. The closing or clearing marks the note applied in its own transaction;
`erase_due` applies what is open, the longest untried first. A send whose note
cannot be written is left started in the journal, and reconciliation asks the
platform again. A platform that cannot be asked ends it unknown for a person to
look at; the note is then written only when the platform says it again.

## Events

Every change of state writes one domain event to `domain_events` in the same
transaction (the outbox). Webhooks, the audit log, notifications and
analytics read from there. Each module declares its event types in
`events.py`. `kazsocial.events.catalog` reads that registry:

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

The ids above are the registry as it stands. A module adds an id in its
own `events.py`. It does not edit a central list.

## What a call does

A mention is stored as `conv_interactions`. The intake cursor moves in
that same transaction. The event is `conversations.mention_received`.
The agent, the draft, the governor and the journal are the path. Those
services raise `NotWired` until a working path is built. A reply that
sends is `flows.reply_now`. The X call that carries the permit stays in
`networks.x`.

A deletion reported by a network is one tombstone and the triggers above.
It is not a second copy of the post.
