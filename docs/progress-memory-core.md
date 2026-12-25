# Audience memory in Postgres (branch memory-core)

Nothing here has run against a database, and no test has run. The new test file
collects (31 tests). Both generators pass `--check`.

## Built

- `memory.store.postgres`: every port of the store, including the erasure port
  (`adapters/store_*.py`, called from `adapters/postgres.py`).
- The two sensitive-trait guards, and the services for extraction, attribution,
  writing, recall, summaries, forgetting, export, quality, retention, entities
  and notes.
- Migrations: conversations `0052_memory_reads.sql`, privacy
  `0005_consent_in_force.sql`, memory `0004_consent_and_locks.sql`.
- The memory module now requires `security` (the cipher port).

## What holds

- A write takes the tenant's shared advisory lock, then checks the person,
  consent, restriction, deleted content and the forget ledger in that
  transaction. An erasure takes the lock alone.
- Consent: `audience_memory`; private words also need `store_private_text` and
  no opt-out. Withdrawal erases at commit, by a deferred trigger.
- Words said before the last withdrawal are not filed again.
- Every read is scoped to the tenant, the person and consent.
- A sensitive trait is refused or cut before storing.
- No memory text is logged.

## Choices

- A forget of a person is permanent: new consent does not bring them back.
- Rows under a legal hold are restricted and the ledger entry stays pending.
  A network deletion does not wait for a hold.
- A person is never matched by name. Entity resolution is exact match only.

## Still stubs

- `memory.audience.see`: consent cannot be checked in the transaction that
  stores the person, which belongs to conversations.
- `memory.audience.list` and `.handles`: conversations' methods are stubs.
- `memory.entities.merge_review`: the store does it; the service has no option
  of its own for deciding.
- `memory.export.file`: not every format can be written.
- `memory.store.in_memory`, `memory.graph.apache_age`: untouched.

## Still open

- Run the migrations and the tests.
- Forgetting by words needs the cipher wired. Retention, holds and receipts
  need the privacy store wired; without it no receipt is written.
- `memory.forgotten` is not raised: there is no events port.
- `converge` re-applies network deletions, also one the network later lifted.
- A summary is refused when the app clock and the database clock differ enough
  to change what it counted.
- The migration numbers may collide with another branch's.
- The contract test's floor of 250 stubs has little room left: 47 memory
  methods stopped being stubs.

## Privacy, the first version

Built: the Postgres store (consent, holds, retention, requests, receipts), the
consent, request, hold and retention services, the words that give and withdraw
consent (`privacy/words.py`), `conversations.erasure.subjects`, the jobs
`privacy.retention` and `memory.converge`, and a blind index in the envelope
cipher, derived from the master key. Migrations: conversations `0054`, privacy
`0006`, memory `0005`. `converge` no longer applies a deletion the network
lifted after it was recorded. Nothing has run.

A subject of the audience is `<network>:<their id on it>`.

Still to do by the composition:

- `privacy.store.postgres` config: `database`, `digest`
  (`ConversationSubjects.digest`), `audit` when there is one.
- `conversations.erasure.subjects` config: `database`, `cipher`.
- `memory.store.postgres` config: `database`, `cipher`, `people`.
- `secrets.envelope.aes_gcm` needs the master key for the blind index.
- Parts for the jobs: `privacy_retention` (RetentionService), `memory_forget`
  (ForgetService).
- `DataSubjectService` erasers: memory's store, `ConversationSubjects`,
  knowledge and flows.
- Call `ConsentService.answer` for each incoming private message, with the ids
  of the sent question and the reply, and `read_request` for a request about
  their data. Send `words.question()` through the normal send path.

Open:

- Knowledge's and flows' erasers are stubs; moderation and drafts have none.
  A request says it did not reach a stub.
- A person gets their digest when consent is asked about them. A second
  connected account's row has none until the next time.
- Changing the master key changes every digest: all consents stop counting.
- The audit log is a stub, so no audit entry is written yet.
- A request's answer time is 30 days, not read from the law profile.
- A deletion request by a member needs `dsr.manage`; what a member may read of
  holds, rules and consents is for the API to decide.
