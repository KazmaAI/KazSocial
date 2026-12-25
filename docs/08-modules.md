# Modules: a small kernel and one package per capability

**Status: Decided, 11 December 2026** (decisions 10, 11 and 12 in
[docs/04-decisions.md](04-decisions.md)). The code has not moved yet. It
moves in the order given in "The move, in order", and until a step is done,
[docs/06-architecture.md](06-architecture.md) and
[docs/07-conventions.md](07-conventions.md) still describe the code as it
is. As the code moves, this document replaces the "Layers" and "Builders and
the files they own" sections of docs/06-architecture.md, and those two
documents are rewritten to match. Decisions 11 and 12 apply now;
[AGENTS.md](../AGENTS.md) already says so.

KazSocial declares every capability it will ever offer from day 0. This
proposal keeps that idea and changes how the code is packaged. Today it is
organised **by layer**. The proposal organises it **by module**: a small
kernel, and one package per capability (memory, governor, X and so on) that
brings everything it needs with it. A new network, such as Instagram, then
becomes one more module, not an edit to the core.

## Why now

Nothing is wired yet. The ports are contracts and the adapters are stubs,
and no organisation's data exists. Moving code now means moving files and
changing imports. After the first install it means migrating data and
rewriting services.

What the review of 11 December 2026 found:

1. **One capability is spread across about ten places.** Memory lives in
   `ports/memory.py`, `adapters/memory/`, `services/memory/`,
   `db/migrations/0015_memory.sql` and `options/areas/intelligence.py`, and
   has entries in six central files that every part edits:

   | Central file | What it holds for every part |
   |---|---|
   | `options/model.py` | the fixed list of areas (`Area`) |
   | `events/catalog.py` | every event type |
   | `db/migrations/` | one numbered sequence of 22 migrations |
   | `db/registry.py` | every data store and its rules |
   | `authz/permissions.py`, `config/settings.py` | every permission and every setting |
   | `api/routes.py`, `ui/pages.py` | every API route and every page |

   A new capability, or a plugin, cannot be added without editing them.

2. **X is not a module; it runs through the shared parts.** Six shared
   ports import X types (agent, analytics, behaviour, memory, moderation,
   tools), so do 14 shared services, and eight migrations outside the X
   area have `x_account_id` or `x_user_id` columns. Memory's sources are
   X-only (`X_POST`, `X_DM` and so on). Adding a second network would change
   all of these.

3. **The ports and the tables disagree.** 18 enum fields allow different
   values in Python than in the SQL check of their column (a few may be
   different fields that share a name), and many record fields have no
   column. Examples: `x_mentions.status`, `x_mentions.received_via`,
   `memory_facts.provenance`. No gate compares them today.

4. **The move is mechanical.** The imports between areas have no loops. The
   only arrows that point the wrong way all point into X.

## The shape

```
kazsocial/
  kernel/            the only code every module may depend on
  modules/
    storage/  security/  events/  effects/  jobs/  audit/  observability/  i18n/
    tenancy/  identity/  privacy/  metering/
    conversations/   one shape for every network
    models/  knowledge/  moderation/  memory/  governor/  behaviour/  tools/  agent/  scheduling/
    flows/  analytics/  evals/
    networks/x/      the first network module
    channels/        staff chat apps and notifications
  surfaces/
    api/  ui/        collect routes and pages from the modules
```

Everything runs in **one process with one Postgres database**. Modules are
packages, not services. Domain events are written in the same transaction
as the change they record, and the effect journal is written before and
after every outward action; separate services would break both.

## What a module is

Every module has the same shape:

```
modules/memory/
  module.toml     id, version, titles, layer, dependencies, contract status
  ports.py        its public contract: the only file other modules may import
  services/       its own work, built from ports
  adapters/       one class per option that implements a port
  migrations/     its own tables, numbered within the module
  options.py      its options (OPTIONS)
  events.py       the event types it writes (EVENTS)
  permissions.py  settings.py  api.py  ui.py  profiles.py
  kinds.py        tools, flow triggers and actions, action kinds,
                  interaction kinds, networks and metrics
  tests/
```

Each declaration file holds a tuple named after what it declares (`OPTIONS`,
`EVENTS`, `PERMISSIONS`, `SETTINGS`, `ROUTES`, `PAGES`, `PROFILES`, and in
`kinds.py` `TOOLS`, `FLOW_TRIGGERS`, `FLOW_ACTIONS`, `ACTION_KINDS`,
`INTERACTION_KINDS`, `NETWORKS`, `FLOORS`, `HELD`, `PUBLIC_ACTIONS`, `METRICS`,
`CHANNEL_CAPABILITIES`). Each entry has a text `id` and a
`Bilingual` `title`; `kazsocial.kernel.registry.Declaration` is the plain form.

`module.toml`:

| Field | Meaning |
|---|---|
| `id` | A dotted lowercase id, such as `memory` or `networks.x`. Never changes once published |
| `version` | The module's version, `MAJOR.MINOR.PATCH` |
| `title_en`, `title_ar` | The module's name in English and Arabic |
| `layer` | Its layer number, 1 to 7 (see below) |
| `requires` | Modules it cannot work without |
| `optional` | Modules it uses when they are on, and works without when they are off |
| `prefixes` | The prefixes of every id it registers (options, events, permissions and so on). Default: its id and a dot |
| `table_prefixes` | The prefixes of its tables. Default: the last part of its id and `_` |
| `table_names` | Tables it owns by exact name, when no prefix fits them (such as `jobs`) |
| `global_tables` | Its tables that carry no tenant (only `storage` and `identity` have any) |
| `sdk_homes` | Outside SDKs only this module may import (today's `SDK_HOMES`) |
| `contract` | `draft` until one working path runs through it, then `frozen` |
| `contract_fingerprint`, `contract_decision` | For a frozen contract: the fingerprint of its `ports.py`, and the decision that froze or last changed it |
| `kernel` | The kernel versions it works with, such as `>=0.1,<1` |

An unknown key is refused, so a misspelt key never passes silently.

**Built-in modules and plugins are the same thing.** The kernel finds modules
through one entry-point group, `kazsocial.modules` (`find_modules`). A
third-party module can bring tables, events, options, permissions, settings,
routes, pages, tools, flow triggers and actions, and a whole network, under
the same checks as a built-in one. `require` uses the registries of the
modules that are installed and enabled, built at start and passed in. Until
profiles exist, every installed module is enabled. There is no process-wide
cache of the built-in list.

## The kernel

The kernel holds only what every module needs, and nothing that grows with
the product:

- the core types: `Context` (it still cannot exist without a tenant), ids,
  safe errors, `EffectResult`, `Permit` (below), `Bilingual`, paging;
- `text.fold`, the one text normaliser;
- the port and adapter base classes;
- the module contract and the module loader;
- the **registries** that modules fill: modules, options, events,
  permissions, settings, tables and migrations, API routes, UI pages, tools,
  flow triggers, flow actions, action kinds, interaction kinds, networks,
  metrics, profiles;
- settings loading in layers (shipped defaults, file, environment,
  organisation, workspace);
- the gates.

The kernel imports nothing from any module. When a module needs something
new, it registers it; the kernel does not change.

## Modules and their dependencies

A first cut. The exact place of a few borderline pieces is settled while
the code moves, by the gates.

| Layer | Module | What it holds | Requires |
|---|---|---|---|
| 0 | `kernel` | as above | nothing |
| 1 | `storage` | Postgres, SQLite for development, the migration runner, row security, vectors, objects, cache, backup records | kernel |
| 1 | `backups` | backup, restore and restore-drill records and the runner (settled by the gates in step 3c) | storage, security |
| 1 | `security` | the vault and secret references, keys, signing, pseudonyms, rate limits, safe fetch, secret scanning, security events | storage |
| 1 | `events` | the domain-event outbox and outgoing webhooks | storage, security |
| 1 | `effects` | the effect journal and idempotency keys | storage, events |
| 1 | `jobs` | jobs, leases, the supervisor, recurring schedules, calendars and holidays (Gregorian and Hijri) | storage, events |
| 1 | `audit` | the append-only audit log | storage, events |
| 1 | `observability` | logs, metrics, traces, alerts, health, SIEM | storage, events |
| 1 | `i18n` | locales, plurals, numerals, text direction, calendar conversion | kernel |
| 2 | `tenancy` | organisations, workspaces, members, roles and permissions (today's authz), settings, feature flags | layer 1 |
| 2 | `profiles` | profile files, the loader and the validator, and the rows an application writes | storage, tenancy |
| 2 | `identity` | sign-in, single sign-on, MFA, sessions, API keys, SCIM, national IDs | tenancy, security |
| 2 | `privacy` | retention, legal holds, data subject requests, consent records, the breach register | tenancy, audit, jobs |
| 2 | `metering` | plans, usage, invoices | tenancy |
| 3 | `conversations` | the networks registry and the network contract, connected accounts, people on networks, interactions, conversations, drafts, publications, the unified inbox, escalation records | tenancy, privacy, effects, events, security |
| 4 | `models` | model providers, routes and fallbacks, budgets, speech | tenancy, security, metering |
| 4 | `knowledge` | collections, ingestion, search, approved answers | models, privacy, storage |
| 4 | `moderation` | incoming and outgoing checks, personal data, links, injection, blocklists | models, conversations |
| 4 | `memory` | episodes, facts, summaries, entities, recall, the forget ledger, per-person counters, stated preferences | conversations, models, privacy |
| 4 | `governor` | the one place that decides whether an action may happen (below) | conversations, moderation, tenancy, audit, jobs |
| 4 | `behaviour` | personas, brand voices, stances, reply styles, templates, occasions | conversations, governor, jobs |
| 4 | `tools` | the tool registry and the built-in tools | governor, knowledge, memory, conversations, security |
| 4 | `agent` | the agent loop, prompts, context building, the data fence, grounding, the reviewer, language and dialect | models, tools, knowledge, memory, behaviour, governor, moderation |
| 4 | `scheduling` | post schedules and campaigns | conversations, governor, jobs |
| 5 | `flows` | "when this happens, do that": the one loop for every trigger (below) | agent, governor, memory, behaviour, knowledge, scheduling, conversations |
| 5 | `analytics` | rollups, reports, sentiment, topics, exports | conversations, memory, models |
| 5 | `evals` | test suites, judges, golden sets | agent, models |
| 6 | `networks.x` | everything X (below) | conversations, governor, effects, security, jobs |
| 6 | `channels` | staff chat apps (Telegram, Teams, Slack, WhatsApp for staff and so on), commands, approval cards, notifications | governor, conversations, identity, tenancy |
| 7 | `api`, `ui` | the REST API and the admin app, built from what the modules register | any module's ports |

Where today's areas go:

| Today's area | Module |
|---|---|
| core, options, plugins, deployment (settings) | `kernel` (deployment files stay in `deploy/`) |
| storage, security, events, effects, jobs, audit, observability, i18n | the module of the same name |
| scheduling | `scheduling`; calendars and holiday sources go to `jobs` |
| tenancy, authz | `tenancy` |
| identity, privacy, metering | the module of the same name |
| x_accounts, x_api, x_workflows | `networks.x`; the parts every network shares (accounts, people, interactions, drafts, publications, inbox) go to `conversations` |
| approvals | `governor` |
| behaviour | `behaviour`; engagement rules, posting caps, quiet hours, blackout periods, crisis mode, subject policies and escalation rules go to `governor` |
| memory | `memory`; audience people and handle history go to `conversations` |
| tools | `tools`; tool tiers and tool policies go to `governor` |
| agent, models, knowledge, moderation, analytics | the module of the same name |
| testing | `evals` |
| channels, notifications | `channels` |
| api, ui, accessibility | `api`, `ui` |

## The rules

These replace the layer gates in `tests/test_gates.py`. Each new gate is at
least as strict as the gate it replaces, and each one proves itself on a
deliberately broken sample, as today's gates do. The old gates stay until the
new ones cover them. The new gates are in `kazsocial.kernel.gates`, and
`tests/test_kernel_gates.py` runs them.

While the code moves, two allowances hold, and both end with the move: a
module may import the legacy contracts in `kazsocial.ports`, and a module's
table may reference a table of the legacy migrations.

1. The kernel imports nothing from any module.
2. A module imports only the kernel and the `ports.py` of the modules it
   declares in `requires` or `optional`. It never imports another module's
   services, adapters or migrations.
3. Dependencies never loop, and a module never depends on a module of a
   higher layer. No shared module depends on a network or channel module.
4. Each module owns its tables. Their names start with a prefix the module
   declares, every tenant table has row-level security enabled and forced,
   and migrations run in dependency order. A foreign key may point only to
   a table of a module it depends on. `storage` owns the tables every
   module needs: `tenants` (the row that row security points at),
   `tenant_routes` and `schema_migrations`. `tenancy` owns workspaces,
   members and the rest, and `identity` owns the global user tables.
5. No SQL join reaches across modules. One module reads another's data only
   through its port. A module's SQL may use a table or a function only of
   itself or of a module it requires, directly or indirectly, and it may
   place a trigger on another module's table only on that same condition.
6. **Every record matches its table:** each field of a port record has a
   column, and each enum field allows exactly the values of its column's
   SQL check. This is the gate that is missing today.
7. Every option, event, permission, setting, table, route, page, tool,
   trigger and action is declared by exactly one module, under a prefix that
   module owns.
8. An `optional` dependency really is optional: the module's tests run with
   that dependency turned off, and it degrades instead of breaking. For
   example, the agent still answers without memory, without recall.
9. An outside SDK is imported only inside the adapters of the module that
   lists it in `sdk_homes`, and only inside the methods that need it.
10. The ports of a `frozen` module change only through a decision in
    [docs/04-decisions.md](04-decisions.md).

## How modules talk

- **Downwards, through ports.** A module calls the ports of the modules it
  depends on.
- **Upwards, and between modules that do not depend on each other, through
  events, never through calls.** One module writes a domain event; another
  reacts to it.

  | One module writes | Another module reacts |
  |---|---|
  | `networks.x`, as a `conversations` event: a post or a person was deleted on X | `memory` forgets it through the forget path, without knowing X |
  | `privacy`: a data subject request arrived | `memory` exports or forgets the person |
  | `governor`: an approval is needed | `channels` sends the approval card to the right person |
  | `conversations`: an interaction arrived | `flows` runs the rules that match it |

- **No permit, no outward action.** `Permit` is a kernel type. The governor
  creates a production permit from a stored decision (a gate checks this).
  The module check's private factory, `kazsocial.testing.permits`, is the only
  other constructor, and a module that imports it fails the gate. No public
  function outside the governor returns a new permit. The effect journal
  refuses to begin an action on a network without a permit, so the stop-all
  switch and every other check cannot be skipped by a module that forgets
  to ask. A permit names the action, the account and the decision behind
  it, and it expires within seconds. Deliveries to staff, such as
  notifications, approval cards and outgoing webhooks, go through the
  journal without a permit, so that alerts still arrive during a crisis.

## Conversations: one shape for every network

`conversations` holds the ideas every network shares, so that memory, the
governor, the agent, flows, the inbox and analytics never name a network:

| Idea | Shape |
|---|---|
| Network | A registered dotted id owned by that network module: `x.network`, later `instagram.network`, `whatsapp.network`, `messenger.network`. A bare word such as `x` is not an id. The module `networks.x` declares the prefix `x.` for these ids (`x.network`, `x.summon`) |
| Connected account | network + that network's account id, with its status. Tokens stay in the network module, in the vault |
| Person on a network | network + that network's user id, per connected account, with handle history. Memory is keyed by this, never by a handle |
| Identity link | The same human on two networks. Made only with the person's explicit consent (below) |
| Interaction | Something a person did: a mention, a summon, a public reply, a quote, a private message, a reaction. Kinds are registered, and each network maps its own events onto them |
| Conversation | A public thread or a private conversation |
| Draft, publication | One shape for every network, plus a slot for fields only one network has. A publication records which post the account owns |
| Inbox item, escalation | The unified inbox across every network |

**The network contract** (`NetworkPort`, in `conversations.ports`). A network
module implements it in `adapters/`. It does not declare a second
`NetworkPort` in its own `ports.py`. That file holds only what the one
network has. The contract:

- `capabilities`: what the network and the account's plan allow: public
  replies, private messages, edits, polls, length limits, media types;
- `floors`: the network's own rules, which no setting can loosen;
- `connect`, `disconnect`: sign-in;
- `receive` (before the organisation is known) and `fetch_new`: turn the
  network's webhooks or polling results into interactions;
- `conversation`: the thread or conversation around an interaction;
- `publish`, `reply`, `send_private`, `delete`: each takes a `Permit`;
- `reconcile`: check the network after an unknown outcome;
- `lookup_person`;
- `deletions`: what was deleted or hidden on the network, for the forget path.

What only one network has stays in that network's module. For X: Community
Notes, Spaces, Lists, trends and news, X Chat encryption, articles, the X
operation list and the X compliance jobs.

## Governor and flows

**`governor`** answers one question: may this action happen now? It brings
together what is scattered across six places today: the reply policy, the
engagement rules, the DM policy, the never-reply list, `do_not_engage` and
person tags. It holds:

- **circuits:** who may use the agent, for each kind of use (answer a
  summon, answer a mention, a private conversation, X Chat):
  - **open:** anyone, with per-person rate limits and the blocklist;
  - **allowlist:** named people, X Lists, or audience groups;
  - **closed:** named people and members only; everyone else gets silence
    or a polite refusal.

  Trust levels then decide how much the agent may do on its own;
- subject policies (allowed, careful, forbidden) and finding a text's subject;
- engagement rules, posting caps, quiet hours, blackout periods, crisis mode;
- the stop-all switch and quotas;
- approvals, approval chains and escalation rules;
- tool tiers (safe, needs approval, dangerous);
- each network's floors, read from the networks registry.

It decides in one fixed order, and stops at the first refusal:

```
stop-all switch → network floors → circuit → is the feature on? → quota and rate
→ subject policy → moderation → approval
```

**`flows`** does the work. A flow is data, not code:

```
trigger      an event, such as an interaction of kind "summon" on network x
conditions   who (circuit, group, person, workspace), subject, language, time of day
             (`active_from`, `active_until`, `active_timezone`; empty times mean any time)
action       answer, draft for a person, send privately, tag the person, hand to a person, notify
approval     automatic, or by an approval policy. An active policy flow requires a policy.
             Deleting the policy archives the flow and leaves approval as policy.
```

Asking a summon to explain a post, answering a DM, a support agent quoting
its knowledge, and a ministry account guided by its own collection are all
flows on the same loop. A flow first sorts what a summon asks for: a
question gets an answer, and a task such as "draft a post about…" goes to
drafting and approval instead of a public reply.

`governor` and `flows` are two modules because the agent asks the governor
before every tool call, and a flow calls the agent. In one module, that
would be a loop.

**Every send is one record.** A route (an automatic reply, an automatic
private reply, `reply_now`, `send_private`, a module's own action, an
approved send, a recovered send) only builds a frozen `SendRecord` from
stored facts: the account, the interaction, the conversation, the person,
the draft, the exact version and content digest, the flow with its approval
mode and policy, and the action's semantics. The semantics are resolved once
from the registry: exactly one visibility (public or private), the use kind,
the port method, the role and the template handling. One executor then asks
the governor, waits for an approval, takes the permit, requires that permit
to name that record, claims the answer slot and the journal, runs the final
gate, dispatches, records the outcome and releases only what it claimed. A
route cannot skip a check, because it does not assemble a send.

## Closed lists become registries

Lists that a new module must be able to extend become registered ids: dotted,
starting with a prefix the declaring module owns, with an English and an
Arabic title, never renamed once published.

| Today | Becomes | Who adds to it |
|---|---|---|
| `Area` in `options/model.py` | the module registry | each module's `module.toml` |
| `EVENT_TYPES` in `events/catalog.py` | the event registry | each module's `events.py` |
| `RunTrigger` (removed) | flow triggers | any module. `agent_runs.trigger` has no closed check; the agent asks the registry |
| `Metric` | `METRICS`, ids such as `analytics.likes` | `analytics` for shared metrics. `x.quota_used` is registered by `networks.x` |
| `Provenance`, `EpisodeKind` in `ports/memory.py` | network + interaction kind | `conversations` and the network modules |
| `ForgetScope.X_POST`, `ForgetScope.X_USER` | content on a network, person on a network | `conversations` |
| `ActionType` (removed) | `ACTION_KINDS` | `conversations` and `governor` for shared kinds, the network for its own |
| `XInboxKind` (removed in 10c with `x_inbox_items`) | interaction kinds | `conversations` |
| permissions, settings, tools, routes, pages | registries | each module |

Lists that are rules of the framework itself stay closed, for example the
outcome of an action (done, refused, unknown), the subject levels (allowed,
careful, forbidden) and the status of a fact.

The check that an id is registered is `kazsocial.kernel.registry.require`.
It reads the built-in registries. The tables store the id as text and do
not copy the list, so a new module adds an id without a migration.

| What is stored | Where the check runs |
|---|---|
| `approval_policies.action`, `governor_decisions.action` | `governor.kinds.require_action`, from `Governor.decide`, `ApprovalPolicyService.save_policy` and `simulate` |
| `conv_drafts.action`, `conv_publications.action` | `conversations.kinds.require_stored_action`, from `DraftService.create`, `create_draft` and `record_publication` |
| `flows.action_id` | `flows.kinds.require_flow_action`, from `FlowService.create` and `update` |
| `tool_policies.tool` | `governor.kinds.require_tool`, from `ToolPolicyService.save` and `remove` |

`flows` still names `flows.answer` and `flows.send_private` in the migration.
That is the answer-slot rule, not the list of flow actions. Posting caps are
counts (`posts_per_day`, `replies_per_day`, `dms_per_day`). They are not
action ids.

Shared action kinds, registered by `conversations`: `conversations.publish`,
`conversations.reply`, `conversations.send_private`, `conversations.delete`,
`conversations.react` (like and unlike), `conversations.repost`,
`conversations.follow` (follow and unfollow). The governor registers the
organisation kinds (`governor.schedule` through `governor.plugin_install`).
`networks.x` registers `x.quote`, `x.thread`, `x.poll`, `x.edit`, `x.pin`,
`x.bookmark`, `x.list_change`, `x.community_post`, `x.community_note` and
`x.profile_change`. Block, mute and media upload are not kinds. The X
methods that do them stay on the X services.

Each kind has one option in the module that registers it. The option's
`action` field is the kind id. `action_option_problems` fails when a kind
has no option, when two options claim one kind, or when the option sits in
another module. Notes are not read, so rewording a note does not switch
the action off. A new network adds `x.approval.*` (or its own prefix) in
its own `options.py`. It does not edit the governor. The old
`approvals.action.*` ids are gone. The governor's own kinds use
`approvals.governor.*`, because the governor owns the `approvals.` prefix.

### Tools

Core tools and the tools every network needs live in `tools` (`tool.*`).
`conversations` cannot depend on `tools`, so the shared tools are not in
conversations. Each one implements `ToolPort`: `describe(ctx) -> ToolSpec`
and `invoke(ctx, call: ToolCall) -> ToolResult`. Text a person wrote is
`FencedText`. X keeps only what X alone has, in `networks.x/tools/`.

| Old home | New home |
|---|---|
| `conversations.tool.read` | `tool.read` `ReadConversationTool` |
| `conversations.tool.person` | `tool.person` `LookupPersonTool` |
| `conversations.tool.draft_reply` | `tool.draft_reply` `DraftReplyTool` |
| `conversations.tool.search_posts` | `tool.search_posts` `SearchOwnPostsTool` |
| `x.tool.user_lookup` | `XUserLookupTool` |
| `x.tool.post_lookup` | `XPostLookupTool` |
| `x.tool.search` | `XSearchTool` |

`thread_id` is a `ConversationId`, `person_id` a `NetworkPersonId`, and
`interaction_id` an `InteractionId`. `x.tool.search` is X's own search.
Searching posts this organisation published is `tool.search_posts`.

Closed lists below `networks.x` no longer use an X word for a shared idea.
A role scope is `account`. A citation of a post is `network_post`. A
template that moves the conversation is `move_to_private`. Moderation
subjects are `network_post` and `private_message`, and a blocklist of
people is `users`. A route kind is `network_user_id` or
`network_auth_state`. A file origin is `network_media`. A metered read is
`network_reads`. A privacy channel is `private_message` or `public_post`,
and a deletion reason is `network_compliance`.

What still names X, and the step that removes it, is the list
`KEPT_UNTIL` in `tests/test_no_x_names_below_networks.py`. The test fails
when any other module names an X idea in an enum value, a check constraint
or a column.

### Deletion on a network

Read on docs.x.com on 17 Dec 2026. The [Developer Policy](https://docs.x.com/developer-terms/policy)
(Content compliance) says stored X content must be deleted or modified as
soon as reasonably possible, or within 24 hours after a request from X or
the account owner. The [Developer Guidelines](https://docs.x.com/developer-guidelines)
(Content deletion) set the same 24 hours when X asks, when the user asks, or
when the content is suspended or removed, and 10 business days to delete all
X data if API access ends. The job that checks the 24 hours is
`conversations.job.deletion_deadline`. It reads `received_at` and
`handled_at` on `conv_network_deletions`, for every network. X keeps only
the compliance job it runs with X.

A compliance job, an account activity event, or a lookup that returns
deleted, withheld, protected or suspended is one event:
`conversations.content_deleted_on_network` or
`conversations.person_deleted_on_network`. The payload is network, account,
external id, kind and when. It has no content. The row is
`conv_network_deletions`: subject is content or person, kind is deleted,
withheld, protected or suspended, plus when the network said so, when it
was received, when it was handled, when it was lifted, and the keyed post
digest the application computes. Unique per account, external id and
subject. No content. The row is the tombstone. It stays until the
connected account is deleted. The 24-hour job does not remove it. When
the account is gone there is nothing left to re-ingest into.
`deleted_on_network_at` is never cleared.

`lifted_at` is set when the network reports that the person or the content
is available again. Suspended, protected and withheld can be lifted.
`deleted` can be lifted only for a person, when the network reports that
the account was reactivated. Deleted content cannot be lifted. A lift is
an update, not an insert, and the time is not moved earlier. Clearing
`lifted_at` means the network hid it again, and the clears run again.
Old text is never written back: a row that already has
`deleted_on_network_at` stays empty. Text from after the lift may be
stored, including a first copy of content that was not stored while the
tombstone was active. A current handle may be stored after a person is
lifted. Consent recorded before `lifted_at` does not authorise private
text or an account watch. It must be given again. The old consent row is
not turned back on.

conversations clears its own rows in a trigger on that table. `memory`,
`flows` and `networks.x` each add their own trigger, in their own
migration. No function in conversations names another module.

A fact that also cites another source is kept. Deleting the episode clears
only that link. Its vectors stay. A fact whose only source is the deleted
content is deleted, including the vectors of a fact found through
`source_episode_id`. A summary is not one post. Summaries of the affected
person, and summaries of that account with no person, are marked stale and
their body is cleared. Other people's summaries stay. A person who is
deleted, suspended or protected loses the text of their interactions,
including private text, the memory about them, watches on them, and their
handle and name. `conv_people.external_user_id` stays so they are not
stored again.

`analytics` holds nothing to delete on a network deletion.
`scheduling` holds nothing to delete on a network deletion.
`moderation` holds nothing to delete on a network deletion.
`knowledge` holds nothing to delete on a network deletion.
`evals` holds nothing to delete on a network deletion.

## Profiles

A profile is a list of modules, options and default settings, kept as data
(`profiles/<id>.toml` in the module that ships it). The loader and the
validator live in `kazsocial.modules.profiles` (layer 2, requires storage and
tenancy). The kernel does not grow with the product, and this module does
not import the modules a profile names: it checks their ids through the
registries. Installing with a profile turns on its set; nothing in
the code differs between profiles, and an organisation can change any
choice afterwards. The rows are `profile_installs`, `profile_modules` and
`profile_options`. Settings go to `tenant_settings`. A floor is not a
choice, so it is never a `profile_options` row. `kazsocial_option_enabled`
is true when the organisation turned the option on, or the option is a
floor of a module that organisation has on.

The same rules hold after install, not only while a profile is checked.
`profile_locks`, `profile_module_requires` and `setting_bounds` are global
tables, with no `tenant_id`, like `conv_private_kinds`. The installer
`install_rules` fills them from the registries and the manifests: every
`FLOORS` and `HELD` declaration, every direct `requires` edge, and every
setting that declares a minimum or a maximum. An outside module reaches
those tables by declaring the ids in its own files. `registries_at_start`
includes the `kazsocial.modules` entry points, and the next `install_rules`
call inserts them. The migration does not name those ids. A held option
cannot be turned on, and a floor cannot be written as a row, in the
database and in the service. A module cannot be turned off while an
enabled module requires it. A setting beyond the floor the validator
uses is refused where it is written. The private-text read cap stays.

The rules fail closed. `profile_rule_installs` is one global row: the time,
a digest of the locks, requirements, bounds and public actions, and the
module ids and versions those sets came from. `install_rules` writes that
row in the same statement that replaces the four sets. A direct insert,
update or delete of those tables is refused, in English and Arabic, and so
is a change of only one set. When the row is missing, or its digest differs from the live rows, every
trigger and function that reads the sets refuses the write. The digest is
hashed on every check. The sets are the registries, and a cache the client
can set would skip the check. TRUNCATE is refused on those tables, and on
`conv_private_kinds`, because emptying that list would let a private kind
be stored as public. `kazsocial_option_enabled`
raises and does not answer that the option is allowed. `kazsocial_action_is_public`
raises and does not answer that the action is private. The private-text cap
raises and does not return an interval, so no private text is accepted.
Applying a profile passes the caller's module ids and versions. The database
refuses when they differ from the row, and it writes nothing. A real start
calls `install_rules` after the migration runner upgrades. That call reads
the registries, so it is not a pure database step. The runner is unwired.
The call is `profiles.rules.install`, and it is the first task of step 9.

Applying again is refused unless the caller passes a reset. A reset records
the previous profile, version and the choices it replaced (`profile_resets`),
then writes the new set. A refusal writes nothing. Reset is how an
organisation starts over. It is not how a platform is added.

`add_module` turns one installed module on for an organisation that already
has a profile. The profile is one that module ships. Another module's
profile is refused, and the module is not appended to a profile that does
not name it. Inheritance is the same chain `apply_profile` uses, so a
parent input stays required even when the caller names the options.
Options come from that module's profile, or from the caller.
The service reads the organisation's settings with `kazsocial_tenant_settings_json`.
It does not take a map of those settings. A key that is already set stays,
including `governor.circuit.default` and `governor.public_approval`, and
those cover the new network. The database reads the same function and
refuses the whole call when a proposed setting differs. It also refuses a
held option, a loosened floor, a missing input, or a module that is not
installed. `profile_module_catalog` is the authority for which option,
required input and network belong to a module. A caller that omits a
dependency, sends an empty input list for a required input, or names
another module's option is refused, and nothing is written. The same call again writes nothing. `remove_module` turns that
module off and turns off the options that were on. It does not delete the
organisation's rows. `kept_floors` stays true, so `kazsocial_option_enabled`
still answers the module's floors, and a later `add_module` can tell that
removal from an off the organisation chose itself. Options that removal
turned off are `off_cause` `removal`, with `removed_with` naming the module.
An option the organisation had already turned off is `off_cause`
`organisation` and stays off when the module comes back. An option turned
off before that origin existed, on a module that is still removed, is
`off_cause` `unresolved`. The upgrade leaves it off and names the module
in `removed_with`. `add_module` does not turn it on. The returned
`unresolved` lists it. A deliberate choice turns that one option on.
Naming an organisation-off option again does not refuse the addition, and
the returned options do not list it. The service reads `kazsocial_tenant_option_choices_json` and
returns the options that call leaves on. A choice made
while the module is absent is the same organisation off: `choice_sql`
records `off_cause` `organisation` and clears `removed_with`, and
`module_choice_sql` clears `kept_floors`. The next addition does not
undo either. `kept_floors` remains the removal mark `remove_module`
sets, which is also what keeps that module's floors applying. A module the
organisation turned off (`kept_floors` false) does not come back until
reset. A module that another enabled module requires is not turned off. A model provider declares
`local` on its option. Profiles read that. Unknown stays outside, and so does
`model.provider.openai_compatible`, because the endpoint is not known to be
on the organisation's machine. A profile can name inputs the installer must
supply. Government names `privacy.residency.region`. Applying without it is
refused, in English and Arabic. While `governor.public_approval` is
`required`, a policy with `required_approvals` 0 cannot auto-approve a public
action. Public action kinds are `PUBLIC_ACTIONS` in the module that owns
them. The installer copies them into `public_actions`. Governor calls
`kazsocial_action_is_public` and does not list the ids. A public action is one
that is visible outside the organisation: publishing, a public reply, a
reaction, a repost, a follow, a deletion of something published, and the X
and Instagram acts of that kind. A private send, a bookmark, a WhatsApp
template, a Messenger reply and a governor decision are not public. The
Personal profile does not limit how many X accounts an organisation connects.

| Profile | Turns on | Defaults |
|---|---|---|
| Personal | one organisation, local account, `conversations`, `models` (local model or own key), `memory`, `governor`, `agent`, `flows`, `networks.x`, Telegram in `channels` | Answers summons, mentions and DMs from people who wrote first, within X's rules, with no approval. Docker Compose install |
| Small business | Personal, plus `knowledge`, the unified inbox, `analytics`, Teams | Approvals in Telegram or Teams, business hours, a knowledge collection the agent may quote |
| Corporate | Small business, plus single sign-on, `audit` exports, `metering`, `evals` | Roles, approval chains, quotas per workspace |
| Government | Corporate, plus `privacy` (retention, legal holds), the offline bundle | Approval for every public action, closed circuit, data kept in the country. Needs X's Enterprise tier and an approved use case |

The files are `profiles/<id>.toml` in `kazsocial.modules.profiles`. Company / Small
business is the title of the second. Each file names the modules it adds.
Applying also turns on what those modules require, and the floors of the
modules that are on. The full resolved set is the test
`test_the_four_profiles_match_their_declared_sets`.

Personal names conversations, models, memory, governor, agent, flows,
networks.x and channels. governor requires profiles, so profiles is on.
networks.x requires knowledge, tools, behaviour,
moderation, scheduling, observability, identity, audit, metering and the
layer 1 modules, so those are on too. i18n is not required by any of them,
so it is not on. Options: a local model (`model.provider.ollama` and
`model.policy.local_only`), Telegram, `x.network`, mention polling, summon
detection and DM polling. Public approval is `none`. Private text is kept
30 days, which is the floor, not past it. The 13 floors of conversations
and X are on. An outside model is not on. The notice says the organisation
may turn one on later.

Company / Small business extends Personal and adds analytics and names
knowledge. Options added: a knowledge collection, Postgres analytics, local
sentiment, Teams and quiet hours. Public approval becomes `required`.

Corporate extends that and adds evals. Options added: single sign-on, CSV
and JSON audit export, quota enforcement and the eval store. Identity,
audit and metering were already required.

Government extends that and adds backups and names privacy. `deploy.offline`
is still a legacy option, so the offline bundle is the backups module.
Options added: retention rules, legal holds, residency enforcement and
circuits. The default circuit is `closed`. Public approval stays `required`.

Instagram, WhatsApp and Messenger are not on in any profile. They are
installed and unwired. An organisation adds one later with `add_module`
after the profile has been applied. That does not replace the choices the
organisation already made, and it does not change the profile file.

Notices, checked on 17 Dec 2026, each one sentence. X's developer
guidelines, special use cases: government use requires the Enterprise tier
(https://docs.x.com/developer-guidelines). WhatsApp Business policy,
government and political use: a government entity must use a solution
provider, and political, campaign, law-enforcement, military and
intelligence use is prohibited (https://whatsappbusiness.com/policy/).
The Messenger and Instagram messaging policy page does not state a rule
for government use, so that use is unverified
(https://developers.facebook.com/docs/messenger-platform/policy-overview).

## X as the first network module

`networks.x` holds `XApiPort` and its client, X sign-in (OAuth 2.0 with PKCE,
OAuth 1.0a, the app bearer token), intake (polling, filtered stream, Account
Activity webhooks), the X-only features, the quota ledger, the compliance
jobs, `operations.json` and the X simulator.

### Official XDK only (decision 11)

The owner's rule (11 December 2026) is to use only X's official SDKs. This
removes the hand-written fallback client `x.api.client.v2`. XDK 0.15.1
(released 8 December 2026, marked Alpha) was read for the three conditions
in [AGENTS.md](../AGENTS.md):

| Condition | What XDK does | How the X module meets it while using only XDK |
|---|---|---|
| Turn off its own retries for every write | `max_retries` is 0 by default and set per client, not per call. When above 0 it also retries writes on 429 and 5xx, which can post twice | Every client is made with `max_retries=0`; a gate checks it |
| Send through KazSocial's transport | It uses one `requests` session (`Client.session`), with no parameter to pass your own. It is synchronous only, and its timeout is none by default | Mount KazSocial's transport (proxy, pinned addresses) on that session. Run every call in a worker thread so the event loop never blocks. Always set a timeout; a timeout after a write is an unknown outcome |
| See each response's status and `x-rate-limit-*` headers | A successful call returns only parsed data, and the rate-limit headers are never read | A response hook on the same session records every response's status and headers |

`Client.session` is not documented as something callers may change. So the
X module pins the XDK version, and a test fails as soon as a new version
changes that attribute. X should be asked, on
[xdevplatform/xdk-python](https://github.com/xdevplatform/xdk-python), to
support passing a session and reading each response's status and headers.

Each further network module follows the same rule: only that network's
official SDK or API.

### X's rules as floors (decision 12)

Read again on docs.x.com on 16 December 2026: the
[Developer Guidelines](https://docs.x.com/developer-guidelines), the
[restricted use cases](https://docs.x.com/developer-terms/restricted-use-cases),
the [Developer Policy](https://docs.x.com/developer-terms/policy) and the
[Developer Agreement](https://docs.x.com/developer-terms/agreement). The
agreement still says it was last updated on 27 April 2026. X may change
them at any time, so they are read again before each release. If the model
is Grok through the xAI API, xAI's own terms apply as well.

| X's rule | What it means for the modules |
|---|---|
| Reply automatically only to people who engaged first, at most one reply per interaction | `x.floor.engaged_first`, `x.floor.one_reply`. Summons and mentions qualify |
| No automatic replies to random users, and no uninvited mentions | `x.floor.engaged_first`, `x.floor.no_uninvited_mention`. A watch never replies on its own |
| DMs only after the person wrote first, with an easy opt-out | `x.floor.private_after_contact`. The send must answer a private message that this person sent to this account, once per message. An earlier private message is no permission. The opt-out words stop all further messages at once. The words are `conversations.floor.private_opt_out`: stop, unsubscribe, cancel, الغاء, إلغاء, توقف, إيقاف and ايقاف. They are compared after `kazsocial.kernel.text.fold`, and only when the message is the word or starts with it. A sentence that contains the word does not opt the person out. Fold drops invisible format characters, including zero-width characters, the bidi marks U+200E and U+200F, the BOM and the soft hyphen. U+200C (ZWNJ) is dropped with them and is not kept as a joiner, so a phone that prefixes Arabic with U+200F still matches. They apply to every network that has private messages. An organisation may add words. It cannot remove these |
| Storing DM content needs the person's express, informed consent | The text is `conv_interactions.text`. It is kept only with consent that is granted, not withdrawn, for `store_private_text`, and for that same person, or with an expiry a conversations job clears. A foreign key alone is not consent. `memory` keeps a copy only with the same consent |
| No profiling, tracking or monitoring of users without consent; no surveillance | Per-person memory and counters need consent: a notice on first contact, a link to the privacy policy, and "forget me". An account watch is active only while its consent is granted, not withdrawn, for `account_watch`, and for that same person. Whether a public company account may be watched without consent is an open question |
| Do not track, alert on or monitor a protest, rally or community organising meeting | `x.floor.no_sensitive_event`. It applies to every monitor, stream rule, trend watch and spike alert |
| Never infer or store health, negative financial status, political or religious views, ethnicity, sex life or orientation, trade union membership or criminal activity | Memory's sensitive-trait guard covers stated preferences too; nothing is inferred from likes or posts |
| Linking an X user to an identity outside X needs their opt-in | `conversations` makes identity links only with consent |
| Delete or update stored content within 24 hours of a request from X or the account owner, or when it is deleted, protected or suspended on X; delete all X data within 10 business days if API access ends | The X compliance jobs and the forget path meet these times; an alert fires before they are missed |
| No training or fine-tuning of models on X content (only Grok is excepted) | `models` refuses fine-tuning jobs on content from a network module; evaluations may use it, training may not |
| Do not redistribute X content beyond the limits, nor make it public | No real X content in the repository, not even in tests; the simulator uses made-up posts |
| Government use needs the Enterprise tier, and X may refuse it | The Government profile says so before install |
| Label the account as automated, say in the bio who runs it, and link it to a person's account | `x.floor.automated_label`. It passes only when the stored label is `present`. Also `behaviour.automation_disclosure` and `XConnectionPolicy.require_automated_label` |
| Likes, follows and list changes happen only when the signed-in person does them. No auto-like, bulk like, or sold engagement | `x.floor.user_initiated_like`, `x.floor.user_initiated_follow`, `x.floor.user_initiated_list` |
| No automated hiding of replies | `x.floor.user_initiated_hide` |
| After an interaction the person started ends, no follow-up DM or mention without their permission | `x.floor.private_after_contact`, `x.floor.one_reply`, `x.floor.no_uninvited_mention`. X does not say when an interaction ends, so each message is answered once and nothing is sent later |
| Do not share publicly what a person wrote in a DM without their explicit consent | A private message is never answered in public. When `memory` is wired into the flows, what came from a private message never enters a public draft |
| An automated DM that asks for personal information explains how it will be used | For the drafting instructions and the profile notices. Not enforced in code yet |
| Do not display X content in an iframe | The UI renders a post, or uses X's own embed, and does not put the post in an iframe |
| Do not store a location on its own. Keep it only with the post it belongs to | A network module does not split a geotag out of a post |
| Do not ask for or store an X password | Sign-in is OAuth. The vault holds tokens, never a password |
| Show the person the exact text, and any location, before it is published | `x.floor.show_before_send`. The draft and the approval show the text that will be sent |
| An AI reply needs no separate written approval from X when it follows these rules, and it does not impersonate a person | `x.floor.no_impersonation`. The same floors apply, and `x.floor.automated_label` still applies |
| A message to a new follower who did not write first is an unsolicited direct message | `x.floor.private_after_contact`. Not a flow |

### Instagram, WhatsApp and Messenger as floors

Read on 17 December 2026. A page that was not opened in full is marked
unverified. The strict reading is the one in the floor.

Shared contract changes, because the conversations shape was X-shaped:

| Change | Why |
|---|---|
| `conv_accounts.reply_window` | `unknown`, `none` or `timed`. `unknown` refuses a free-form send. `none` means no window applies to the account. `timed` means a null end is a closed window (WhatsApp), not the absence of one. `ConnectedAccount.reply_window` defaults to `unknown`. |
| `conv_threads.reply_window_ends_at` | When a timed window stops a free-form private reply. It is not read on its own. The column is not named for 24 hours. |
| `conv_message_templates`, `MessageTemplateRecord`, `TemplateStatus` | A template the network approved. `approved` requires `approved_at`. The foreign key is `(tenant_id, account_id, network)`, so the template's network is the account's network. |
| `kazsocial_private_send_allowed(window, template_status, now, window_kind=None)` | Was `(window, template_status, now)`. Always true or false. `approved` allows the send. `none` allows a free-form send. `timed` allows one only while `now` is before the end. Anything else, including null, refuses. It does not check opt-in. |
| `kazsocial_template_send_allowed(tenant, account, template)` | Where a send is enforced. True only when that template row belongs to that account and its status is `approved`. A send is not wired, so this function is the rule it must call before it treats a template as allowed. |
| `conversations.floor.reply_window` | The shared floor for that rule. |
| `NetworkCapabilities.public_posts`, `.reply_window`, `.approved_templates` | The network says whether it has a public feed, a reply window, and approved templates. |
| `OutgoingContent.template_id` (`MessageTemplateId`) | The approved template a send uses. |
| `NetworkPort.accept_challenge` | Echo a subscription challenge before the organisation is known. `XNetwork` and `SimulatedNetwork` implement it and raise `NotWired`. |

`publish` stays on `NetworkPort`. Instagram has a public feed
(`CAPABILITIES.public_posts` is true). Messenger and WhatsApp do not
(`public_posts` is false). That is a capability, not a floor. The account id
on the network is
`conv_accounts.external_id`. The details table stores only the extra id:
Instagram `page_id` (empty when there is no Page), WhatsApp
`messaging_account_id`. Messenger's Page id is the external id, so its
details table adds no column. Tokens stay in the vault. There is no official
Python SDK in these modules and no SDK home. The API is HTTP. No unofficial
client and no browser automation.

A private interaction kind is inserted into `conv_private_kinds`. The kind
id is the platform's own id, not `conversations.private_message`. A flow that
names only the shared kind does not match these. An empty interaction kind
matches any registered kind. The deletion trigger handles
`conv_network_deletions` and stores no content copy, so it does not write
text back. Conversations clears the shared rows.

**Instagram.** Pages read: the
[Messenger Platform and IG Messaging API policy](https://developers.facebook.com/docs/messenger-platform/policy-overview)
(updated 28 Sep 2026), the
[Instagram Messaging overview](https://developers.facebook.com/docs/instagram-messaging/overview/)
(updated 28 Sep 2026), and
[Private replies](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/private-replies)
(updated 2 Jul 2026). The Human Agent feature page was read from its
published text (updated 1 Jul 2026). No separate Instagram-only policy page
was found beyond these.

| Rule | Floor |
|---|---|
| Reply only after a person acts. Most actions open 24 hours. The first message after a Click-to-Direct ad may open 7 days | `instagram.floor.engaged_first`, `instagram.floor.standard_window` |
| The human-agent tag lets a person reply manually for 7 days. Automation does not use it | `instagram.floor.human_agent` |
| An app must have a path to a human agent | `instagram.floor.human_escalation` |
| Say that a reply is automated, at the start, after a long gap, and when a person hands the chat to automation. California and Germany are called out on the page | `instagram.floor.disclosure` |
| One private reply to a comment, within 7 days. A live comment only during the broadcast. The conversation continues only after the person answers, and then inside the standard window | `instagram.floor.one_private_reply` |
| News messaging, sponsored messages and one-time notifications are not on the Instagram Messaging API | `instagram.floor.no_news_or_sponsor` |
| Content Publishing, updated 20 Oct 2026. Image, carousel (up to 20, counts as one post), reel (`REELS`) and story (`STORIES`) are published through the API. The Rate Limit section says 100 API-published posts in a 24-hour moving period. The carousel limitations on the same page say 50. A send checks `content_publishing_limit`. JPEG only. No shopping tags and no filters | `instagram.floor.publishing_limit`. Publish is `NetworkPort.publish` with `InstagramPublish` in `extras["instagram_publish"]`: `instagram.publish.image`, `.carousel`, `.reel`, `.story`. The limit is `InstagramPort.publishing_limit` |
| Comment moderation, updated 8 Dec 2026. A public reply, hide, and delete are outward stubs. Do not reply to a hidden comment. Do not reply in public to a live comment. A reply to a reply is attached to the top-level comment | `instagram.floor.no_hidden_reply`, `instagram.floor.no_live_public_reply`. Reply is `NetworkPort.reply`. Delete is `NetworkPort.delete`. Hide is `InstagramPort.hide_comment` |
| A mention in a comment or a caption is delivered by the mentions webhook. Story mentions and story replies are delivered by the messaging webhook. Do not store or cache story-mention media. The mentions edge does not cover stories | `instagram.floor.no_story_media_cache`. Interaction kinds: `instagram.mention.comment`, `instagram.mention.caption`, `instagram.story.mention`, `instagram.story.reply`. A mention reply is `NetworkPort.reply` with `InstagramReply` in `extras["instagram_reply"]` |
| Media and account insights are readable. Story metrics last about 24 hours. That is an API fact, not a floor | `InstagramPort.read_media_insights` and `read_account_insights`. Options `instagram.insights.media` and `instagram.insights.account` |

**WhatsApp.** Pages read: [Service messages](https://developers.facebook.com/docs/whatsapp/conversation-types/)
(updated 4 Nov 2026),
[Get opt-in](https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in/)
(updated 16 Jun 2026), and the
[AI Providers pricing policy](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers.md)
(terms updated 15 Jan 2026; the page notes a UK update on 15 Dec 2026).
The Business Messaging Policy was opened on 17 Dec 2026 at
https://whatsappbusiness.com/policy/ (business.whatsapp.com/policy redirects
there). Last updated 23 Sep 2026. The opt-in, 24-hour window, approved
template, stop, impersonation, escalation, data, sensitive identifiers,
health, forwarding, prohibited use and government rules below are from that
page. The Commerce section of the same page says a catalog must follow the
Meta Commerce Policy. That policy's own page was not opened: unverified, and
no commerce feature is declared. Policy enforcement (updated 21 May 2026)
describes penalties. It adds no send rule.

| Rule | Floor |
|---|---|
| Opt-in before a send. A customer message is not opt-in for a later proactive message | `whatsapp.floor.opt_in` |
| A free-form service message only inside the customer service window. A message or a call opens 24 hours and resets when the person messages or calls again | `whatsapp.floor.customer_window` |
| Outside the window, only a template the network approved | `whatsapp.floor.template_approved` |
| Honour a stop, including one made off WhatsApp. The shared opt-out words also apply | `whatsapp.floor.opt_out` |
| AI Providers may offer a general-purpose assistant only where Meta is legally required to allow it. Whether a self-hosted business agent is an AI Provider is not settled on the page. KazSocial does not offer a general-purpose assistant. A business answering its own customers, with opt-in, inside the window or by an approved template, is the service-message case | `whatsapp.floor.no_general_assistant` |
| Do not impersonate another business | `whatsapp.floor.no_impersonation` |
| Automation inside the window needs a prompt path to a person: in-chat transfer, phone, email, web, a store, or a support form | `whatsapp.floor.human_escalation` |
| Data from WhatsApp, other than the thread, is used only to message that person. Do not ask for a full card, account or identity number. No health information where the law forbids it. Do not forward one customer's chat to another | `whatsapp.floor.data_for_messaging`, `whatsapp.floor.no_sensitive_identifiers`, `whatsapp.floor.no_health`, `whatsapp.floor.no_forward_chat` |
| Section 4 prohibits listed organisations, activities and goods. Section 5 is the narrow country exception | `whatsapp.floor.prohibited_use` |
| A government entity uses a Solution Provider. Political parties, campaigns, law enforcement, the military and intelligence are prohibited | `whatsapp.floor.government_use` |

**Messenger.** The same policy page as Instagram, read in full. Private
replies on that page: one message within 7 days of a comment or a visitor
post. One-time notification, news messaging and sponsored messages are
Messenger features. The 30-second rule is for bots submitted as automated,
not hybrid and not the Get Started button.

| Rule | Floor |
|---|---|
| Reply only after a person acts. Most actions open 24 hours. The first message after a Click-to-Messenger ad may open 7 days | `messenger.floor.engaged_first`, `messenger.floor.standard_window` |
| The human-agent tag is a person, manually, for 7 days | `messenger.floor.human_agent` |
| Disclosure, as on Instagram | `messenger.floor.disclosure` |
| An automated bot answers within 30 seconds | `messenger.floor.respond_quickly` |
| One private reply within 7 days of a comment or a visitor post | `messenger.floor.one_private_reply` |
| One follow-up after the person asks. The token is used once and expires within a year | `messenger.floor.one_time_notice` |
| Messenger has no public feed. That is `CAPABILITIES.public_posts` false, not a floor | |

## X tables, table by table

Decided 16 Dec 2026, and corrected the same day before any merge. Where this
section and the owner's corrections differ, the corrections win. A post or a
person that reached the account is a conversations row. An `x_` table remains
only for what X alone has. The same post is never stored in both
for one account. `x_posts` is unique on `(tenant_id, x_account_id, x_post_id)`,
`x_account_id` is required, and deleting the account deletes the row.
`XContentRecordsPort.save_post` is the only writer of `x_posts`. It stores a
quoted post or a thread post that is not itself an interaction, and it
refuses a post that is already an interaction for that account. When a stored
quote later arrives as an interaction, the service that stores the
interaction deletes the `x_posts` row in the same transaction. For a mention,
that service is `XMentionService.ingest`. Nothing queries `x_posts` by author.
The inbox and the interaction list are `conversations`: `InboxService` and
the resources `inbox` and `mentions`. Sending a reply or a quote is
`flows.reply_now` and `flows.quote_now`, because flows can ask the governor
and can read the draft. Conversations cannot ask the governor.
`x_account_id` on every other `x_` table points at `x_account_details`.
Only that table references `conv_accounts`, on `(tenant_id, id, network)`,
and `network` can only be `x.network`. Conversations
sits below behaviour, the agent and `networks.x`, so `conv_drafts` cannot
reference `personas`, `agent_runs` or `x_posts`. 10d adds
`agent_runs.draft_id`. A reply or quote that is not an interaction is an id
in `conv_draft_versions.extras`, not a foreign key.

| Table | Decision | Why |
|---|---|---|
| `x_apps` | Keep | An organisation's own X app: client id, secret references, plan. |
| `x_accounts` | Replace the shared part | Handle, display name, status and workspace are `conv_accounts`. What X alone has (app, sign-in kind, scopes, automated label, managing account, protected, verified type) stays in `x_account_details`, keyed by the connected account. |
| `x_tokens` | Keep | Vault references for X access and refresh tokens. `x_account_id` points at `x_account_details`. |
| `x_auth_attempts` | Keep | Short-lived X sign-in: state hash and the PKCE verifier reference. |
| `x_monitors` | Limit | See point F. Kind `account` stays, only with consent. Kinds `competitor` and `list` go. `fetch_via` `list` goes. `fetch_via` `timeline` is only for kind `account`. |
| `x_stream_rules` | Keep, and limit the value | A filtered-stream rule registered with X. The same person operators and the same sensitive-event floor as a monitor. |
| `x_webhook_subscriptions` | Keep | The webhook id and CRC time X assigns. |
| `x_quota_ledger` | Keep | X's own quota window. This is `x.quota_used`, not a shared metric. |
| `x_usage_snapshots` | Keep | X's project cap and the day's use. |
| `x_compliance_jobs` | Keep | An X compliance job id and whether its results were applied. |
| `x_posts` | Keep only what is not an interaction | A post aimed at the account is `conv_interactions`. `x_posts` remains for a quoted post or a thread post that is not itself an interaction. `author_x_user_id` and `author_handle` stay only so that one post can be shown with its author, and they are deleted with the post. They are not a history of the person, and the author index is dropped. See point F. |
| `x_mentions` | Replace | The mention is `conv_interactions` of kind `conversations.mention`. Triage status, priority and the assignee are `conv_inbox_items`. |
| `x_threads` | Keep | The order of an X thread the account publishes. The text of each item is a draft. |
| `x_drafts` | Replace | `conv_drafts`. The link to the agent run is added in 10d, on `agent_runs`, not here. |
| `x_draft_versions` | Replace | `conv_draft_versions`. X-only fields go in `extras`. |
| `x_thread_items` | Keep | Position in the thread. The wording is the draft. |
| `x_media` | Keep | X upload state: media key, processing, alt text, expiry. The file itself is `media_objects`. |
| `x_polls` | Keep | Options, duration and the results X reports. The options text is the draft version's `extras` when it is still a draft; the published poll row is X's result. |
| `x_publications` | Replace | `conv_publications`. Outbound direct messages and outbound X Chat messages are publications, not interactions. |
| `x_dm_conversations` | Replace | `conv_threads` with private visibility. Archived and blocked become `conv_threads.status` in 10e. The participant list is not stored. |
| `x_dm_events` | Replace the message, drop join and leave | An inbound message is `conv_interactions` of kind `conversations.private_message`. An outbound message is `conv_publications`. Join and leave events name people and are dropped. |
| `x_chat_conversations` | Replace the conversation, keep the encryption flag | The conversation is `conv_threads`. `encrypted` stays on `x_chat_state`, keyed by the thread. Status joins `conv_threads.status`. No participant list and no message text. |
| `x_chat_messages` | Replace | Inbound is `conv_interactions`, private. Outbound is `conv_publications`. Encryption state is `x_chat_state`, not a second copy of the text. |
| `x_lists` | Keep the list, not its owner id | An X List the account owns: X's list id, name, private flag, member count. `owner_x_user_id` is dropped because the connected account is already the row's account. Members are not stored. |
| `x_list_members` | Remove | See point F. Members are read live from X and not stored. That read stays the option `x.workflow.lists.members`, off in every profile until X answers. |
| `x_spaces` | Keep, without the hosts | An X Space: id, state, schedule, participant count. `host_x_user_ids` is dropped. Hosts are read live, the same open question as list members, and that read stays off in every profile. |
| `x_communities` | Keep | An X Community the account joined: id, name, access, joined. |
| `x_bookmarks` | Keep | Posts the connected account bookmarked. A post id, not a person. |
| `x_likes` | Limit | See point F. The account's own likes only. Counts of a published post stay on `x_post_metrics`. |
| `x_follow_snapshots` | Remove | See point F. The total already lives on `x_user_metrics.followers`. |
| `x_account_activity_events` | Keep | X's delivery envelope until it has been turned into an interaction. `payload` is deleted once the interaction exists. |
| `x_post_metrics` | Keep | Counts X reports for a post the account published, including the like count. No person id. |
| `x_user_metrics` | Limit | See point F. |
| `x_trends_snapshots` | Keep | Trends for a place. No person. The sensitive-event floor applies to a trend watch. |
| `x_community_notes` | Keep | A Community Note on a post: X's note id, status, summary. Deleted when X deletes the note. |
| `x_monitor_matches` | Limit | See point F. Withdrawing the consent of an account watch deletes its matches and the posts it stored. |
| `x_inbox_items` | Replace | `conv_inbox_items`. |

### The connected account

`XAccountRecord` is ``x_account_details`` and matches that table.
`workspace_id`, the X user id, the handle, the display name and
`connected_at` stay on `conv_accounts`. `x_status` and
`conv_accounts.status` are written in one transaction. `token_failed` goes
with `needs_reauth`. `suspended` and `locked` go with `restricted`. The
governor reads only `conv_accounts.status`.

`automated_label` is `present`, `absent` or `unknown`, and it starts as
`unknown`. A state other than `unknown` requires `label_checked_at`.
`x.floor.automated_label` passes only when the state is `present`.

Fields that are not columns of this table:

| Field | Where it lives |
|---|---|
| `intake_mode` | Not one column. Arrival is `x_monitors.fetch_via`, `x_stream_rules` and `x_webhook_subscriptions`. |
| `is_default` | Not stored. An action names its account. |
| `checked_at` | `label_checked_at` is when the automated label was checked. Capability checks stay on `x_apps.capabilities_checked_at`. |
| `mentions_cursor` | Not a column of the account, and not `x_monitors.since_id`. `x_monitors` has no kind for mentions. Every polled stream uses `conv_intake_cursors`: one row per connected account and per stream (`mentions`, `private_messages`, and each other network's streams). The row holds the opaque cursor text, `last_polled_at`, `last_error_code` and `receive_via` (`polling`, `stream` or `webhook`). Unique on `(tenant_id, account_id, stream)`. The cursor moves only in `ConversationStorePort.advance_intake`, in the same transaction that stores the interactions that read covered. An empty batch may advance it, because a read that found nothing still covered that range. Deleting the account deletes the row. |
| `auth_kinds` | One `auth_kind`: `oauth2_pkce` or `oauth1a`. Signing a request stays `XAuthKind`. |
| `XAccountStatus` | Not a column. It was the shared status and the X-only status in one list. |

### Point F: rows that can name a person who did not agree

X's rule is "no profiling, tracking or monitoring of users without consent"
(above, "X's rules as floors"). A like, follow or list change is allowed only
when the signed-in person does it. `x.floor.no_sensitive_event` applies to
every monitor, stream rule, trend watch and spike alert: no tracking, alerting
or monitoring of a protest, a rally or a community organising meeting.

| Table | X rule | Consent | What happens |
|---|---|---|---|
| `x_monitors` kind `account` | Watching a named person is monitoring. It is allowed only with that person's consent. | The row references `conv_people` and `consent_records`. A foreign key is not enough: the record must be granted, not withdrawn, for purpose `account_watch`, and its subject must be that same person. The database refuses any other record. | Kept. It alerts and drafts. A person sends. It never replies on its own. It can be active only while that consent is valid. Withdrawing consent stops the watch and deletes its matches and the posts only it stored. |
| `x_monitors` kind `competitor` | A competitor is a named account compared with one's own. That is monitoring without consent. | No consent model is kept for it. | Removed, with `XMonitorSpec.competitor` and `x.workflow.monitor.competitor`. |
| `x_monitors` kind `list` and `fetch_via` `list` | A list watch follows the members. The members are people. | No stored member list is allowed. | Removed. `fetch_via` `timeline` remains only for kind `account`. |
| `x_monitors` query and `x_stream_rules.value` | `from:`, `to:`, `@name`, `list:` and the same operators name a person. | Allowed only when the named person is the connected account, or a person with the same consent record as an account watch. | Any other value is refused. Brand, keyword, hashtag, cashtag, domain, trend and news queries that do not name a person stay. |
| Volume and share of voice | A brand or keyword total is not a profile of a person. | No person is stored, so no consent record. | Kept for brand and keyword monitors, as totals. No user id, no handle and no post id on those totals. `x_monitors.matched_count` is the volume. Share of voice compares two volumes. |
| `x_monitor_matches` | A brand-mention match stores a post id, not a user id. | No consent record, because no person is stored. Joining the match to an author is not allowed. | Kept for a monitor of a remaining kind. An account watch's matches are deleted when its consent is withdrawn. |
| `x_follow_snapshots` | No rule allows a list of who followed or unfollowed. The account's own total is already `x_user_metrics.followers`. | No other person is stored. | The table is removed. `x.workflow.metrics.follower_snapshot` and `x.workflow.metrics.follower_changes` read `x_user_metrics` for the connected account. The change is the later `followers` total minus the earlier one. The changes option is retitled, and it no longer returns who. |
| `x_list_members` | The list-change floor allows the signed-in person to change a list. It does not allow a stored list of those people. | Would name other people. | Removed. `x.workflow.lists.members` reads them live and stores nothing. `x.workflow.lists.sync` is removed because it would store them. The live read stays declared and off in every profile until X answers. |
| `x_likes` | A like is allowed when the signed-in person does it. Another person's like is monitoring. | The kept row is the account's own action and stores a post id, not a person. | `direction` and `x_user_id` are dropped. The like count of a published post stays on `x_post_metrics`. |
| `x_user_metrics` | The account's own counts are not a profile of someone else. | No other person is stored. | `x_user_id` must be the connected account's own id. Any other user id is refused. |
| `x_posts.author_x_user_id` and `author_handle` | The author of a quote is a person. Storing them so the quote can be shown with the reply is not a watch. An index on the author is a directory of people. | No consent record. The columns are deleted with the post, and nothing queries by author. | Kept on a quote or a thread post that is not an interaction. The index `x_posts_author_x_user_id_idx` is dropped. |
| `x_spaces.host_x_user_ids` | The hosts are people. A stored list of them is monitoring. | Would name other people. | Dropped. Hosts are read live and not stored. That read is the same open question as list members, and it stays off in every profile. |
| One post opened by its link | The member asks for a draft of one post. That is not a monitor and not a history of the author. | Nothing about the author is stored. | No table. 10d declares `x.workflow.draft.from_link`. It stays off in every profile until X answers. |

### Where a row goes when it is not an `x_` table

1. **Private text.** Inbound direct-message text and inbound X Chat text are
   `conv_interactions.text` with private visibility. The row also has
   `consent_record_id` and `text_expires_at`. The database refuses a private
   row with non-empty text unless it has valid consent or an unexpired
   expiry. Valid consent is a `consent_records` row with `granted`, no
   `withdrawn_at`, purpose `store_private_text`, subject kind
   `audience_person`, and `subject_key_hash` equal to that person's digest.
   A foreign key alone does not prove it. A refused record, a withdrawn
   record, another person, another purpose, or a person with no digest is
   refused. The cap is 30 days from the earlier of `received_at` and
   `now()`, on insert and on update. `received_at` may not be later than
   `now()` plus 5 minutes. A private row's `received_at` cannot be moved.
   The setting `conversations.private_text.max_days` on `tenant_settings`
   may set a shorter cap. A larger number still means 30 days. A value
   that cannot be read means 30 days, and it does not raise.
   An interaction's visibility cannot change from private to public. A
   thread's visibility cannot change while it has interactions. A private
   thread cannot become public even when it has none. A kind in `conv_private_kinds` requires private
   visibility. A network registers another kind by inserting it. An
   interaction has the visibility of its thread. When
   `deleted_on_network_at` is set, the text is cleared, public or private.
   `conv_people.subject_key_hash` is a keyed HMAC of the network and
   `external_user_id` together. The account id is not an input, so the same
   person on two connected accounts of one tenant has the same digest. The
   key is a vault secret. The database never sees it.
   `conversations.people.subject_digest` is the stub that computes it.
   The consent check is `kazsocial_private_text_consented` in privacy, and the
   shorter cap is `kazsocial_tenant_setting_int` in tenancy. A module does not
   select another module's table.
   Key rotation recomputes every digest of the tenant and every
   `audience_person` consent hash in one transaction. A null digest is not
   valid consent, so private text that has no unexpired expiry is cleared
   before a digest is removed. Changing a digest, or moving a row to another
   person, clears text that would otherwise be left without valid consent.
   Withdrawing consent (`withdrawn_at` set, or `granted` set to false) or
   deleting the record clears every text that cites it, including text
   that still has an unexpired expiry. A withdrawal is the person saying
   stop. On a later update, when the expiry has passed or the consent is
   gone, the guard clears the text and lets the update through. It raises
   only when the update itself writes text without a right to keep it.
   `conversations.job.clear_expired_private_text` clears only expired rows.
   A read of one expired row clears that row, so the text is not returned
   and does not stay for a later select. The expiry is
   `kazsocial_private_text_max_age`, not a fixed day. A setting of 0 stores
   the interaction with empty text, and intake still succeeds. A missing
   expiry uses the cap. A longer request is shortened to it. A shorter
   request is kept.
   `ConversationStorePort.release_interaction_text` clears one private
   interaction unless consent is valid. It does not touch a public row.
   An expiry alone does not keep the private text. Flows ask
   for that release when a reply is handled or refused. Intake asks for
   it when the work will not be retried. A model failure does not, so the
   retry still has the text. An unknown send keeps the text until the cap.
   A dismissal asks for it too.
2. **Outbound direct messages and outbound X Chat messages** are not
   interactions. They are `conv_publications` of the draft that was sent.
   The text is `conv_draft_versions.text`, which the organisation wrote.
   It is kept for as long as the organisation's retention rule for `drafts`
   keeps the version, and the publication is kept under `published`. There
   is no 30-day cap on it. Forgetting the person clears the inbound private
   text, expiry or not, and does not delete the draft version or the
   publication. The organisation's words stay. Inbound messages stay
   interactions.
3. **The draft's agent and persona.** No agent or behaviour table links to a
   draft today. 10d adds `agent_runs.draft_id`, a foreign key to
   `conv_drafts (tenant_id, id)`, set null when the draft is deleted.
   `agent_runs.persona_id` already names the persona, so the draft does not.
4. **Reply and quote targets.** There is no `x_posts.draft_id`. That column
   would allow one draft per post, and a quoted post that is an interaction
   has no `x_posts` row. When the target is an interaction, the draft uses
   `conv_drafts.in_reply_to_id`. Otherwise `reply_to_x_post_id` and
   `quote_x_post_id` are kept in `conv_draft_versions.extras`, so two drafts
   can quote one post and a reply to a watched post can still be sent.
5. **Archived and blocked.** `conv_threads.status` is `open`, `archived` or
   `blocked`. Direct-message and X Chat conversation status live there.
   `last_event_at` and `last_message_at` are `conv_threads.last_activity_at`.
   Only `encrypted` stays on `x_chat_state`, keyed by the thread.

### Columns that leave an `x_` table

Every column below is named. `id`, `tenant_id`, `created_at`, `updated_at`
and `x_account_id` are the row's own identity. On a replaced table they
become the destination row's id, tenant, timestamps and account, and they
are not repeated below. A column that is not in this list stays on the
`x_` table named in the decision above, or on `x_account_details` for the
X-only account fields.

| From | Column | Where it goes |
|---|---|---|
| `x_accounts` | `workspace_id` | `conv_accounts.workspace_id`. |
| `x_accounts` | `x_user_id` | `conv_accounts.external_id`. |
| `x_accounts` | `handle` | `conv_accounts.handle`. |
| `x_accounts` | `display_name` | `conv_accounts.display_name`. |
| `x_accounts` | `profile_image_url` | Dropped. `conv_accounts` has no image URL, and the file is not kept. |
| `x_accounts` | `status` | `conv_accounts.status`. Token failure, suspension and a lock stay on `x_account_details.x_status`. |
| `x_accounts` | `connected_at` | `conv_accounts.connected_at`. |
| `x_posts` | `raw` | Dropped. Nothing reads the unparsed payload. |
| `x_posts` | `body_folded` | Dropped. The fold is derived. |
| `x_posts` | `entities` | Dropped. X's payload, not a second copy. |
| `x_posts` | `referenced` | Dropped. The reply and quote ids that stay are the dedicated columns. |
| `x_posts` | `source` | Dropped. How the row was fetched is not the post. |
| `x_posts` | `possibly_sensitive` | Dropped. A quote does not keep a separate sensitivity flag. |
| `x_mentions` | `post_id` | The interaction. |
| `x_mentions` | `status` | `conv_inbox_items.status`. |
| `x_mentions` | `priority` | `conv_inbox_items.priority`. |
| `x_mentions` | `assigned_to` | `conv_inbox_items.assignee_id`. |
| `x_mentions` | `received_via` | Dropped. How X delivered it is the intake cursor. |
| `x_mentions` | `triaged_at` | Dropped. That time is the flow run. |
| `x_mentions` | `ignored_reason` | Dropped. The reason is the flow run. |
| `x_drafts` | `thread_id` | `x_thread_items` already names the draft. Not copied onto `conv_drafts`. |
| `x_drafts` | `kind` | `conv_drafts.action`. |
| `x_drafts` | `status` | `conv_drafts.state`. |
| `x_drafts` | `reply_to_x_post_id` | `conv_drafts.in_reply_to_id` when the target is an interaction. Otherwise `reply_to_x_post_id` in `conv_draft_versions.extras`. |
| `x_drafts` | `quote_x_post_id` | `quote_x_post_id` in `conv_draft_versions.extras`. Not a foreign key, so two drafts can quote one post. |
| `x_drafts` | `mention_id` | The interaction the draft replies to. |
| `x_drafts` | `persona_id` | Dropped from the draft. The persona is `agent_runs.persona_id` on the run that 10d links to the draft. |
| `x_drafts` | `agent_run_id` | Dropped from the draft. 10d adds `agent_runs.draft_id`. |
| `x_drafts` | `author_kind` | `conv_draft_versions.by_agent`. |
| `x_drafts` | `author_member_id` | `conv_drafts.created_by`. |
| `x_drafts` | `current_version` | `conv_drafts.current_version`. |
| `x_drafts` | `scheduled_for` | Scheduling. Not a conversations column. |
| `x_drafts` | `language` | `conv_draft_versions.language`. |
| `x_drafts` | `sensitive` | `conv_draft_versions.extras`. |
| `x_drafts` | `campaign_id` | Scheduling. Not a conversations column. |
| `x_drafts` | `workspace_id` | The account's workspace. Not copied onto the draft. |
| `x_draft_versions` | `version` | `conv_draft_versions.number`. |
| `x_draft_versions` | `body` | `conv_draft_versions.text`. |
| `x_draft_versions` | `body_folded` | Dropped. The fold is derived. |
| `x_draft_versions` | `media_ids` | `x_media`, which already points at the draft version. |
| `x_draft_versions` | `author_kind` | `conv_draft_versions.by_agent`. |
| `x_draft_versions` | `author_member_id` | `conv_draft_versions.written_by`. |
| `x_draft_versions` | `agent_run_id` | Dropped from the version. The run points at the draft. |
| `x_draft_versions` | `weighted_length` | `conv_draft_versions.extras`. |
| `x_draft_versions` | `moderation_result_id` | `conv_draft_versions.extras`. |
| `x_draft_versions` | `change_note` | `conv_draft_versions.note`. |
| `x_publications` | `draft_id` | `conv_publications.draft_id`. |
| `x_publications` | `effect_id` | `conv_publications.effect_id`. |
| `x_publications` | `x_post_id` | `conv_publications.external_id`. |
| `x_publications` | `thread_id` | Dropped. The order stays on `x_thread_items`. |
| `x_publications` | `kind` | `conv_publications.action`. An outbound direct message uses this action and is not an interaction. |
| `x_publications` | `published_at` | `conv_publications.published_at`. |
| `x_publications` | `published_by_kind` | Dropped. Who published is the member on the effect. |
| `x_publications` | `approval_request_id` | Dropped from the publication. Approval is the governor's request. |
| `x_publications` | `owned` | Dropped. `conv_publications` is already what the account sent. |
| `x_publications` | `deleted_at` | `conv_publications.state` `deleted`. |
| `x_publications` | `deleted_by` | Dropped. Who deleted it is the effect. |
| `x_dm_conversations` | `dm_conversation_id` | `conv_threads.external_id`. |
| `x_dm_conversations` | `kind` | Dropped. Group versus one-to-one cannot be kept without the member list, and the list is not stored. |
| `x_dm_conversations` | `participant_x_user_ids` | Dropped. A stored list of people. People who wrote are interactions. |
| `x_dm_conversations` | `status` | `conv_threads.status` (`open`, `archived`, `blocked`), added in 10e. |
| `x_dm_conversations` | `last_event_at` | `conv_threads.last_activity_at`. |
| `x_dm_events` | `conversation_id` | `conv_interactions.conversation_id` when inbound. The publication's draft names the thread when outbound. |
| `x_dm_events` | `dm_event_id` | `conv_interactions.external_id` when inbound, `conv_publications.external_id` when outbound. |
| `x_dm_events` | `event_type` | `message_create` is the message. `participants_join` and `participants_leave` are dropped: they name who joined or left. |
| `x_dm_events` | `sender_x_user_id` | The interaction's person when inbound. The connected account when outbound. Not a separate column. |
| `x_dm_events` | `direction` | Dropped as a column. Inbound is an interaction. Outbound is a publication. |
| `x_dm_events` | `body` | `conv_interactions.text` when inbound, under the consent rule above. The draft version's text when outbound. |
| `x_dm_events` | `attachments` | `media_objects`. |
| `x_dm_events` | `x_created_at` | `conv_interactions.occurred_at`, or `conv_publications.published_at` when outbound. |
| `x_dm_events` | `effect_id` | `conv_publications.effect_id` for an outbound message. |
| `x_dm_events` | `deleted_at` | `conv_interactions.deleted_on_network_at`, or publication state `deleted`. |
| `x_chat_conversations` | `x_conversation_id` | `conv_threads.external_id`. |
| `x_chat_conversations` | `kind` | Dropped, for the same reason as a direct-message `kind`. |
| `x_chat_conversations` | `participant_x_user_ids` | Dropped. A stored list of people. |
| `x_chat_conversations` | `encrypted` | `x_chat_state`, keyed by the thread. |
| `x_chat_conversations` | `status` | `conv_threads.status`, the same column as direct messages. |
| `x_chat_conversations` | `last_message_at` | `conv_threads.last_activity_at`. |
| `x_chat_messages` | `conversation_id` | `conv_interactions.conversation_id` when inbound. The publication's draft names the thread when outbound. |
| `x_chat_messages` | `x_message_id` | The interaction's or the publication's `external_id`, by direction. |
| `x_chat_messages` | `sender_x_user_id` | The interaction's person when inbound. The connected account when outbound. |
| `x_chat_messages` | `direction` | Dropped as a column. Inbound is an interaction. Outbound is a publication. |
| `x_chat_messages` | `body` | The interaction text, under the consent rule, or the draft text when outbound. |
| `x_chat_messages` | `x_created_at` | `occurred_at` or `published_at`, by direction. |
| `x_chat_messages` | `effect_id` | `conv_publications.effect_id` when outbound. |
| `x_chat_messages` | `deleted_at` | `deleted_on_network_at`, or publication state `deleted`. |
| `x_lists` | `owner_x_user_id` | Dropped. The list row already names the connected account. Another owner would be a person. |
| `x_list_members` | `list_id` | Dropped with the table. |
| `x_list_members` | `x_user_id` | Dropped. The member is a person and is not stored. |
| `x_list_members` | `added_at` | Dropped with the member. |
| `x_list_members` | `removed_at` | Dropped with the member. |
| `x_list_members` | `added_by_kazsocial` | Dropped. A list change is the signed-in person's effect, not a stored membership. |
| `x_spaces` | `host_x_user_ids` | Dropped. Hosts are people. They are read live and not stored. |
| `x_likes` | `direction` | Dropped. Only the connected account's own like remains. |
| `x_likes` | `x_user_id` | Dropped. The account is `x_account_id`. Another user id would be who liked. |
| `x_follow_snapshots` | `kind` | Dropped with the table. The total is `x_user_metrics.followers`. |
| `x_follow_snapshots` | `taken_at` | Dropped with the table. `x_user_metrics.taken_at` is the time of the total. |
| `x_follow_snapshots` | `total` | Dropped with the table. It repeats `x_user_metrics.followers`. |
| `x_follow_snapshots` | `media_object_id` | Dropped. It held the list of who. |
| `x_follow_snapshots` | `added_count` | Dropped. The change is the difference of two `x_user_metrics` totals. |
| `x_follow_snapshots` | `removed_count` | Dropped, for the same reason. |
| `x_inbox_items` | `workspace_id` | The account's workspace. `conv_inbox_items` has no workspace column. |
| `x_inbox_items` | `kind` | The interaction's kind. |
| `x_inbox_items` | `status` | `conv_inbox_items.status`. |
| `x_inbox_items` | `source_id` | The interaction. |
| `x_inbox_items` | `assignee_member_id` | `conv_inbox_items.assignee_id`. |
| `x_inbox_items` | `snoozed_until` | `conv_inbox_items.snoozed_until`. |
| `x_inbox_items` | `received_at` | `conv_inbox_items.received_at`. |
| `x_inbox_items` | `mention_id` | The interaction. |
| `x_inbox_items` | `dm_event_id` | The interaction. |
| `x_inbox_items` | `chat_message_id` | The interaction. |
| `x_inbox_items` | `monitor_match_id` | Dropped from the inbox. A match is not an interaction, and the inbox points at one interaction. |
| `x_inbox_items` | `community_note_id` | Dropped from the inbox. The note stays on `x_community_notes`. |
| `x_inbox_items` | `author_x_user_id` | The interaction's person. |
| `x_inbox_items` | `labels` | `conv_inbox_items.labels`. |
| `x_inbox_items` | `handled_at` | Dropped. The flow run has the time. |
| `x_inbox_items` | `handled_by` | `conv_inbox_items.assignee_id`. |

### Where the draft and publication features go

`x_drafts`, `x_draft_versions` and `x_publications` are `conv_drafts`,
`conv_draft_versions` and `conv_publications`. Reply and quote targets that
are not interactions are `reply_to_x_post_id` and `quote_x_post_id` in
`conv_draft_versions.extras`. The allowed keys are `XDraftExtra` in
`networks.x`. What every network needs lives in conversations. What only X
has stays in `networks.x`. Writing with the agent lives in flows, because
flows can ask the agent and conversations cannot.

| Old home | New home |
|---|---|
| `x.workflow.table.drafts` | `conversations.table.drafts` |
| `x.workflow.table.draft_versions` | `conversations.table.draft_versions` |
| `x.workflow.table.publications` | `conversations.table.publications` |
| `x.workflow.draft.list`, API `GET /v1/drafts` | `conversations.draft.list` |
| `x.workflow.draft.get`, API `GET /v1/drafts/{id}` | `conversations.draft.get` |
| `x.workflow.draft.create`, API create | `conversations.draft.create` |
| `x.workflow.draft.revise`, API update | `conversations.draft.edit` |
| `x.workflow.draft.versions`, API `drafts/{id}/versions` | `conversations.draft.versions` (this is the history) |
| `x.workflow.draft.restore`, API action `restore` | `conversations.draft.restore` |
| `x.workflow.draft.submit`, API action `submit` | `conversations.draft.submit` |
| `x.workflow.draft.schedule`, API action `schedule` | `conversations.draft.schedule` |
| `x.workflow.draft.unschedule`, API action `unschedule` | `conversations.draft.unschedule` |
| `x.workflow.draft.discard` | `conversations.draft.withdraw` |
| API `DELETE /v1/drafts/{id}` | `conversations.draft.delete`. The publication and the agent run stay. |
| `x.workflow.publish.draft`, API action `publish` | `conversations.draft.publish` records it. `x.workflow.publish.post` still sends on X. |
| `x.workflow.publish.get`, `x.workflow.publish.list`, API `publications` | `conversations.publication.get` and `conversations.publication.list` |
| API actions `delete-on-x`, `edit-on-x`, `check-outcome` | Stay. `x.workflow.publish.delete`, `x.workflow.publish.edit`, `x.workflow.publish.reconcile`. |
| API action `preview`, `x.workflow.publish.preview` | Stays. It is how the post will look on X. |
| API action `check` | Stays as the X checks (`x.workflow.publish.length_check` and the other checks). |
| API action `redraft`, `x.workflow.draft.generate` | `flows.draft_from_brief` |
| `x.workflow.draft.generate_thread` | `flows.draft_thread` |
| `x.workflow.draft.variants` | `flows.draft_variants` |
| `x.workflow.draft.translate` | `flows.translate_draft` |
| `x.workflow.draft.native_import`, `x.workflow.draft.native_save` | Stay. They are X's own drafts. |
| `x.workflow.draft.from_link` | New. Off in every profile until X answers. |
| Port `save_draft`, `draft`, `drafts`, `save_draft_version`, `draft_versions` | `ConversationStorePort` create, get, versions. |
| Port `save_publication`, `publication`, `publications`, `set_publication_state` | `ConversationStorePort.record_publication` and `set_publication_state`. |

The signatures keep every parameter and every result of the method they
replaced. A full draft record is `Draft`, loaded again with
`conversations.draft.get`. A version is `DraftVersion`.

| Method | What changed, and why |
|---|---|
| `flows.draft_from_brief` | `ConnectedAccountId` and `DraftBrief` (topic, language, points, links, persona, knowledge). Returns `DraftId`. The old `as_thread` flag is `flows.draft_thread`. |
| `flows.draft_thread` | Same brief. Returns one `DraftId` per post. The old method returned one X thread record. |
| `flows.draft_variants` | `draft_id` and `count` (default 3). Returns the new versions. |
| `flows.translate_draft` | `draft_id` and `language`. Returns the new version. |
| `flows.reply_now`, `flows.quote_now` | The interaction and the `draft_id` of the approved wording. A template is copied into that draft first. Returns `EffectResult`. |
| `conversations.draft.submit` | Returns the approval request id. |
| `conversations.draft.create` | Returns the `Draft`. Account, action and author are on it. Network-only fields are `extras`. |
| `conversations.draft.edit`, `restore` | Return the `DraftVersion`. |
| `conversations.draft.list` | Keeps the state filter. |
| `conversations.publication.list` | Keeps the state filter. |
| `conversations.draft.publish` | Returns `PublicationId`. The send result stays on the method that sends. |
| `conversations.inbox.list`, `counts` | Keep `workspace_id`. The inbox table has no workspace column, so the service uses that workspace's accounts. |
| `conversations.inbox.add` | Returns the `InboxItem`. Kind, source and author are the interaction. |

### Where the direct-message and X Chat features go

`x_dm_conversations`, `x_dm_events`, `x_chat_conversations` and
`x_chat_messages` are gone. A conversation is `conv_threads`. An inbound
message is `conv_interactions`. An outbound message is `conv_publications`.
`x_chat_state` keeps `encrypted`, keyed by the thread. A participant list
is not stored. Join and leave events are not stored.

| Old home | Signature that was kept | New home |
|---|---|---|
| `x.workflow.table.dm_conversations` | the table | `conversations.table.threads` |
| `x.workflow.table.dm_events` | the table | `conversations.table.interactions` inbound, `conversations.table.publications` outbound |
| `x.workflow.table.chat_conversations` | the table, except `encrypted` | `conversations.table.threads` and `x.workflow.table.chat_state` |
| `x.workflow.table.chat_messages` | the table | the same split as DM events |
| `x.workflow.dm.poll` | `(ctx, account_id) -> int` | Stays. It fetches from X. |
| `x.workflow.dm.ingest` | `(ctx, account_id, event: XDmEvent) -> InteractionId \| None` | Stays. The old record was the dropped table. The result is the interaction. |
| `x.workflow.dm.conversation` | `(ctx, conversation_id, page) -> PageOf[ThreadMessage]` | `conversations.thread.read`. One message is an interaction or a publication. |
| Port `dm_conversation` | `(ctx, conversation_id) -> Conversation` | `conversations.thread.get` |
| API `GET /v1/dm-conversations` and `GET /v1/x-chat/conversations` | list and get | `conversations.thread.list` and `conversations.thread.get` |
| API action `close` | `(ctx, conversation_id) -> None` | `conversations.thread.archive` |
| API action `assign` | unchanged | `conversations.inbox.assign` |
| `x.workflow.dm.draft_reply` | `(ctx, conversation_id) -> DraftId` | `conversations.thread.draft_reply`. The draft record is `conversations.draft.get`. |
| `x.workflow.dm.reply` and `x.workflow.chat.reply` | `(ctx, conversation_id, draft_id) -> EffectResult` | `flows.reply_private`. The old message text is the draft. |
| `x.workflow.dm.send` | `(ctx, account_id, person_id, draft_id) -> EffectResult` | `flows.send_private`. Only after the person wrote. |
| `x.workflow.chat.send` | `(ctx, conversation_id, draft_id) -> EffectResult` | `flows.reply_private`. It names a conversation. |
| API `POST` on the message paths | send | `flows.reply_private` or `flows.send_private` |
| `x.workflow.dm.group` | `(ctx, account_id, participants, message) -> EffectResult` | Stays. The call goes to X. The participant list is not stored. |
| `x.workflow.chat.group` | `(ctx, account_id, members, title) -> EffectResult` | Stays. The member list is not stored. |
| `x.workflow.dm.delete` | `(ctx, publication_id) -> EffectResult` | Stays. The old event id is the publication. |
| `x.workflow.dm.media` | `(ctx, media_id) -> bytes` | Stays. The old event id is the media. |
| `x.workflow.dm.opt_out` | `(ctx, account_id, person_id) -> None` | `conversations.private.opt_out`. The words are `conversations.floor.private_opt_out`. The never-reply list stays `governor.never_reply`. |
| `x.workflow.dm.block` | `(ctx, account_id, x_user, blocked=True) -> EffectResult` | Stays. It is the X call. |
| Conversation status blocked | `(ctx, conversation_id, blocked=True) -> None` | `conversations.thread.block`. It sets `conv_threads.status`. |
| `x.workflow.chat.sync` | `(ctx, account_id) -> int` | Stays. |
| `x.workflow.chat.ingest` | `(ctx, account_id, event: XChatEvent) -> InteractionId \| None` | Stays. The result is the interaction. |
| `x.workflow.chat.mark_read` | `(ctx, conversation_id) -> None` | Stays. It is the X call. |
| `x.workflow.chat.typing` | `(ctx, conversation_id) -> None` | Stays. |
| `x.workflow.chat.accept_request` | `(ctx, account_id, request) -> EffectResult` | Stays. |
| `x.workflow.chat.keys` | `(ctx, account_id) -> str` | Stays. |
| `x.workflow.chat.media` | `(ctx, conversation_id, media_id) -> EffectResult` | Stays. An encrypted send still needs the keys. |
| `x.workflow.chat.settings` | `(ctx, account_id) -> Mapping` | Stays. Who may write is X's setting. |
| `x.workflow.chat.settings_update` | `(ctx, account_id, settings) -> EffectResult` | Stays. |
| `x.workflow.policy.dm` | the policy class | Stays. It may add opt-out words. It cannot remove the floor words. |
| Port `save_dm_conversation`, `save_dm_event`, `dm_event_records`, `save_chat_conversation`, `chat_conversation_record`, `save_chat_message`, `chat_message_records` | removed with the tables | `ConversationStorePort` for the shared rows. `save_chat_state` and `chat_state` for `x_chat_state`. |
| `conversations.job.clear_expired_private_text` | `(ctx) -> int` | Wired. It clears expired private text that has no consent. A read clears one such row. |
| `conversations.people.subject_digest` | `(ctx, network, external_user_id) -> bytes` | New. The vault holds the key. |

### Operator list read on 17 Dec 2026

The person-naming operators were taken from
[Search operators](https://docs.x.com/x-api/posts/search/integrate/operators)
on 17 Dec 2026. The same page is the filtered-stream operator list X
publishes for building a query. `named_accounts` in
`kazsocial.modules.networks.x.ports` folds the text with
`kazsocial.kernel.text.fold` first, then reads these operators. Grouping,
quotes, negation and any letter case still count, because fold and the
match run on the whole value. A plain keyword that is only a person's
name is not an operator, so the function cannot see it. The page that
creates a monitor says that watching a named person needs that person's
consent, and the member confirms it. `x_monitors.confirmed_by` and
`confirmed_at` hold who confirmed and when. The monitor cannot be active
without both. A changed or removed digest is checked at commit, so key
rotation in one transaction keeps the watch, and a watch that is still
invalid at commit is stopped with its matches and the posts only it stored.
An update that does not itself turn the watch on does not raise when
consent is already gone. It leaves the stop to that commit check.

| Operator on that page | Names a person | What the function returns |
|---|---|---|
| `from:`, `to:`, `retweets_of:` | Yes. Each example is a user. A space after the colon still counts (`from: alice`). | The value, without a leading `@`. |
| `@` | Yes. A mention of a username. | The handle. |
| `list:` | The members of a list. The page's example is `list:123`, a list id, not a handle. | The owner when the value is `user/slug`. Otherwise the whole value. A list id is not an account, so the service refuses it. |
| `url:` | When the host is `x.com` or `twitter.com`, including another subdomain such as `mobile.x.com` or `m.twitter.com`, and the path starts with a handle. | That handle. `x.com/alice/status/1` still names alice. `x.com/i/status/1` names nobody, because the handle part is absent. A bare `developer.x.com` names nobody. |
| `conversation_id:` | No. The page's example is a post id. | Nothing. `in_reply_to_tweet_id` and `retweets_of_tweet_id` are post ids too. |

### Where the remaining x_ features go

`x_list_members` and `x_follow_snapshots` are gone. `x_lists.owner_x_user_id`,
`x_spaces.host_x_user_ids`, and `x_likes.direction` and `x_likes.x_user_id`
are gone. Kind `competitor`, kind `list` and `fetch_via` `list` are gone.
The consent check is the one function `kazsocial_private_text_consented`,
now `(p_tenant, p_consent, p_digest, p_purpose default 'store_private_text')`.
An account watch passes purpose `account_watch`. The digest is the watched
person's digest. A withdrawal, a refusal, a purpose or subject change, a
hash that no longer matches that person, or deleting the record or the
person, stops that watch and deletes its matches and the posts only it
stored. `x_user_metrics.x_user_id` must be the connected account's
`external_id`. The database reads that id through
`kazsocial_account_external_id`. Any other value raises `metrics of another user`.

| Old home | Signature | New home, or the rule that forbids it |
|---|---|---|
| `x.workflow.table.list_members` | the table | Removed. Members are not stored. |
| `x.workflow.table.follow_snapshots` | the table | Removed. The total is `x_user_metrics.followers`. |
| API `x-lists/{list_id}/members` | list, create, delete | Removed with `x_list_members`. The live read is `x.workflow.lists.members`. |
| API `follow-snapshots` | list, get | Removed with `x_follow_snapshots`. |
| Port `save_list_member` | `(ctx, member: XListMemberRecord) -> None` | Removed with the table. |
| Port `list_member_records` | `(ctx, list_id) -> tuple[XListMemberRecord, ...]` | Removed with the table. |
| Port `save_follow_snapshot` | `(ctx, snapshot: XFollowSnapshotRecord) -> None` | Removed with the table. |
| Port `follow_snapshots` | `(ctx, account_id, direction, page) -> PageOf[XFollowSnapshotRecord]` | Removed with the table. |
| `x.workflow.lists.sync` | `(ctx, list_id) -> int` | Removed. It would store members. |
| `x.workflow.lists.members` | `(ctx, list_id) -> tuple[XUserRef, ...]` | Stays. Read live. Nothing is stored. Off in every profile until X answers. |
| `x.workflow.monitor.competitor` | `(ctx, monitor_id) -> XUserMetricsRecord` | Removed with kind `competitor` and `XMonitorSpec.competitor`. |
| `x.workflow.metrics.follower_snapshot` | `(ctx, account_id) -> int` | Stays. Reads `x_user_metrics` for the connected account. The old direction and snapshot record are gone. |
| `x.workflow.metrics.follower_changes` | `(ctx, account_id, since: datetime) -> int` | Stays, retitled. The later `followers` total minus the earlier one. It no longer returns who. |
| `x.workflow.monitor.create` | `(ctx, workspace_id, spec, *, allowed=frozenset()) -> XMonitorRecord` | Stays. `allowed` is the connected account and each consented person. A name outside that set is refused before the stub. |
| `x.workflow.monitor.update` | `(ctx, monitor_id, spec, *, allowed=frozenset()) -> XMonitorRecord` | Stays. The same check. |
| `x.workflow.monitor.validate_query` | `(ctx, account_id, query, *, allowed=frozenset()) -> XStreamRuleChange` | Stays. The same check, for a monitor query and a stream rule. The call to X stays unwired. |
| `named_accounts` | `(query: str) -> tuple[str, ...]` | New. Pure. No outside call. `XMonitorService` calls it. |
| `x.workflow.monitor.spike_alert` | `(ctx, monitor_id) -> bool` | Stays. Its notes require `x.floor.no_sensitive_event`. |
| `x.workflow.monitor.stream_rules` | `(ctx, app_id) -> XStreamRuleChange` | Stays. Each rule value is checked by `validate_query`. The notes require the floor. |
| `x.workflow.trends.watch` | `(ctx, workspace_id, topics: frozenset[str], woeids: frozenset[XWoeid]) -> None` | Stays. The notes require the floor. |
| `x.workflow.trends.snapshot` | `(ctx, account_id, woeid: XWoeid \| None = None) -> XTrendsSnapshotRecord` | Stays. The notes require the floor. |
| `x.workflow.news.watch` | `(ctx, workspace_id, queries: frozenset[str]) -> None` | Stays. The notes require the floor. |
| `x.api.table.stream_rules`, `x.workflow.table.monitors`, `x.workflow.table.trends_snapshots` | the tables | Stay. Each note requires the floor. |
| Every other `x.workflow.monitor.*` option | its existing signature | Stays. Each note requires the floor. |
| `XAppRow` | ``x_apps`` | New record. The older `XAppRecord` stays a view and does not name the table. |
| `XTokenRow` | ``x_tokens`` | New record. |
| `XAuthAttemptRow` | ``x_auth_attempts`` | New record. |
| `XMonitorRow` | ``x_monitors`` | New record. `person_id` and `consent_record_id` are on it. |
| `XStreamRuleRow` | ``x_stream_rules`` | New record. |
| `XWebhookSubscriptionRow` | ``x_webhook_subscriptions`` | New record. |
| `XQuotaLedgerRow` | ``x_quota_ledger`` | New record. |
| `XUsageSnapshotRow` | ``x_usage_snapshots`` | New record. |
| `XComplianceJobRow` | ``x_compliance_jobs`` | New record. |
| `XListRow` | ``x_lists`` | New record. No owner id. |
| `XSpaceRow` | ``x_spaces`` | New record. No hosts. |
| `XCommunityRow` | ``x_communities`` | New record. |
| `XBookmarkRow` | ``x_bookmarks`` | New record. |
| `XLikeRow` | ``x_likes`` | New record. No direction and no other user. |
| `XAccountActivityEventRow` | ``x_account_activity_events`` | New record. |
| `XPostMetricsRow` | ``x_post_metrics`` | New record. |
| `XUserMetricsRow` | ``x_user_metrics`` | New record. Only the connected account. |
| `XTrendsSnapshotRow` | ``x_trends_snapshots`` | New record. |
| `XCommunityNoteRow` | ``x_community_notes`` | New record. |
| `XMonitorMatchRow` | ``x_monitor_matches`` | New record. |
| `XAccountRecord`, `XPostRecord`, `XThreadRecord`, `XThreadItemRecord`, `XMediaRecord`, `XPollRecord`, `XChatStateRecord` | the tables they already name | Stay, and still match. |

List, Space, Community, bookmark, like, monitor and metrics service methods
that are not in the table above stay, with the signatures they had.
`x.workflow.spaces.get` still reads a Space and stays off in every profile
until X answers about hosts. `x.workflow.lists.add_member` and
`x.workflow.lists.remove_member` stay: they are the signed-in person's
change on X, and they do not store the member.

## Where the review's findings land

| Finding (11 December 2026) | Where it is fixed |
|---|---|
| The ports and the tables disagree | Module by module during the move, with gate 6 |
| No "when this happens, do that" | `flows` |
| "Who may use the agent" decided in six places | `governor` circuits |
| No counters ("summoned 11 times"), no likes and dislikes | `memory`: counters computed from `conversations` interactions; preferences only as the person stated them, with consent |
| Plugins cannot add tables, events or triggers | The module contract: plugins are modules |
| No presets for 2,557 options | Profiles |
| A hand-written X client as fallback | Removed; official XDK only |

## The move, in order

Still before wiring anything:

1. The kernel, the module contract, the registries and the new gates.
   **Done 11 Dec 2026:** `kazsocial.kernel` (manifest, loader, registries,
   `Permit`, gates) and `tests/test_kernel_*.py`. In step 3, `kazsocial.core`
   became part of the kernel, and `kazsocial.ports.base` became `kazsocial.kernel.base`.
2. `conversations` and the network contract. This step also lets a module's
   options join the catalogue: `Option.area` takes one of today's areas, so
   it must accept a module id instead.
   **Done 11 Dec 2026:** `kazsocial.modules.conversations` (layer 3): the shared
   records and their `conv_*` tables, `ConversationStorePort`, `NetworkPort`,
   interaction and action kinds, event types, 17 options, and stub adapters
   (Postgres, in-process, and a made-up network for tests). `Option` and
   `Status` now live in `kazsocial.kernel.options`; a module's options carry its
   id as their area. Until the step 3 modules exist, it declares no
   `requires` and uses their legacy contracts. The legacy X and audience
   tables (`x_inbox_items`, `audience_people` and so on) stay until steps 4
   and 6 move their users. Escalation records are left to the governor
   (step 5).
3. Move the layer 1 and layer 2 modules, and fix their Python and SQL
   mismatches as each module's tables move.
   **Done.** 3a (done): `kazsocial.core` became part of the kernel, and
   `kazsocial.ports.base` became `kazsocial.kernel.base`. 3b, `storage` (done): its
   four legacy contracts merged into one `ports.py`; its adapters (databases,
   vectors, objects, caches), the migration runner, the tenant-bound
   repository and backups moved in; its tables (`tenants`, `tenant_routes`,
   `schema_migrations`, `media_objects`, `backup_runs`), the extensions and
   the shared SQL functions moved into its own migration; its 59 options keep
   their ids. What the move settled:
   * **One migration order.** Each migration has a source, a module's id or
     `legacy`, and a version unique within it. Modules of layers 1 and 2 run
     first, in dependency order, then the legacy migrations, then the modules
     of layer 3 and above, so every reference points at a table that exists.
     `schema_migrations` records the source.
   * **References only point down.** `media_objects` and `backup_runs` keep
     the member and workspace they name, without a database reference:
     tenancy sits above storage.
   * **A global table named in the manifest needs no prefix,** so `tenants`
     keeps its name.
   * **Legacy code may import a moved module's `ports`,** and nothing else of
     it, while the code moves.
   * Still open: the `conv_*` tables get API resources when the api module
     builds routes from the modules; the data classes in the table register
     still carry X's names until the privacy module makes them neutral.
   3c, `security` (done): the vault, keys, signing, pseudonyms, rate
   limits, safe fetch, secret scanning and security events, with its four
   tables and 57 options. The record gate found its first drift there:
   `security_events.kind` had no check of its values, and now allows exactly
   the contract's kinds. **`backups` became a module of its own** (layer 1,
   requires `storage` and `security`): backup credentials are vault
   references, so the backup runner sits above both, and the gates refused
   it inside `storage`.
   3d, `effects` (done): the journal and idempotency keys. The effects
   *service*, which combines the stop-all switch with the outbox, stays
   legacy until the governor's `Permit` replaces that check (step 5).
   3e, `events` (done): the outbox, bus and outgoing webhooks; it requires
   `effects`, because webhook deliveries go through the journal. The record
   gate found that an endpoint's retry policy lost three of its four settings
   on save; the whole policy is now one `retry` column.
   3f, `jobs` (done): the queue, attempts, dead letters, leases and the
   supervisor. A manifest may now name tables by exact name (`table_names`)
   when no prefix fits, such as `jobs` and `leases`. The calendar, holiday
   and recurrence adapters stay with scheduling until step 4.
   3g, `audit` (done): the append-only, hash-chained log.
   3h, `observability` (done): logs, metrics, traces, alerts, health and
   SIEM forwarding; it requires `audit`, whose log the SIEM forwarder reads.
   3i, `i18n` (done): it has no port of its own, so its `ports.py`
   re-exports the public functions of its `services`; other modules may
   import only that. **Layer 1 is complete.**
   3j, `tenancy` (done), with authz: organisations, workspaces, users,
   members, roles and permissions. **`tenancy` owns `users`** (who a person
   is); `identity` will own how people sign in, and require `tenancy`.
   Removing a member writes an event that identity and channels react to.
   The record gate found drift in five tables; the contract was the source
   of truth, except for `Workspace`, whose yes/no `archived` gave way to the
   table's status. Two findings carried to step 8: the permission and role
   catalogues still live in `services/` rather than the module's declaration
   files, and no people enum has English and Arabic titles yet (a gate should
   require them). References from layer 1 tables to members and workspaces
   stay dropped: layer 1 still sits below tenancy.
   3k, `identity` (done): how people sign in. The ten national digital ID
   services stay declared stubs, each marked: staff sign-in only, never used
   to identify the people the agent talks to on X. An SSO connection keeps
   its settings and secret references as open maps, so a new protocol needs
   no new columns. The record gate found drift in eight of its tables.
   3l, `privacy` (done): the data classes became network-neutral
   (`connected_accounts`, `network_content`, `published`,
   `private_messages`, `network_metrics`), and a value kept in several
   columns (a subject's kind and its key hash) can be mapped to a tuple of
   columns, which the record gate checks.
   3m, `metering` (done): plans, usage and invoices; the connected-accounts
   metric is network-neutral too.
   **Step 3 is complete.** The legacy migrations that still create tables
   are those of steps 4 to 6: X, calendars, behaviour, models and the agent,
   scheduling, approvals, memory, knowledge, moderation, channels and
   notifications, analytics and evals, and plugins.
4. Move the layer 4 and layer 5 modules, and turn their X types into
   `conversations` types.
   **Layer 4 done 11 Dec 2026** (layer 5 is in step 5). Each module's X
   fields became `ConnectedAccountId`, `NetworkPersonId`, `InteractionId` and
   `DraftId`, and its tables reference `conv_*`.
   4a, `models`; 4b, `knowledge`; 4c, `moderation`. 4d, `memory`: the people
   are conversations' `conv_people` (memory's own people tables are gone),
   and a fact may carry a stated like or dislike, never inferred and never for
   a sensitive trait. 4e, `scheduling`; calendars, holidays and recurrence went
   down to `jobs`. 4f, `governor`: approvals whole, behaviour's rules
   (subjects, escalation, quiet hours, blackouts, engagement, caps, crisis) and
   the tool tiers; their options took the `governor.` prefix. 4g, the
   governor's decision contract: circuits, `CHECK_ORDER`, decisions,
   `GovernorService` and the only `Permit` issuer. 4h, `behaviour`. 4i,
   language detection went to `models` and page reading to `security`, so
   nothing below reaches up. 4j, `tools`. 4k, `agent`; the model gateway went
   to `models`. What the gates settled on the way:
   * **A module offers a service to others through a `Protocol` in its
     `ports.py`:** `KnowledgeSearchService`, `MemoryRecallService`,
     `MemoryForgetService`, `GovernorService`, `AgentService`.
   * **A type lives in the lowest module that needs it:** the fence in the
     kernel; draft kinds, review findings and reply language in behaviour;
     language detection in models; page reading in security.
   * **Moderation names checks, and the governor maps them to escalation
     triggers,** because moderation sits below the governor.
   * **A legacy migration may not reference a table of a module in layer 3 or
     above,** because legacy migrations run first. A gate checks this
     (`legacy_upward_reference_problems`). Legacy channels'
     `approval_request_id` keeps no foreign key until step 6. The same debt
     holds for `persona_id` and `agent_run_id` on the X draft tables.
5. Build `governor` from the scattered parts, and `flows` from the mention
   and DM pipelines.
   The governor's contract is built (4f, 4g); its wiring is step 9.
   **Flows done 16 Dec 2026.** The contract, tables, registries and stub
   loop are in `kazsocial.modules.flows`. Nothing is wired.
   **Analytics done 16 Dec 2026.** `kazsocial.modules.analytics`. Shared metrics
   are the `METRICS` registry. `x_quota_used` is not one of them.
   **Evals done 16 Dec 2026.** `kazsocial.modules.evals`. Nothing in step 5 is wired.
6. Move X into `networks.x`, with XDK only and its floors.
   **6a, the move, 16 Dec 2026.** The contract, services, adapters, tables
   and options are in `kazsocial.modules.networks.x`. `client_v2` is gone.
   XDK is the only client, behind `XApiPort`, and it is not wired. The X
   record classes and the `x_*` tables still disagree, so the records do not
   name the tables yet. The next commit keeps an `x_*` table only when X
   alone has that idea, and reconciles the records that remain.
   **10f, 17 Dec 2026.** `x_list_members` and `x_follow_snapshots` are gone.
   Every remaining `x_` record names its table. An account watch is active
   only with `account_watch` consent. Mismatch count 0.
   **Tools and action kinds, 17 Dec 2026.** `tool.x.*` is gone. Shared tools
   are `tool.*` and implement `ToolPort`. X-only tools are `x.tool.*`.
   `ActionType` is gone. Action ids are `ACTION_KINDS`.
   **Deletions, 17 Dec 2026.** The tombstone is `conv_network_deletions`.
   Each module triggers on that table. The 24-hour job is
   `conversations.job.deletion_deadline`. A later update sets `lifted_at`
   when the network makes a reversible hide available again. Deleted
   content cannot be lifted, and its kind cannot change: renaming it to
   suspended and then setting `lifted_at` is refused. Suspended, protected
   or withheld content may become deleted, which clears `lifted_at` and
   the text again. The same update with only `kind` in the statement does
   too: a before trigger clears `lifted_at`, and every module's trigger is
   `update of kind, lifted_at`, because PostgreSQL fires `update of` only
   for columns named in the statement. A person tombstone is cleared the
   same way when its kind becomes `deleted`. `lifted_at` is not in the
   future. The account, external id and subject of a tombstone do not
   change. Old text is not written back, and consent from before the return
   does not come back. The conformance check refuses a network trigger that
   listens for `lifted_at` and not for `kind`.
   **Registries, 17 Dec 2026.** `require` uses the registries of the modules
   that are installed and enabled, from the `kazsocial.modules` entry-point
   group. Step 6a is complete.
   **6b, channels, 17 Dec 2026.** Staff channels are `kazsocial.modules.channels`.
   A chat message there is not an interaction. Telegram, Discord, Slack,
   WhatsApp for staff, Microsoft Teams, email and web push each have a
   folder under `channels/`. They are not nested modules: the shape gate
   forbids a module inside a module, which is why `networks` has no
   `module.toml` of its own. A further channel is a module found beside
   the others, or an entry in the `kazsocial.modules` group. It does not edit
   `ChannelPort`.
   `channel_messages.approval_request_id` references `approval_requests`.
   **Approval cards, repair 17 Dec 2026.** A card is not an approval. When
   its status becomes `accepted` or `rejected`, the same statement inserts
   `approval_decisions`: `decision` is `approve` or `reject`, `decided_by` is
   the member, `channel` and `channel_message_id` are copied from the card,
   and `decided_at` is `now()`. The client's `decided_at` is ignored. The
   guard does not change `approvals_count` or the request status; a later
   governor step counts the decision rows. `delegated_from` is set by the
   decision trigger, below.
   The database refuses the decision when `now() >= expires_at` (the card)
   or the request's `expires_at` has been reached. A request whose status is
   not `pending` is closed.
   `draft_key` is `coalesce(draft_id::text, '')` on the request and the card.
   The foreign key `channel_approval_cards_request_draft` binds them, so a
   card cannot name a different draft. A draft card still matches
   `kazsocial_draft_version`. Any other subject stores `shown_digest` and is
   void when `subject_digest` is empty or different, including when that
   column changes. A pending card cannot change what it shows (`draft_id`,
   `draft_version`, `member_id`, `link_id`, `approval_request_id`,
   `shown_digest`). A decided card cannot change those, nor its status,
   expiry, decision time, channel or message. A later update that changes
   none of them does not check the link again, so a link revoked after the
   decision does not undo it. A direct delete of a decided card is refused.
   A cascade delete still removes it (`pg_trigger_depth()` is greater than 1).
   Once means once per member and request. Two chat links of one member are
   one acceptance. `distinct_approvers` is not read: `approval_decisions` is
   already unique per member, and a false value does not grant a second card.
   `required_approvals` does not stop a second member.
   `kazsocial_member_may` takes the request's workspace, account and org unit.
   A null argument matches no scoped grant. A tenant-wide grant matches.
   The member must be active, the grant unexpired, and `conditions` exactly
   `[]`; anything else is false, never null. The account is the draft's
   account when the request names a draft, otherwise the policy's account.
   The org unit is the workspace's org unit. `kazsocial_approval_lender` lives
   in governor because governor owns `delegations`. The lender must be active
   and hold that role now (`kazsocial_member_holds_role` in tenancy): unexpired,
   `conditions` exactly `[]`, in a scope that covers this request. The
   delegation's workspace can only narrow that hold. A null role cannot be
   evaluated. A lent role cannot be lent again, because the hold is a
   `member_roles` row and delegations are not read there. The requester, and
   the author when `second_approver` is set, cannot be the lender. Both use
   the same message as a member deciding their own request.
   The member cannot decide when `requested_by` is themselves. When
   `second_approver` is set, the draft's `created_by` cannot decide either
   (four eyes: never the author alone). Both use one message. Reject uses
   the same member, link, active, permission and expiry checks as accept.
   `ApprovalCardRecord` was `(id, approval_request_id, link_id, member_id,
   draft_id, draft_version, expires_at, status, decided_at=None)`. It is now
   `(id, approval_request_id, link_id, member_id, expires_at, status,
   draft_id=None, draft_version=None, shown_digest="", channel="",
   channel_message_id=None, decided_at=None)`.
   **Approvals, the decision, 17 Dec 2026.** The one rule is
   `kazsocial_guard_approval_decision` on `approval_decisions`: `kazsocial_approval_block`,
   the request's draft version or subject digest, and once per member. A card
   only inserts that row. A direct insert takes the same road. The database
   sets `decided_at` and `delegated_from` (the lender when the member's own
   grant does not already allow the decision, otherwise empty). A decision
   cannot be updated. A direct delete is refused. A cascade still removes it.
   The request stores `draft_version` for a draft, and `subject_digest`
   otherwise. Inserting a draft request names the live version. When the draft
   version changes, or a non-empty digest changes, a pending or approved
   request with `executed_at` null becomes `superseded` and keeps the old
   version or digest. Its pending cards void. A new request is needed.
   `executed_at` is not set yet; a later step sets it when the action has
   happened, and that request is not superseded. `Governor.permit`
   (`governor.services.decide`) is the only issuer of a permit. It refuses
   unless `kazsocial_request_permits` is true: status `approved`, `executed_at`
   null, and the stored version or digest is still the live text. An approved
   request therefore cannot permit any other text. The function is the check.
   `RequestStatus` and `DecisionKind` match their checks, including
   `superseded`, `changes_requested`, `escalated`, `edit_and_approve` and
   `abstain`. `KillScope` matches `kill_switches.scope`: `action_type` and
   `autonomous` replaced `channel`, which the enum does not name. `RiskLevel`,
   `ApprovalMode`, `ApproverKind`, `ExpiryAction` and `DecisionSurface` have
   no check constraint. `channel` on a decision is the chat channel, not
   `DecisionSurface`.
   Approval cards and alerts use the effect journal and do not need a permit
   (`kazsocial.modules.effects.permit.needs_permit`).
   **6b, three networks, 17 Dec 2026.** `networks.instagram`,
   `networks.whatsapp` and `networks.messenger` are modules beside
   `networks.x`. `networks` stays a package, not a module. Each implements
   `NetworkPort` and raises `NotWired`. Each registers its network id, its
   interaction kinds, its action kinds and its floors, and triggers on
   `conv_network_deletions`. Nothing was moved: there was no earlier home.
   The shared contract gained a reply window, an approved message template
   and a subscription challenge. The list is under "Instagram, WhatsApp and
   Messenger as floors".
   **6b complete, 17 Dec 2026.** `kazsocial.testing.network` and
   `kazsocial.testing.channel` check a module: the manifest, ids and prefixes,
   floors, titles in both languages, the port signatures, tables and row
   security, the deletion handler, private kinds, records, imports and
   `NotWired`. The package may import the kernel, the options package and a
   module's ports. The check reads the options of the modules it was given,
   so a package loaded through the `kazsocial.modules` entry-point group passes
   the same way. The sample network names `storage` and `conversations`:
   its table references `tenants` and `conv_accounts`. `tenancy` is already
   required by `conversations`, so the manifest does not name it again.
   `discover` applies that migration on the test database next to the
   built-in modules. A network module needs a SQL trigger on `conv_network_deletions`;
   a Python function of that name is not enough. Each claimed check has a
   negative sample. The four networks and `channels` pass. Removing one network
   from the installed modules leaves the rest loading, with its registries
   and its schema. Removing `channels` also removes `networks.x`, because
   X requires it. The step 6b names in `KEPT_UNTIL` are gone:

   | Old name | New name | Where |
   |---|---|---|
   | `x_bearer` | `bearer_token` | `security` `TOKEN_SHAPE_NAMES` |
   | `x_oauth1` | `oauth1_token` | `security` `TOKEN_SHAPE_NAMES` |
   | `requester_x_user_id` | `requester_external_user_id` | `TicketingPort.find_tickets` and `TicketDraft` |
   | `x_user_id` | `external_user_id` | `CrmPort.find_contact` and `CrmContact` |
   | `x_user_id` | `external_user_id` | `moderation` `ModerationInput`, `AccountSignals`, `BotScore` and the blocklist lookup |
   | `x_post_id` | `external_post_id` | `CrmInteraction` |

   Moved, with the same signatures unless the line says otherwise:

   | Old home | New home |
   |---|---|
   | `kazsocial.ports.channels` | `kazsocial.modules.channels.ports` |
   | `kazsocial.ports.notifications` | `kazsocial.modules.channels.notifications`, and `NotificationStore` is re-exported from `ports` |
   | `kazsocial.services.channels` | `kazsocial.modules.channels.services` |
   | `kazsocial.adapters.channels` | `kazsocial.modules.channels.adapters`, and the seven folders below |
   | `kazsocial.adapters.notifications` | `kazsocial.modules.channels.notifiers`, except web push |
   | `kazsocial/db/migrations/0018_channels_notifications.sql` | `kazsocial.modules.channels.migrations/0001_channels.sql` |
   | `channel.telegram` | same id, `channels/telegram/adapters/telegram.py` |
   | `channel.discord` | same id, `channels/discord/adapters/discord.py` |
   | `channel.slack` | same id, `channels/slack/adapters/slack.py`. SDK home `slack_sdk` |
   | `channel.whatsapp` | same id, `channels/whatsapp/adapters/whatsapp.py`. Cloud API, no Python SDK |
   | `channel.teams` | same id, `channels/teams/adapters/teams.py`. SDK home `botbuilder` |
   | `channel.email.smtp_imap`, `channel.email.graph`, `channel.email.gmail`, `channel.email.ses` | same ids, `channels/email/adapters/` |
   | `notify.web_push` | same id, `channels/web_push/adapters/web_push.py` |

   `ChannelPort` methods keep their signatures. `kind` on the connection,
   the link store and the code is `str`: a registered channel id.
   `ChannelKind` remains the ids of the adapters that were already built in.
   `Capability.LENGTH` is the app's message length. The REST resources
   `channels`, `channel-links`, `channel-messages` and `channel-outbox`
   stay in `kazsocial.api.resources` until the api module, because `Resource`
   sits above channels. Their paths and actions are unchanged.
   Before the move, on 16 Dec 2026: an active flow's scope and its id agree
   (person, circuit, workspace). Deleting a workspace stops the flow, as
   deleting a person or a circuit does. Deleting who created the flow does
   not. `flow_answers` keeps the answer slot after the interaction is removed:
   the account and a keyed digest of the post id, no text. The run, its
   interaction and its slot name one account. The schema test
   refuses to drop a database whose name does not contain `test`.
7. The profiles.
   **Decisions, 17 Dec 2026.** An approval request becomes `approved` only
   when the `approve` and `edit_and_approve` rows that match its draft
   version or its digest reach `required_approvals`. The members are
   distinct. When the policy names `required_role_ids`, the member holds
   each role, or the lender recorded on the decision does. `second_approver`
   is the rule already in `kazsocial_approval_block`: the draft's author cannot
   decide. A `reject` closes the request as `rejected`. `request_changes`
   closes it as `changes_requested`. A reject wins if both are present.
   Abstain does neither. A direct `update` of `status` to `approved`, or of
   `approvals_count`, fails. The tally runs after the decision is inserted.
   `executed_at` is set once, only while `kazsocial_request_permits` is true,
   and it is never cleared. The permit does not trust the status alone: the
   outcome the rows justify must still be `approved`, and the text must
   still be live.
   `required_approvals = 0` is a policy auto-approval. It is recorded on
   the request: `status` approved, `approvals_count` 0, `decided_at` set,
   and the policy id. There is no decision row, because there is no member.
   The policy must be active and its own `required_approvals` must be 0,
   and the request must name the live text. This does not waive a floor.
   The auto-approval does not set `executed_at`. A changed draft supersedes
   it. `Governor.permit` is still the only issuer of a permit, and it is
   not wired. A role revoked after the decision does not rewrite the
   status; the permit becomes false, so `executed_at` cannot be set.
   **Done 17 Dec 2026.** The loader and the validator are
   `kazsocial.modules.profiles`. The four profiles load, validate and apply
   on the test database. An outside module can ship a fifth profile
   through `kazsocial.modules`. The rules hold after install. Applying again
   is refused unless the caller resets, and a reset keeps the previous
   choices. A provider declares whether it is local. Government requires
   the residency region. A public action is not auto-approved while
   approval is required. The rules fail closed when they were not installed
   or were changed aside. Nothing is wired.
8. Rewrite [docs/06-architecture.md](06-architecture.md),
   [docs/07-conventions.md](07-conventions.md) and [AGENTS.md](../AGENTS.md)
   for modules, and run `scripts/gen_catalog.py --write`.
   **Done 17 Dec 2026.** The leftovers are mapped under "Step 8 leftovers".
   The three documents describe the modules. `tests/test_doc_paths.py`
   checks the paths they name. `kazsocial.api` and `kazsocial.ui` stay. The web
   UI stack was not chosen. Nothing is wired.
9. The first working path: the Personal profile, X summons and mentions by
   polling, first on the simulator, then on a live account; a local model;
   approvals in Telegram; Postgres. A module's contract becomes `frozen`
   only once a working path runs through it.
   **First task, done 17 Dec 2026.** `kazsocial.start` builds the registries
   from the installed modules, including the `kazsocial.modules` entry points,
   then calls `MigrationRunner.upgrade`, then `profiles.rules.install`.
   The call reads the registries, so it is not a pure database step.
   A broken registry, a migration file that changed after it was applied,
   a failed install and a stale install each raise, and start returns
   nothing the process may serve. The migrator and the database adapter
   use psycopg. The connection string is a vault reference. Each migration
   file is one transaction on the connection that holds the advisory lock.
   A failing file is rolled back, not recorded, and the lock is released.
   The application role is not a superuser and does not bypass row security.
   **Personal path, done 17 Dec 2026, on the simulator.** A made-up
   organisation applies Personal, connects the X simulator, and by polling
   stores a summon and a mention once each. A flow drafts through the data
   fence and a loopback model, the governor checks the floors in order, and
   the reply goes out through the effect journal with a permit. Personal
   needs no human approval. The negatives refuse at the stop switch, at
   one reply, at engaged-first, at the automated label, at an uninvited
   mention, at the post-quota floor, at a private message the person did not start,
   at the opt-out words, and at an unknown outcome that is reconciled and
   not retried. **Governor, closed 17 Dec 2026.** A check that cannot answer
   refuses. The database is required. A missing `governor.public_approval`
   or `governor.circuit.default` refuses. Personal, Company and Corporate
   set the circuit default to `open`; Government keeps `closed`. No circuit
   row uses that default. `open`, `allowlist` and `closed` are applied as
   written above. An unknown mode refuses. Public actions are read with
   `kazsocial_action_is_public`, the same list as `public_actions`. The governor
   does not name a platform: the feature check uses the account's network,
   and the post quota is the floor `x.floor.post_quota`. **Company path,
   done 17 Dec 2026, on the simulator.** The same reply with
   `governor.public_approval` required sends a card through the Telegram
   adapter to a simulated bot on 127.0.0.1. The member is linked with a
   one-time code. Accepting the card writes `approval_decisions`, the tally
   sets the request approved, and `Governor.permit` refuses unless
   `kazsocial_request_permits` is true. The reply is sent once. An unlinked
   chat user, a member without `approval.decide`, a forged webhook, an
   expired card, a draft edited after the card, and one approval of a
   two-person request do not post. The bot token is a vault reference.
   The Bot API was read on 17 Dec 2026 (core.telegram.org/bots/api, Bot API
   10.5 of 22 Nov 2026). A call is `{base}/bot<token>/METHOD` and the
   response is `ok` with `result`, or `ok` false with `error_code` and
   `description`. The real host is `api.telegram.org`. The base URL is
   configuration, and the tests point it at 127.0.0.1. The pinned HTTP
   client masks the token in logs, exceptions, stored rows, metric labels
   and repr. Outbound HTTP goes through `security.http.pinned` on httpx
   0.29.0 (BSD-3-Clause). TLS is verified, a timeout is always set,
   redirects are not followed unless asked, and a body has a size limit.
   `check_address` decides what is reachable. Ollama is a local model: it
   allows loopback, and the organisation's private addresses only when
   `allow_private` is set. It refuses a public internet address. A Telegram
   test sets `allow_private` because the simulator is on 127.0.0.1.
   `python scripts/demo.py` runs the Personal path on disposable Postgres
   published at 127.0.0.1, the X simulator and a loopback model, prints
   each step in English and Arabic, and removes the container. A test runs
   that command. An empty or missing webhook secret refuses every update.
   A connection without one stays disabled and cannot be set active.
   **Step 9 is complete on the simulator.**

   The path ran through these contracts, which may now be frozen:
   `kazsocial.start` (registries, migrations, `profiles.rules.install`);
   `DatabasePort.transaction` on the psycopg adapter; profile apply for
   Personal and Company; the conversation store methods the path calls
   (accounts, people, intake, drafts, versions, publications); the effect
   journal's begin, finish, perform and reconcile; `FlowService.run` and
   the answer slot; `Governor.decide` and `Governor.permit`, including
   `kazsocial_request_permits`; `NetworkPort` capabilities, floors, check,
   connect, reply, send_private and reconcile, on the X simulator; the
   fence and `draft_reply`; the Telegram adapter's webhook check, parse
   and card send, and the approval card tables; `security.http.pinned`
   (httpx 0.29.0, BSD-3-Clause), including the address check and the
   masked bot token; an empty webhook secret, which refuses the update.

   Still unproven, so not frozen: the XDK client and a live X account;
   `NetworkPort.fetch_new`, delete, publish and webhooks; subject
   classification and moderation classifiers; memory and knowledge;
   the HTTP API and the UI; every chat app except
   the simulated Telegram bot; a live Telegram bot. That was on 17 Dec. **On
   25 Dec** the Telegram adapter has every `ChannelPort` method and
   `ChannelService.connect` is written
   ([progress-telegram-desk.md](progress-telegram-desk.md)); no test was run
   and no call was made to Telegram, so it stays unproven.

   A live run needs, from the owner: an X developer app and its keys,
   the X account and its automated label, a Telegram bot token, a local
   Ollama with a named model, and a Postgres. Open questions 1 to 6
   below still apply to that live run. Question 8 applies if the model
   is Grok through the xAI API. Question 7 does not. The live account
   remains the owner's task.
10. A starter and a guide, so an outside developer can build a module for
    any platform without editing KazSocial.
    **Part 1, done 17 Dec 2026.** `templates/network` and
    `templates/channel` are complete packages: a manifest, ports, kinds,
    options in English and Arabic, settings, a stub adapter, a webhook
    check that refuses an empty secret, outbound HTTP through
    `HttpClientPort`, migrations with `tenant_id` and forced row security,
    a simulator, and tests. A network migration also inserts private kinds
    and a trigger `after insert or update of kind, lifted_at` on
    `conv_network_deletions`. `scripts/new_module.py` copies one starter
    into a new folder and fills in the platform name and the id prefix.
    `python -m kazsocial.testing` loads the installed package through the
    `kazsocial.modules` entry point, beside the built-in modules, and runs
    `kazsocial.testing.network` or `kazsocial.testing.channel`. It then applies
    that module's migrations on a disposable Postgres listening on
    127.0.0.1, next to the built-in schema, and reads each of the module's
    tables as a role that is not a superuser and does not bypass row
    security. Each problem is printed in English and Arabic, with what to
    do. The container is removed at the end. Nothing calls a live network.
    **Part 2, done 17 Dec 2026.** [docs/10-developer-guide.md](10-developer-guide.md)
    and [docs/10-developer-guide.ar.md](10-developer-guide.ar.md) are the
    same guide. The Arabic is a translation, not a summary. Every runnable
    Python example is copied from the starters and is executed by
    `tests/test_doc_paths.py`. That test also checks that every path the
    two guides name exists. Catalogue copy in lower modules no longer
    names a platform. `KEPT_UNTIL` is empty.
    **Repair, 17 Dec 2026.** The check, `scripts/new_module.py`, and
    `scripts/demo.py` write UTF-8 even when the console is cp1252.
    Subprocess output is decoded as UTF-8. The disposable database image
    is `pgvector/pgvector:pg18`, the same image as the other tests.
    **Proof run 1, bugs, 17 Dec 2026.** A builder who used only the guide
    and the starters recorded 22 gaps in `examples/bluesky/STUCK.md`.
    The starter's deletion function no longer returns when `OLD.lifted_at`
    is null, so a kind-only update clears the copy. The check proves that
    on `kazsocial-module-check`: it stores a row, sets only `kind`, and
    requires `body` to be empty, then lifts and requires the text to stay.
    The old function body fails that proof. `scripts/new_module.py` replaces
    every sample name, including `PlacePort` and the bare word `place`, and
    requires an Arabic title. `PROFILES` in `profiles.py` is a tuple of
    declarations. The check refuses a file that is not registered and a
    registration with no file, and it validates a profile the way the
    built-in loader does. One id may sit in several registries. A public
    action must also be an action kind. An interaction kind must not be an
    action kind. The check prints each step it finished and exits non-zero,
    in both languages, when Docker or the image is not available.
    **Proof run 1, done 17 Dec 2026.** The guide, in both languages, now
    answers the rest of that list: the tombstone columns and clearing one
    object, who chooses a private-kind uuid, a missing webhook header
    against an empty secret, polling and a websocket, actions other than
    publish, reply, send_private and delete, `NetworkPort`'s methods and
    `OutboundRequest`'s fields, what a missing answer refuses, where
    contract state lives, one `sdk_homes` instruction, what to declare when
    the platform states no maximum, floors taken from that platform's own
    pages, and the install commands with and without pip. The starter
    ignores `*.egg-info/`. The adapter does not construct a `Permit`.
    **Step 10 complete, 17 Dec 2026.** Proof run 1 listed 22 gaps. Proof
    run 2 (`889ea48`, `9e270f3`) rebuilt `examples/bluesky` from the guide.
    The check reported no problems, and 18 gaps remained, mostly pages
    that the builder could not verify. After that run, `floors`, `check`, and
    `capabilities` return a `FloorVerdict` per declared floor and a
    `NetworkCapabilities`. Methods that would call the platform still raise
    `NotWired`. Intake is `INTAKE` in `kinds.py` (`polling`, `stream`, or
    `webhook`). The copy command replaces the sample private-kind uuid, and
    the check refuses a uuid another installed module uses. A monitored
    contact address is a tenant setting with no maximum, required by a
    floor when the value is empty, and by the profile's `inputs` at
    install. A profile shipped with the module turns on the module id and
    the public actions that are not held. Floors and held ids are not
    listed. `examples/bluesky` was updated only for those returns and a new
    private-kind uuid. `STUCK.md` stays the record of run 2.
11. The runtime that turns an installed module into a working adapter, for
    any platform, without a core edit.
    **Safety, 17 Dec 2026.** The governor compares `check`'s verdicts with
    the floors the account's network declares in the registry. A missing
    id, an unknown id or a duplicate refuses. An empty tuple is an answer
    only when that network declares no floors. A floor declared by a module
    that owns no network, such as `conversations.floor.private_opt_out`,
    may be answered as well. X's `check` answers every floor it declares.
    A floor this action does not evaluate is allowed, and the evaluated
    floors stay first, so the first refusal is unchanged. The approval desk
    writes the connection's adapter id. The name gate catches a platform
    name or id inside an SQL string literal in Python, and inside a `.sql`
    file that is not a network module's own file. The shared word reply is
    the negative control. A network module may still name its platform.
    The profile migrations no longer name a platform in an exception string.
    The network starter denies every declared floor until the developer
    implements it. `outward_action` accepts a permit only when
    `Permit.allows` covers the tenant, the action, the network, the account
    and the expiry. A permit that does not cover the call raises `NotWired`
    before any HTTP call.
    **Pure methods, 17 Dec 2026.** `@pure` marks a port method that only
    computes from its inputs. `floors`, `check`, `capabilities`, a signature
    check, a handshake echo and parsing an inbound payload are pure. A pure
    method may answer while the option is a stub. The check calls it with a
    fixture and checks the result. A method that would reach the platform
    raises `NotWired` until the option is wired, and it does not send before
    raising. `Status.WIRED` still runs those behaviour tests. The starters
    do not run a demo at import and do not call HTTP before `NotWired`.
    **Runtime, 17 Dec 2026.** The runtime is the module `runtime` (layer 7).
    It is the one place that can see a network port and a channel port, and
    its source names no platform. At start it constructs every installed
    network adapter and channel adapter from the catalogue, with the
    database, the vault, the HTTP client and the clock injected when the
    caller supplied them. An account names a network; a connection names a
    channel. `INTAKE` in the network's `kinds.py` is `polling`, `webhook`
    or `stream`. Polling calls `fetch_new` with the stored cursor. A
    webhook calls `verify_webhook` then `receive`, for the tenant already
    routed from the account. Both store the interactions, resolve the
    person, skip a duplicate, advance the cursor and hand a new interaction
    to flows. A missing `INTAKE` means polling. `stream` raises `NotWired`
    and opens nothing. `ACTION_METHODS` is `(action, method, role)`. The
    role `person` passes the person's id on that network. The role
    `conversation` passes the private thread's id and refuses when the
    thread has none. The dispatcher in flows asks the governor, takes a
    permit, journals the call, calls that method and records the
    publication. An unknown result stays unknown. `journal_reconciliation`
    in the effect journal is the only map onto `Reconciliation`: done
    happened, refused did not, unknown still cannot tell.
    `EffectService.record_reconciliation` writes that map. It is not a
    retry. The approval desk is still the one desk. It takes whatever
    channel adapter the connection names, links through `ChannelLinkStore`
    (attempt limit 5, burn on a group, another connection, expiry or reuse)
    and binds the card to the draft version. The decision trigger copies
    the request's subject digest. The desk does not read that table.
    `channel.links.postgres` is wired. X's `fetch_new` stays unwired, so
    the step 9 mention poller still feeds that path.
    **Repairs, 17 Dec 2026.** When an adapter registry is given, the
    governor asks `account.network`'s adapter. The single injected adapter
    remains the step 9 path. `ChannelLinkStore.issue_code` takes the
    connection id as an argument. The store keeps no per-call connection
    in config. One approval desk picks the channel adapter from the
    registry by `connection.adapter`. `FlowService._binding` imports
    `module.package + ".kinds"`, the same package `build_registry` uses.
    It does not guess `kazsocial.modules.<id>`. Without the registry and
    without the installed modules, the binding is refused. The proof
    assertion is not "src/kazsocial contains no slack name". The built-in
    catalogue already declares a Slack channel stub. The assertion is the
    runtime module, flows, governor, effects, channels/services, the
    kernel and `kazsocial/__init__.py`, plus no collision between an
    example option id and a built-in id.
    **Proof, 17 Dec 2026. Step 11 complete.** No core file changed.
    `examples/bluesky` polls and replies against a simulator on
    127.0.0.1. The Personal path runs through `Host.poll`, flows, the
    governor on Bluesky's own floors, a permit, `EffectService.perform`,
    the publication row, and the deletion trigger, which clears the
    stored copy. `examples/slack` verifies Slack's HMAC-SHA256 v0
    signature, the five-minute window and `hmac.compare_digest`, and
    sends the card to a simulator on 127.0.0.1. A bad signature, an old
    timestamp and a replay change nothing. One test installs both
    through the `kazsocial.modules` entry points and runs both paths in the
    same process as the step 9 X and Telegram paths. The assertion is
    the one named above, not "src/kazsocial contains no slack name".
    **Repairs, 17 Dec 2026.** The check calls every method that is not
    pure with a recording HTTP client, the safe config keys that module
    reads (`base_url`, `allow_private`, `now`, `timeout_s`), and present
    arguments. A guard on `None` cannot hide a send. A request recorded
    before `NotWired` fails. The negative control has the same shape as
    the example `publish` and `send_message`. A stub method that returns
    once that path is open fails too. A method is wired when an option
    anchored at that method is wired. Otherwise the class option decides.
    `bluesky.fetch_new`, `bluesky.reply.send` and `slack.send_card` are
    wired. The simulator address is `base_url` in the adapter
    configuration. The class options stay stubs, so `publish` and
    `send_message` raise before any request. `BlueskyNetwork._covers`
    calls `Permit.allows` with the tenant, the action, the network, the
    account and the time. A second delivery of the same signed Slack
    button press, inside the five-minute window, adds no approval
    decision, no governor decision, no publication and no effect. The
    card is already accepted, so the desk returns before another write.
12. The check, the starters and the guide, so an outside developer builds
    a correct module on the first try, and the check catches what the guide
    forbids.
    **Commit 1, 18 Dec 2026, the check.** A pure method for a feature the
    platform does not have returns the closed answer the port already
    allows: false, an empty tuple, or `None`. No port type changed.
    The container name is unique to the run and is removed only when that
    run created it. A socket to any address other than 127.0.0.1 or ::1
    fails the run. The guard lives in `security.adapters.isolate` because
    that package is the only one the socket gate allows to import `socket`.
    It refuses at the socket, at name lookup, and on both event-loop
    classes, including ConnectEx, so asyncio and httpx cannot leave the
    machine. Loopback stays open for the check's own database.
    **Commit 2, 18 Dec 2026, the starters.** `floors` returns
    `NetworkFloor`. `check` returns `FloorVerdict`. A reply is a public
    action. The channel starter's prefix is `desk.`, and a copy's default
    prefix is `<name>ch.`, so the two packages do not share a prefix or a
    profile id. The copy command replaces whole tokens, refuses a name, a
    prefix or a title that would copy a broken package, and prints a uv
    install line. A card has buttons. A setting exists only when the
    platform states a maximum. `acknowledge` takes `text` as optional.
    Tombstone ids are new each run. A second row must survive. Text on an
    active tombstone is refused. Row security is tested for writes. A staff
    channel may not declare a network id, an interaction kind or a floor.
    Layers, the kernel range, a frozen fingerprint, option anchors, async
    methods and intake agreement are checked. The staff simulator, when the
    module has one, must bind a card to a draft version and must not issue
    the literal code `one-time`.
    **Commit 3, 18 Dec 2026, the developer path.** A secret is read by
    `SecretStorePort.resolve`. The approval desk no longer calls `reveal`
    on the store. A setting declares a value type. An email is checked as
    an email in Python and in SQL. The token pattern stays
    `[A-Za-z0-9_.]+`. A profile that turns a network on must set
    `governor.circuit.default` and `governor.public_approval`. A profile
    that turns nothing on is refused. A second profile is refused. Reset
    replaces every module and option choice. The guide says how to install
    from a local path, apply migrations, register the profile, run the
    check and publish a wheel.
    **Commit 4, 18 Dec 2026, both guides.** `floors` returns `NetworkFloor`.
    `check` returns `FloorVerdict`. The four two-way instructions each have
    one reading. The English and Arabic files were compared paragraph by
    paragraph across the whole file. Step 12 is complete.
13. Add a platform to an organisation that is already running, without
    replacing the choices it made.
    **Commit 1, 18 Dec 2026.** `add_module` and `kazsocial_add_module` insert
    the module, the options its profile or the caller names, and the
    settings that are not set yet. A different value, a held option, a
    loosened floor, a missing input and a module that is not installed
    each refuse in the service and in the database, and write nothing.
    The same addition again writes nothing. `remove_module` turns the
    module and its options off, deletes no rows, and keeps that module's
    floors applying. Reset remains the way to start over. The guides, in
    both languages, say this instead of writing one combined profile.
    `profiles.load`, `profiles.validate` and `profiles.apply` are wired.
    `running_stub_problems` is empty. A service that runs while its option
    is still a stub fails that gate.
14. Repair the second outside review. The review is
    [docs/reviews/2026-12-18-codex-second-review.md](reviews/2026-12-18-codex-second-review.md),
    copied unchanged on 18 Dec 2026. The first part is the eight critical
    runtime findings, in the review's order. Finding 6 is settled: intake
    calls `observe_person` and never writes tags, a restriction, a group or
    an opt-out, and a flow is not run for that person. Finding 5 is settled:
    a floor verdict grants only when `allowed is True`. Finding 1 is
    settled: a flow evaluates every stored condition and dispatches its
    own action, and a private interaction is not published. Finding 2 is
    settled: an approval and its permit bind one account, one action, one
    interaction, one draft, one version and one content digest, and that
    approval is claimed before the send. Finding 3 is settled:
    `kazsocial_claim_delivery` claims the answer slot and the journal before
    the send, and a stale in-flight row is reconciled instead of sent.
    A request timeout that meets that mark is refused by the pinned client
    and by start, so a slow send still in flight is not reconciled as absent.
    Finding 4 is settled: intake, the desk, the feature step and the send
    each require the module, the option, a connected account and an active
    connection. `kept_floors` does not keep a removed module running.
    Finding 7 is settled: an approval card is journaled under one
    request-and-link key, the stop switch is checked first, and an unknown
    outcome is not sent again. Two openers for one account, action,
    interaction, draft and version leave one pending request. The unique
    index is the claim, and the second insert returns the stored row.
    Finding 8 is settled: one conditional update consumes an unspent,
    unrevoked, unexpired code and stores the sender and the direct chat.
    A second redemption cannot replace either. `redeem_code` takes the
    direct chat. The desk does not write it afterwards.
    An action's option is the `action` field on the option. The gate
    `action_option_problems` requires exactly one, in the owning module.
    Finding 9 is settled: `kazsocial_resolve_approval_policy` chooses the
    policy for this account and workspace. Specificity outranks priority.
    A flow's named policy is used only when it covers them, and an equal
    pair is refused. The desk passes that policy to the opener.
    Finding 10 is settled: `kazsocial_member_may_review` is the same block
    that guards a decision, including required roles. The desk does not
    send the draft to anyone else. Finding 11 is settled: a press must
    match the card's link, and the channel recorded at issue does not
    change.
    Finding 12 is settled: a refused or unknown send is not a completed
    run. The waiting run stores that outcome. A refused send releases its
    answer slot. An unknown send keeps the slot. The approval is marked
    sent only when the send is done. The permit still claims the approval
    before the call, and that claim cannot be cleared.
    Finding 13 is settled: leaving pending writes one
    `approvals.decided` or `approvals.expired` event in that transaction.
    `FlowService._resume_completed` is called by the desk after a verified
    webhook and by intake on each poll and webhook. An approval sends the
    waiting run once. Rejection, expiry, cancellation and a request for
    changes refuse the run and release its answer slot. Supersession does
    not send, and the run stays for the replacement approval. A second
    worker finds the event leased. `_permit_for_claimed` is the governor's
    permit for a claim that has no journal row yet. It does not claim again.
    The send gate is settled: `_deliver` re-reads the feature, the person's
    opt-out and restriction, and the adapter's `check()` before it opens a
    journal. A floor grants only when `allowed is True`. Recovery after a
    claim uses that gate, so an opt-out or a floor that now refuses sends
    nothing. A claim with no journal row sends once.
    Finding 14 is settled. Intake writes one account-bound thread when the
    network reports a conversation id, and `upsert_conversation` keeps the
    first row when two connections insert it. `send_private` requires the
    caller account, the person and the draft's conversation to be the
    interaction's. A conversation-role send uses that thread. No thread is
    a refusal before the permit, and it writes no journal row. The opt-out,
    `kazsocial_private_send_allowed` and `kazsocial_template_send_allowed` run
    before the permit. A network whose `reply_window` capability is an explicit `False` and an account that
    is not `timed` uses window kind `none`.
    Finding 15 is settled. `conv_intake_work` is inserted with the
    interaction and the cursor. `claim_intake_work` hands one pending row,
    or a claim older than 60 seconds, and a second caller does not receive
    it. A model failure releases that row. The other rows in the batch
    still run, and a later poll runs whatever is still pending.
    Finding 17 is settled. `Host.settle` reads the effect first. The
    account is the stored target and the network is that account's
    network. A different account or network is refused before the network
    is asked. A result that names another effect is refused and writes
    nothing. A finished effect is not asked again. An unresolved effect
    (`pending`, `running`, `unknown`) is the only one `kazsocial_apply_reconciliation`
    moves, and it moves the publication and the run in that same
    transaction. Two checks take the row lock, so the second keeps the
    first outcome. Absence releases the answer slot there too. A deleted
    publication stays deleted. The journal's own reconcile also leaves a
    finished row unchanged, and `record_reconciliation` refuses a foreign
    effect id or a foreign account.
    Finding 18 is settled. `_prepare_dispatch` checks the adapter, the
    binding, the method and the role's arguments before a journal row or a
    publication exists. A missing binding is a refusal. Two such deliveries
    overlap and neither writes an unknown effect or a pending publication.
    A `ConfigError`, `PolicyRefused` or `NotWired` from the dispatch itself
    is recorded as refused, and the publication is marked failed. A transport
    failure after the call is still unknown.
    Finding 19 is settled. `add_module` accepts a profile only when the
    module ships it. A module that ships more than one requires the caller
    to name it. The addition uses the same extends chain as `apply_profile`.
    Naming options does not drop an inherited input. A profile that does not
    name the module is not used to add it.
    Finding 20 is settled. `profile_module_catalog` records each module's
    options, shipped profiles, required inputs and network ids.
    `kazsocial_add_module` refuses a missing dependency and an input list that
    is not the profile's. `kazsocial_remove_module` refuses another module's
    option and a list that leaves one of the module's options enabled.
    Finding 21 is settled. An option choice records `off_cause` and
    `removed_with`. A module choice records `kept_floors` false. An off
    made after `remove_module` is the organisation's, so the next addition
    does not turn that option or that module back on.
    Finding 22 is settled. A repeated restoration leaves an
    organisation-off option off and does not raise. `add_module` returns
    the options the database leaves on, read from
    `kazsocial_tenant_option_choices_json`, not the profile's proposal.
    Finding 23 is settled. `kazsocial_profile_lock` is a tenant lock taken
    before `kazsocial_apply_profile`, `kazsocial_add_module`,
    `kazsocial_remove_module` and a deliberate choice read what is enabled.
    The second change waits, then checks again. Adding `security` while
    another connection removes `storage` cannot leave `security` on and
    `storage` off.
    Finding 24 is settled. An upgrade from a 0007 removal does not store
    those options as the organisation's own off. The module is still
    removed, so the origin is `unresolved` and the option stays off.
    An option on a module that stayed on remains `organisation`.
    `add_module` restores the module, leaves the unresolved options off,
    and names them. A deliberate on clears one option and leaves its
    siblings unresolved.
    Finding 25 is settled. The check builds the runtime registry and
    drives intake and each declared action through `Host` and
    `perform_network`. The arguments are the port's types. A result that
    is not `FetchResult` or `EffectResult` fails. A network id without
    that adapter, a bad role, a duplicate binding, a missing method, a
    signature the role cannot call, and an unknown action id fail.
    `kazsocial.testing` may import the registry, the host and the dispatcher,
    and nothing else of those packages.
    Finding 26 is settled for an outside module. A wired method that
    raises `NotWired` or another error fails. `verify_webhook` is false
    for a missing signature, a wrong signature, a stale timestamp and a
    body that is not text. A staff module that is not one of the built-in
    modules must include its simulator.
    The check permit is not issued from `governor/ports.py`. That function
    minted a permit with a random decision id, and any module can import
    another module's ports. The check calls the private factory in
    `kazsocial.testing.permits`. The gate allows `Permit(...)` only in the
    governor and in that module. A module that imports the factory, calls
    `Permit` through an alias, or passes the class to a helper that calls
    it, fails. No public function outside the governor returns a new permit.
    Finding 27 is settled. The deletion proof gives each network its own
    account, writes the probe text before the tombstone, and checks every
    text copy. An insert that does not clear is a failure on its own. A
    later kind change that drops the lift must clear text written while
    the tombstone was lifted.
    Finding 28 is settled. The note trigger clears only a content
    tombstone. A person and a post that share an external id keep the
    post's note. The note write and the content tombstone take one
    transaction lock on the tenant, the account, the subject and the
    external id before either reads the other row. The starter, Bluesky
    and Mastodon each do this. Two connections that overlap a content
    insert and a content tombstone cannot both commit while the note
    still holds text.
    Finding 29 is settled. `kazsocial_add_module` inserts a profile off that
    has no row yet, disabled. The option guard records `off_cause`
    `organisation`, which is the origin `apply_profile` already records.
    An option named in both lists stays on. A later addition does not
    turn the stored off on.
    Finding 30 is settled. `setting_bounds` stores the choice list.
    `kazsocial_setting_problem` refuses a token that is not in that list,
    and refuses a non-number for an integer even when both floors are
    absent. `kazsocial_rules_digest` includes the list. Every declared
    setting is installed, including one with no numeric floor.
    Finding 31 is settled. `add_module` consults the organisation's
    stored governor settings only when the addition names a network.
    Adding an independent module such as `i18n` to an organisation that
    already set the circuit and the approval does not require the
    addition to include `governor`, and writes none of those settings.
    Finding 32 is settled. Intake refuses an item that names another
    account, a network other than the account's, a visibility that is not
    the port's own type, or a kind no installed module registered. The
    batch is refused, not half stored, and no person or interaction is
    written. `advance_intake` makes the same checks against the account's
    stored network before it writes a row.
    Finding 33 is settled. The handle history is written from the stored
    person row, not from the incoming event, so a tombstoned person's blank
    handle records nothing. A trigger on `conv_handles` refuses an insert
    while that person's tombstone applies. After a lift, a new handle is
    recorded again.
    Finding 34 is settled. The desk asks `card_recipients` for the active
    links with a direct chat on its own connection, in one database read,
    so another connection's old links cannot fill a page and hide a
    reviewer. Only a linking request takes an attempt: a code, or a link
    command with a code. An attempt counts inside a 15 minute window, and
    a verified link clears the count.
    Finding 35 is settled. The card is built in the connection's locale,
    in English or Arabic. A chat app without the buttons capability gets
    no buttons, and the text commands instead. A text decision, in either
    language, goes through the same linked-member check as a button
    press.
    Finding 36 is settled. Both guides say a pure method answers the
    closed value and never raises `NotWired`, in a table: `False`, `None`
    and `()`, beside the floors and the capabilities. No guide lets a stub
    call the platform before it raises. A missing header is false, and no
    handshake is `None`.
    Finding 37 is settled. The channel copy command keeps its own
    `riverch.` prefix, so the documented pair registers without a
    collision. The setting example is the starter's `place.contact.email`,
    not a number the starter does not declare. Both guides state what the
    runtime does with polling, webhook and stream intake.
    Finding 38 is settled. Both guides have "From the starter to a working
    path": method-level `Status.WIRED`, `ACTION_METHODS` and the five
    roles, shared and platform action ids, `build_registry` and the
    injected config. Each starter's tests wire one capability to its
    simulator through `AdapterRegistry`, and the guide quotes those exact
    functions as runnable fences. The copied packages run them in
    `test_each_template_installs_and_checks_clean`, and the guides' fences
    run in `tests/test_doc_paths.py`.
    Finding 39 is settled. `kazsocial.kernel.decisions` carries the decided
    numbers with a version, so the check reads no repository document. An
    outside module records its own decision in `decisions.md` beside its
    `module.toml`. The repository document still agrees with the packaged
    set, and a test says so.
    Finding 40 is settled. The check reads the public schema's catalogue
    before and after each migration file, so it knows the tables a module
    actually created. A relation the parser did not see is refused by name,
    and so is one created outside the modules. The row insert, the row
    security probe and the deletion proof run on the actual relations.

    The Mastodon builder's guide gaps (`examples/mastodon/STUCK.md`, items
    1 to 14 and 23) are answered in both guides, under "The answers a
    builder needs" / «أجوبة يحتاجها الباني». Adding a module shows
    `add_module`'s import path, every argument name and type, the `query`
    contract and a runnable call against an organisation that already has the
    Company profile, with four runnable fences from the network starter
    (`demo_add_module` in its tests, and `demo_results`, `demo_response`,
    `demo_reason` in its `checks.py`). The other answers: the check's empty and realistic
    arguments; `NotWired` carries the adapter class's `option_id`; pure
    `accept_challenge` and `receive` return `None` and `()`; the starter's
    webhook header refuses everything until it proves a signature; the port's
    own result types; a floor reads a setting from the adapter config, not
    from `Context`; the token reference lives in the module's table and the
    store arrives under `secrets`; `OutboundResponse` fields; `reason` is a
    `Bilingual` or `None`; `options_on` leaves out private and non-actions;
    "until" gates `start_connect` and `finish_connect`; `send_private`'s
    conversation id is the stored thread, not a status id; "on 127.0.0.1" is a
    request target or the check's database, not a listener; and a hyphenated
    sample token is not renamed by the copy command. `examples/mastodon`
    stays unchanged and still fails the check, as the record.

    The first review's finding 3 is settled. `_network_action_for` in the
    flow service maps the two shared flow actions and otherwise accepts an
    action the module registered as its own action kind, so a module outside
    the repository has a working entry point. `_refuse_public` reads
    `PUBLIC_ACTIONS` for that action, not only the shared list.
    `tests/test_runtime_repair.py::test_an_outside_modules_own_action_runs_through_the_flow`
    runs `placeext.like` through the real governor, the flow service, the
    dispatcher and the effect journal on Postgres, and refuses it on a
    private interaction.

    The first review's finding 33 is settled for the Arabic title: the copy
    command holds the developer's title aside while it replaces the sample
    names, so `نهر PlacePlus` stays exactly as given.
    `tests/test_module_template.py::test_an_accepted_arabic_title_is_not_rewritten`
    fails without that. Finding 8's guide line now names the Postgres link
    store, `PostgresChannelLinks`, and not the abstract port.

    The first review's finding 2 is settled: the option gate requires a real
    `NetworkFloor` for every declared floor, so `floors` returning verdicts
    fails (`tests/test_floor_shape.py::test_floors_returns_network_floors_not_verdicts`).

    The settlement record is now one table line per item of the two reviews
    and the three STUCK records, with a state (`settled`, `partly`, `debt` or
    `platform-side`) and the test that proves it. A settled line must name a
    test. `tests/test_settlement_table.py` reads the table and fails when an
    item is missing or a named test does not exist.

Option ids are not published yet, so this is the last time renaming them is
free. A module declares the prefixes it owns, so most ids stay as they are;
options that change module (such as `behaviour.engagement.*`, which moves
to `governor`) take the new module's prefix now.

## Step 8 leftovers

Settled on 17 Dec 2026. Nothing was wired. The web UI stack is still not
chosen, so `kazsocial.api` and `kazsocial.ui` stay.

### Events

`kazsocial.events.catalog.EVENT_TYPES` is now the event registry. Each module
declares its types in `events.py`. A shared event carries the network in
its payload. An event that only X has is declared by `networks.x`.

| Old id | New home |
|---|---|
| `tenant.created` | `tenancy.organisation_created` |
| `workspace.created` | `tenancy.workspace_created` |
| `member.invited` | `tenancy.member_invited` |
| `member.joined` | `tenancy.member_joined` |
| `member.removed` | `tenancy.member_removed` |
| `role.changed` | `tenancy.role_changed` |
| `config.changed` | `tenancy.setting_changed` |
| `feature_flag.changed` | `tenancy.feature_flag_changed` |
| `sign_in.succeeded` | `identity.sign_in_succeeded` |
| `sign_in.failed` | `identity.sign_in_failed` |
| `api_key.created` | `identity.api_key_created` |
| `api_key.revoked` | `identity.api_key_revoked` |
| `x_account.connected` | `conversations.account_connected` |
| `x_account.disconnected` | `conversations.account_disconnected` |
| `x_account.restricted` | `conversations.account_restricted` |
| `x_account.access_revoked` | `conversations.account_access_revoked` |
| `draft.created` | `conversations.draft_created` |
| `draft.updated` | `conversations.draft_updated` |
| `post.published` | `conversations.publication_published` |
| `post.failed` | `conversations.publication_failed` |
| `post.outcome_unknown` | `conversations.publication_outcome_unknown` |
| `post.deleted` | `conversations.publication_deleted` |
| `reply.published` | `conversations.reply_published` |
| `mention.received` | `conversations.mention_received` |
| `dm.received` | `conversations.private_received` |
| `dm.sent` | `conversations.private_sent` |
| `audience.person_seen` | `conversations.person_seen` |
| `x_compliance.deletion_applied` | `conversations.content_deleted_on_network` |
| `x_token.refreshed` | `x.token_refreshed` |
| `x_token.failed` | `x.token_failed` |
| `chat.received` | `x.chat_received` |
| `chat.sent` | `x.chat_sent` |
| `monitor.matched` | `x.monitor_matched` |
| `community_note.detected` | `x.community_note_detected` |
| `approval.requested` | `approvals.requested` |
| `approval.decided` | `approvals.decided` |
| `approval.expired` | `approvals.expired` |
| `kill_switch.engaged` | `governor.kill_switch_engaged` |
| `kill_switch.released` | `governor.kill_switch_released` |
| `escalation.raised` | `governor.escalation_raised` |
| `post.scheduled` | `schedule.post_scheduled` |
| `schedule.paused` | `schedule.paused` |
| `schedule.resumed` | `schedule.resumed` |
| `campaign.started` | `schedule.campaign_started` |
| `campaign.paused` | `schedule.campaign_paused` |
| `campaign.resumed` | `schedule.campaign_resumed` |
| `campaign.cancelled` | `schedule.campaign_cancelled` |
| `campaign.finished` | `schedule.campaign_finished` |
| `quota.near_limit` | `metering.quota_near_limit` |
| `quota.exhausted` | `metering.quota_exhausted` |
| `plan.changed` | `metering.plan_changed` |
| `invoice.issued` | `metering.invoice_issued` |
| `model.budget_near_limit` | `model.budget_near_limit` |
| `model.fallback_used` | `model.fallback_used` |
| `memory.fact_added` | `memory.fact_added` |
| `memory.fact_changed` | `memory.fact_changed` |
| `memory.forgotten` | `memory.forgotten` |
| `dsr.received` | `privacy.dsr_received` |
| `dsr.completed` | `privacy.dsr_completed` |
| `dsr.rejected` | `privacy.dsr_rejected` |
| `legal_hold.placed` | `privacy.legal_hold_placed` |
| `legal_hold.released` | `privacy.legal_hold_released` |
| `retention.applied` | `privacy.retention_applied` |
| `consent.recorded` | `privacy.consent_recorded` |
| `consent.withdrawn` | `privacy.consent_withdrawn` |
| `breach.recorded` | `privacy.breach_recorded` |
| `tenant.offboarded` | `privacy.organisation_erased` |
| `moderation.flagged` | `moderation.flagged` |
| `webhook.failed` | `events.webhook_failed` |
| `webhook.endpoint_disabled` | `events.webhook_endpoint_disabled` |
| `alert.fired` | `observability.alert_fired` |
| `alert.resolved` | `observability.alert_resolved` |
| `plugin.installed` | `plugins.installed` |
| `plugin.enabled` | `plugins.enabled` |
| `plugin.disabled` | `plugins.disabled` |
| `plugin.removed` | `plugins.removed` |
| `job.dead_lettered` | `jobs.dead_lettered` |
| `effect.outcome_unknown` | `effects.outcome_unknown` |
| `effect.reconciled` | `effects.reconciled` |
| `secret.rotated` | `security.secret_rotated` |
| `encryption_key.rotated` | `security.encryption_key_rotated` |
| `audit.exported` | `audit.exported` |
| `audit.chain_broken` | `audit.chain_broken` |
| `backup.completed` | `backups.completed` |
| `backup.failed` | `backups.failed` |
| `restore_drill.completed` | `backups.restore_drill_completed` |
| `migration.applied` | `storage.migration_applied` |
| `object.malware_found` | `objects.malware_found` |

Flows already declared `flows.created`, `flows.updated`, `flows.paused`,
`flows.run_started`, `flows.run_finished`, `flows.run_refused` and
`flows.run_unknown`. Those ids did not change.

### Flags, alerts, pages, permissions, operations

| Old | New home |
|---|---|
| feature flag `community_notes` in `kazsocial.config.flags` | `x.community_notes` in `kazsocial.modules.networks.x.flags` (registry kind `flags`) |
| alert `privacy.x_compliance_failed` | `privacy.network_compliance_failed` |
| alert `x.token_failed` | `network.token_failed` |
| page `x_accounts` `/x-accounts`, option `ui.page.x_accounts` | page `network_accounts` `/network-accounts`, option `ui.page.network_accounts` |
| page `x_account` `/x-accounts/{x_account_id}`, option `ui.page.x_account` | page `network_account` `/network-accounts/{account_id}`, option `ui.page.network_account` |
| page `x_quota` `/x-accounts/quota`, option `ui.page.x_quota` | page `network_quota` `/network-accounts/quota`, option `ui.page.network_quota` |
| page `x_apps` `/x-accounts/apps`, option `ui.page.x_apps` | page `network_apps` `/network-accounts/apps`, option `ui.page.network_apps` |
| page `x_compliance` `/governance/x-compliance`, option `ui.page.x_compliance` | page `network_compliance` `/governance/network-compliance`, option `ui.page.network_compliance` |
| permission `x_account.view` | `network_account.view` |
| permission `x_account.connect` | `network_account.connect` |
| permission `x_account.manage` | `network_account.manage` |
| permission `x_account.profile` | `network_account.profile` |
| permission `x_app.view` | `network_app.view` |
| permission `x_app.manage` | `network_app.manage` |
| `X_OPERATIONS`, `x_operation_ids` in `kazsocial.options.anchors` | `operation_ids` in the same file. It still reads `networks/x/adapters/operations.json`. Options cannot import that adapter. |
| parameter `x_account_id` on notification rules, `rules_for`, `record_post` and `CampaignService.create` | `account_id`, the connected account. The campaigns table already uses that column name. |

The X REST resources stay in `kazsocial.api.resources`. `Resource` sits in the
API package, and a module cannot import it. The accounts resource names
`ACCOUNT_DETAILS_TABLE` from `kazsocial.modules.networks.x.ports`, whose value
is the table `x_account_details`. The pages stay in `kazsocial.ui` for the same
reason: `Page` lives there. Both packages stay until the UI stack is chosen.

### What left the legacy tree

| Old | New home |
|---|---|
| `kazsocial.ports.plugins` (`PluginManifest`, `PluginRegistryPort`, `PluginInstallation`, `InstallStatus`) | `kazsocial.modules.plugins.ports` |
| `kazsocial.adapters.storage.plugins.PostgresPluginRegistry` | `kazsocial.modules.plugins.adapters.postgres.PostgresPluginRegistry` |
| table `plugin_installations` in `kazsocial/db/migrations/0022_plugins_backups.sql` | `kazsocial.modules.plugins.migrations/0001_plugins.sql`. The legacy file stays as a stub so its version does not shift. |
| options `plugins.*` in `kazsocial.options.areas.platform` | `kazsocial.modules.plugins.options`. The ids are unchanged. |
| `kazsocial.services.effects.service.EffectService` (`perform`, `dispatch_pending`, `reconcile_unknown`, `resolve_by_person`) | `kazsocial.modules.effects.services.service.EffectService` |
| `SUPPORT` name `kazsocial.authz` | removed. There is no such package. Permissions and roles are tenancy's, under `authz.` |

`kazsocial.plugins` (discovery, compatibility, signatures, wiring) stays. Those
functions are the loader, they are already wired, and docs/08 puts that
loader with the kernel rather than in a product module. The plugins module
is not named by any profile, so a profile does not turn it on. The table is
still created. The loader does not ask the profile.

`EffectService` takes two private protocols, `_StopSwitch` and `_Outbox`,
in its own file. The governor's `KillSwitchPort` satisfies the stop switch.
The events module's `OutboxPort` satisfies the outbox. Effects does not
import either module: the governor is a higher layer, and events already
requires effects. The stop switch is not redeclared as an effects port.

The permission and role catalogues still live in tenancy's `services/`.
Only the ids that named an X account or an X app changed. Moving every
permission into `permissions.py` would rename the whole catalogue so each
id sits under a module prefix. That rename is not part of this step.

`KEPT_UNTIL` in `tests/test_no_x_names_below_networks.py` is empty. Step 10
renamed the catalogue copy so a lower module does not name a platform.

## Open questions

1. **X: self-hosted installs.** X's restricted use cases say that requiring
   end users to register their own apps to use a tool can bring enforcement
   against the tool, its apps, its customers and its users. Does that cover
   a free, self-hosted install in which each operator runs their own app for
   their own account? Ask X in writing before the first public release.
2. **X: outside models.** May X content be sent to an outside model to draft
   a reply? The pages read do not say. Until X answers, the profiles offer
   local models first.
3. **X: a public company account.** May a public company account be watched
   without that organisation's consent? A person's account is watched only
   with a consent record, and the watch never replies on its own. Until X
   answers, a company account is not watched without consent.
4. **X: live reads of people.** May the members of an X List, and the hosts
   of a Space, be read live from X and not stored? `x.workflow.lists.members`
   and the host list on `x.workflow.spaces.get` stay declared and are off in
   every profile until X answers.
5. **X: one post by its link.** May a member open one post by its link and
   ask for a draft, with no monitor and no stored history of the author?
   `x.workflow.draft.from_link` is declared in 10d and stays off in every
   profile until X answers.
6. **XDK.** The X module depends on `Client.session`, which XDK does not
   document. Ask X to support a caller's session and raw responses.
7. **Borderline places.** Calendars (`jobs` or `i18n`) and escalation
   records (`conversations` or `governor`) are settled during the move.
8. **xAI terms.** Not yet read; needed only if Grok through the xAI API is
   offered as a model.
9. **X: how long a private conversation stays open. Settled.** The owner
   read the Automation Rules on help.x.com on 23 December 2026. They state no
   time limit. They do say that no follow-up is sent after an interaction the
   person started has ended. An X account's reply window is therefore `none`,
   and `x.floor.private_after_contact` requires the private message that the
   send answers. X does not define when an interaction ends.