- `tests/test_profiles.py`: the government profile has no stub left, so its
  table of unwired options is empty.

## Repairs to the privacy work

What was built:

- Erasing a person on request (conversations 0055, `kazsocial_erase_on_request`) writes the same
  tombstone of each message that a network's deletion and an account's erasing write, with the cause
  `requested`. Drafts, versions, waiting replies, cards, agent and escalation text, reply tokens, work,
  runs and kept copies go with it. The person is not deleted: they may write again; the opt-out stays.
- Legal holds are asked class by class through `kazsocial_legal_hold_keeps`. A message a hold keeps is
  marked `erase_requested_at` and goes on the next expiry run after the release.
- `DataSubjectService` asks `dsr.manage` of a member on every request. Consent reads and hold decisions
  ask `privacy.view`, a retention sweep asks `retention.manage`. The runtime (SYSTEM) needs none.
- Erasers: flows, governor, moderation and channel cards. Knowledge answers an honest zero; its export
  now has the shape the service awaits.

What holds: a table that names a person has an eraser or a written reason (tests/test_privacy_core.py).

Still open:

- Nothing was run against a database; the new SQL is checked by reading only.
- `channel_outbox.payload` of a card still waiting to be sent keeps its words (a gap already recorded in
  tests/text_columns.toml; the path for account erasure has it too).
- A member handling a request may be refused by one eraser's own right (memory asks `memory.forget`);
  the request then ends as partly completed.
- `composition.py` must give the four erasers the database and put them, with memory and conversations,
  in `DataSubjectService`.

## Running core: costs, logs, health, alerts and numbers

What was built:

- Costs: a model call with no price is recorded with no cost (never 0), and usage totals count such
  calls (`unknown_calls`). Budgets already check and hold in one locked step, per day or month, warn and
  stop. A used-up limit keeps the waiting message and counts no attempt (`keeps_work`). Drafting now names
  the `replying` role, so its cost is recorded by purpose and the gateway accepts it.
- Logs: `observability.logs.json` and `.text` are wired: one masked line a record, a bounded queue and one
  writing thread; a full queue or failing stream drops the line. Exceptions give types and places only; a
  library's own prebuilt message is withheld.
- Health: `HealthService` (open answer is one word; details need `health.view`).
- Alerts: `observability.alerts.postgres` is wired; `AlertWatch`, the checks and the telling are in the
  runtime module, run by the job `alerts.watch`. A broken audit chain is never closed by the watch.
- Numbers: `home_numbers`, `response_times`, `model_spend` through `analytics.counts.postgres`.
  New: `analytics.home_numbers`, the alert `conversations.messages_waiting`, and SQL count functions in
  tenancy 0014, effects 0016, channels 0018, conversations 0056, governor 0035, models 0003.

The composition (not mine) must connect:

- Logs: build `JsonLogging` or `TextLogging`, `await install()` at start, `bind(ctx)` where work starts,
  `flush()` and `close()` at stop.
- `JobRun.parts`: `database`, `alerts` (PostgresAlerts with the database), `notifications`, `audit`,
  `model_store`. Without `database` and `alerts` the watch does nothing.
- Health: `HealthService(health_checks(ctx, parts))` with `database`, `migrator`, `vault`; serve
  `alive()` and `open_answer()` openly, `details(ctx)` behind a signed-in route (API). The open answer
  needs one `ctx` (the organisation, or the platform one).
- Numbers: `MetricsService(store, sentiment, topics, pseudonyms, counts=PostgresCounts(...))`.

What holds: tests/test_running_core.py, read by hand. Nothing was run.

Still open:

- No test or database run; all new SQL is checked by reading only.
- `health.builtin` (BuiltinHealthProbe) and `health_checks` records stay stubs.
- The operator is told through the log line only; members are those who hold `alert.manage`
  organisation-wide. Both languages are sent in one notice.
- A worker that has stopped cannot run its own watch: the server process should also call `watch()`
  on a timer, or an outside monitor should read the readiness answer.
- Alerts `secrets.vault_unreachable` and `migrations.pending` are health checks only.

## Services behind the staff screens

Built (tests/test_admin_services.py). Every method below is a wired option.

| Service | Build it with | Methods |
| --- | --- | --- |
| `models.services.admin.ModelAdminService` | store, vault, `gateway(ctx)` | `versions`, `add_provider`, `change_provider`, `remove_provider(confirm=)`, `test_provider`, `set_route`, `remove_route`, `save_budget`, `remove_budget` |
| `knowledge.services.admin.KnowledgeAdminService` | store, IngestService, KnowledgeSearch | `version`, `remove_document`, `refresh`, `ask` |
| `identity.services.access.AuthzService` | as before | `role_version`, `update_custom_role`, `delete_custom_role` |
| `tenancy.services.org.OrgService` | as before | `workspace_version`, `update_workspace` |
| `tenancy.services.settings.SettingsService` | as before | `export_settings`, `import_settings(data, version)` |
| `governor.services.subjects.SubjectPolicyService` | policy store, models | `save_policy(policy, version)`, `policy_versions` |
| `moderation.services` | as before | `BlocklistService.entries`, `DraftModeration.try_text` |

What holds: a model key goes to the vault once and no method returns it; a new address for a provider asks
for the key again; a provider in use is not removed without `confirm`, and the refusal names the jobs
that would stop. Role rules (only rights the actor holds, the last administrator stays, one change at a
time) are the database's own, unchanged.

The API (staff-accounts) should pass the `version` from the matching `*_version(s)` method and call these.
The composition (telegram-desk) should build the two admin services, give `ModelAdminService` the
organisation's gateway, and make the command line's `add-model` call `add_provider` and `set_route`.

Already whole, so not changed: brand voices, reply styles, personas, templates (`BehaviourService`, with
history and restore), special days (`OccasionService.confirm`), adding and removing words
(`BlocklistService`).

Still open:

- Nothing was run against a database; new SQL (tenancy 0016, the version checks) is checked by reading.
- Behaviour records, special days, word lists and their words take no version: their services already
  existed without one. A special day cannot be edited or removed.
- `import_settings` reads the version, then applies one setting at a time: a change made between the two
  is not seen, and a refused setting leaves the ones before it applied. Workspace settings are not
  exported.
- `ask` shows the knowledge pieces; approved answers are matched by `ApprovedAnswerService.match`.

## Seams

Read across the parts in round9, with the composition. Repaired: ending a fact
and auditing a privacy request raised on a wrong argument; the web got the
machine-access store and service the wrong way round; a member's chat links were
taken from the organisation's first 200; Home counted a revoked link as set up.

Since: settings import writes all or nothing; a special day is changed and
removed (`OccasionService.change`, `remove`); behaviour records and lists carry
`version` (their `updated_at`), checked in the writing transaction; unread
notices are read past the first page; the two ports and the fakes are repaired;
changing a model route no longer raises.

Open: no route yet changes or removes a special day.

## People and memory, for staff

Built: `AudienceService` (list, search by name or handle, one person), `api/audience.py`,
`POST memory/facts/{id}/end`, and the screens audience, person and memory.

Holds: each read asks its right on the person's account. A private message is not read on these
screens. A restricted person's messages are not shown. Nobody is scored.
A fact, its history, an episode and a data subject's export file give words from a private
message only to who holds `dm.view`; a reading through memory is audited as `private.read`.
The search reads `conv_people.search_folded` (migration 0068, `pg_trgm`), which the search
fills with `kernel.text.fold`.

Open:
- The privacy officer role holds `dsr.manage` without `dm.view`, so it cannot fulfil an export
  that holds private words until the right is given.
- `dm.view` is asked across the organisation here, not per account.
- The first search after the upgrade folds every name of the account.
- A person summary is made from all facts, private ones too. No route shows it today.
- An agent run page, when one is joined, must hide what `memory_recall` returns the same way.
- Consent is shown only to who holds `privacy.view`.
- A conversation opened from a person's screen shows the name only when reached by that link.
- No test has run. The first build of these screens had its tests written after it.
