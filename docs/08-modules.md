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

KazmaX declares every capability it will ever offer from day 0. This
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
kazmax/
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
`INTERACTION_KINDS`, `NETWORKS`, `METRICS`). Each entry has a text `id` and a
`Bilingual` `title`; `kazmax.kernel.registry.Declaration` is the plain form.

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
through one entry-point group, `kazmax.modules`. Today's plugin loader, which
finds adapters and options through entry points and reads a manifest, grows
into the module loader. A third-party module can bring tables, events,
options, permissions, settings, routes, pages, tools, flow triggers and
actions, and a whole network, under the same rules as a built-in one.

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
new ones cover them. The new gates are in `kazmax.kernel.gates`, and
`tests/test_kernel_gates.py` runs them.

While the code moves, two allowances hold, and both end with the move: a
module may import the legacy contracts in `kazmax.ports`, and a module's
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
   through its port.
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

- **No permit, no outward action.** `Permit` is a kernel type that only the
  `governor` creates (a gate checks this). The effect journal refuses to
  begin an action on a network without a permit, so the stop-all switch and
  every other check cannot be skipped by a module that forgets to ask. A
  permit names the action, the account and the decision behind it, and it
  expires within seconds. Deliveries to staff, such as notifications,
  approval cards and outgoing webhooks, go through the journal without a
  permit, so that alerts still arrive during a crisis.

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
| `ApprovalAction` in `ports/approvals.py` | action kinds | any module |
| `XInboxKind` | interaction kinds | `conversations` and the network modules |
| permissions, settings, tools, routes, pages | registries | each module |

Lists that are rules of the framework itself stay closed, for example the
outcome of an action (done, refused, unknown), the subject levels (allowed,
careful, forbidden) and the status of a fact.

## Profiles

A profile is a list of modules, options and default settings, kept as data
(`profiles/*.toml`). Installing with a profile turns on its set; nothing in
the code differs between profiles, and an organisation can change any
choice afterwards.

| Profile | Turns on | Defaults |
|---|---|---|
| Personal | one organisation, local account, `conversations`, `models` (local model or own key), `memory`, `governor`, `agent`, `flows`, `networks.x`, Telegram in `channels` | One X account. Answers summons, mentions and DMs from people who wrote first, within X's rules, with no approval. Docker Compose install |
| Small business | Personal, plus `knowledge`, the unified inbox, `analytics`, Teams | Approvals in Telegram or Teams, business hours, a knowledge collection the agent may quote |
| Corporate | Small business, plus single sign-on, `audit` exports, `metering`, `evals` | Roles, approval chains, quotas per workspace |
| Government | Corporate, plus `privacy` (retention, legal holds), the offline bundle | Approval for every public action, closed circuit, data kept in the country. Needs X's Enterprise tier and an approved use case |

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
| Send through KazmaX's transport | It uses one `requests` session (`Client.session`), with no parameter to pass your own. It is synchronous only, and its timeout is none by default | Mount KazmaX's transport (proxy, pinned addresses) on that session. Run every call in a worker thread so the event loop never blocks. Always set a timeout; a timeout after a write is an unknown outcome |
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
| DMs only after the person wrote first, with an easy opt-out | `x.floor.private_after_contact`. The opt-out words stop all further messages at once |
| Storing DM content needs the person's express, informed consent | `memory` keeps DM content only with a consent record in `privacy` |
| No profiling, tracking or monitoring of users without consent; no surveillance | Per-person memory and counters need consent: a notice on first contact, a link to the privacy policy, and "forget me". Watches of named people stay off until X answers the open question below |
| Never infer or store health, negative financial status, political or religious views, ethnicity, sex life or orientation, trade union membership or criminal activity | Memory's sensitive-trait guard covers stated preferences too; nothing is inferred from likes or posts |
| Linking an X user to an identity outside X needs their opt-in | `conversations` makes identity links only with consent |
| Delete or update stored content within 24 hours of a request from X or the account owner, or when it is deleted, protected or suspended on X; delete all X data within 10 business days if API access ends | The X compliance jobs and the forget path meet these times; an alert fires before they are missed |
| No training or fine-tuning of models on X content (only Grok is excepted) | `models` refuses fine-tuning jobs on content from a network module; evaluations may use it, training may not |
| Do not redistribute X content beyond the limits, nor make it public | No real X content in the repository, not even in tests; the simulator uses made-up posts |
| Government use needs the Enterprise tier, and X may refuse it | The Government profile says so before install |
| Label the account as automated, say in the bio who runs it, and link it to a person's account | `x.floor.automated_label`. Also `behaviour.automation_disclosure` and `XConnectionPolicy.require_automated_label` |
| Likes, follows and list changes happen only when the signed-in person does them. No auto-like, bulk like, or sold engagement | `x.floor.user_initiated_like`, `x.floor.user_initiated_follow`, `x.floor.user_initiated_list` |
| Do not display X content in an iframe | The UI renders a post, or uses X's own embed, and does not put the post in an iframe |
| Do not store a location on its own. Keep it only with the post it belongs to | A network module does not split a geotag out of a post |
| Do not ask for or store an X password | Sign-in is OAuth. The vault holds tokens, never a password |
| Show the person the exact text, and any location, before it is published | `x.floor.show_before_send`. The draft and the approval show the text that will be sent |
| An AI reply needs no separate written approval from X when it follows these rules, and it does not impersonate a person | `x.floor.no_impersonation`. The same floors apply, and `x.floor.automated_label` still applies |
| A message to a new follower who did not write first is an unsolicited direct message | `x.floor.private_after_contact`. Not a flow |

## X tables, table by table

Decided 16 Dec 2026, before the merge. A post or a person that reached the
account is a conversations row. An `x_` table remains only for what X alone
has. The same post is never stored in both. `x_account_id` on a remaining
table points at `conv_accounts`. Conversations sits below behaviour and the
agent, so a draft does not reference `personas` or `agent_runs`; that link
stays on the higher module.

| Table | Decision | Why |
|---|---|---|
| `x_apps` | Keep | An organisation's own X app: client id, secret references, plan. |
| `x_accounts` | Replace the shared part | Handle, display name, status and workspace are `conv_accounts`. What X alone has (app, sign-in kind, scopes, automated label, managing account, protected, verified type) stays in `x_account_details`, keyed by the connected account. |
| `x_tokens` | Keep | Vault references for X access and refresh tokens. `x_account_id` becomes the connected account. |
| `x_auth_attempts` | Keep | Short-lived X sign-in: state hash and the PKCE verifier reference. |
| `x_monitors` | Limit | See point F. |
| `x_stream_rules` | Keep | A filtered-stream rule registered with X. It follows the monitor's limit. |
| `x_webhook_subscriptions` | Keep | The webhook id and CRC time X assigns. |
| `x_quota_ledger` | Keep | X's own quota window. This is `x.quota_used`, not a shared metric. |
| `x_usage_snapshots` | Keep | X's project cap and the day's use. |
| `x_compliance_jobs` | Keep | An X compliance job id and whether its results were applied. |
| `x_posts` | Keep only what is not an interaction | A post aimed at the account is `conv_interactions`. `x_posts` remains for a quoted post or a thread post that is not itself an interaction. `raw` is dropped: nothing reads the unparsed payload. `body` stays because a quote is shown with the reply. The author id stays on that row because the quote names its author; it is deleted with the post. |
| `x_mentions` | Replace | The mention is `conv_interactions` of kind `conversations.mention`. Triage status, priority and the assignee are `conv_inbox_items`. |
| `x_threads` | Keep | The order of an X thread the account publishes. The text of each item is a draft. |
| `x_drafts` | Replace | `conv_drafts`. |
| `x_draft_versions` | Replace | `conv_draft_versions`. X-only fields go in `extras`. |
| `x_thread_items` | Keep | Position in the thread. The wording is the draft. |
| `x_media` | Keep | X upload state: media key, processing, alt text, expiry. The file itself is `media_objects`. |
| `x_polls` | Keep | Options, duration and the results X reports. The options text is the draft version's `extras` when it is still a draft; the published poll row is X's result. |
| `x_publications` | Replace | `conv_publications`. |
| `x_dm_conversations` | Replace | `conv_threads` with private visibility. |
| `x_dm_events` | Replace | `conv_interactions` of kind `conversations.private_message`. |
| `x_chat_conversations` | Replace the conversation, keep the encryption flag | The conversation is `conv_threads`. `encrypted` is what X alone has, so it stays on `x_chat_state` keyed by the thread, with no participant list and no message text. |
| `x_chat_messages` | Replace | `conv_interactions`, private. Encryption state is `x_chat_state`, not a second copy of the text. |
| `x_lists` | Keep | An X List the account owns: X's list id, name, private flag, member count. Not the members. |
| `x_list_members` | Remove | See point F. |
| `x_spaces` | Keep | An X Space: id, state, schedule, host ids of that Space. |
| `x_communities` | Keep | An X Community the account joined: id, name, access, joined. |
| `x_bookmarks` | Keep | Posts the connected account bookmarked. A post id, not a person. |
| `x_likes` | Limit | See point F. |
| `x_follow_snapshots` | Remove | See point F. |
| `x_account_activity_events` | Keep | X's delivery envelope until it has been turned into an interaction. `payload` is deleted once the interaction exists. |
| `x_post_metrics` | Keep | Counts X reports for a post the account published. No person id. |
| `x_user_metrics` | Limit | See point F. |
| `x_trends_snapshots` | Keep | Trends for a place. No person. |
| `x_community_notes` | Keep | A Community Note on a post: X's note id, status, summary. Deleted when X deletes the note. |
| `x_monitor_matches` | Limit | See point F. |
| `x_inbox_items` | Replace | `conv_inbox_items`. |

### Point F: rows that can name a person who did not agree

X's rule is "no profiling, tracking or monitoring of users without consent"
(docs/08, "X's rules as floors"). Watches of named people stay off until X
answers the open question. The Developer Guidelines do allow a dashboard of
public brand mentions. A like, follow or list change is allowed only when
the signed-in person does it.

| Table | X rule | Consent | What happens |
|---|---|---|---|
| `x_monitors` | Brand-mention dashboard is a valid use. Watching a named person is monitoring without consent. | The kept row has no user id, so it has no consent record. | Kinds `account`, `competitor` and `list` are removed. Keyword, query, hashtag, cashtag, domain, brand, trend and news stay. |
| `x_monitor_matches` | The same brand-mention rule. A match stores a post id, not a user id. | No consent record, because no person is stored. Joining the match to an author is not allowed. | Kept only for a monitor of a remaining kind. |
| `x_follow_snapshots` | No rule allows a list of who followed or unfollowed. | Would name other people. | Removed. The connected account's own follower count stays on `x_user_metrics`. |
| `x_list_members` | The list-change floor allows the signed-in person to change a list. It does not allow a stored list of those people. | Would name other people, and no rule allows keeping them. | Removed. `x_lists` keeps the list's own id, name and member count. |
| `x_likes` | A like is allowed when the signed-in person does it. Another person's like is monitoring. | The kept row is the account's own action and stores a post id, not a person, so no consent record. | `direction` and `x_user_id` are dropped. Inbound likes are removed. |
| `x_user_metrics` | The account's own counts are not a profile of someone else. | No other person is stored, so no consent record. | `x_user_id` must be the connected account's own id. Any other user id is refused. |

### Columns that are dropped, and why

These do not fit a column every network would have, and they are not kept on
an `x_` table.

| From | Column | Why it is dropped |
|---|---|---|
| `x_accounts` | `handle`, `display_name`, `profile_image_url`, `status`, `connected_at`, `workspace_id`, `x_user_id` | They are `conv_accounts` (`external_id` is `x_user_id`). |
| `x_posts` | `raw`, `body_folded`, `entities`, `referenced`, `source`, `possibly_sensitive` | `raw` is the unparsed payload and nothing reads it. The fold is derived. Entities and references are X's payload, not a second copy we keep. Sensitivity is the interaction's own flag when the post is an interaction; a quote does not need a separate copy. |
| `x_mentions` | `received_via`, `ignored_reason` | How X delivered it is the intake cursor, not the mention. The reason it was ignored is the flow run. |
| `x_drafts` | `persona_id`, `agent_run_id` | Conversations is below behaviour and the agent. The link stays on those modules. |
| `x_drafts` | `reply_to_x_post_id`, `quote_x_post_id`, `mention_id`, `scheduled_for`, `campaign_id` | Reply and quote point at `conv_drafts.in_reply_to_id` or, for a quote that is not an interaction, at `x_posts`. A mention is the interaction. Schedule and campaign belong to scheduling. |
| `x_draft_versions` | `agent_run_id`, `weighted_length`, `moderation_result_id`, `media_ids` | The agent link stays on the agent. Weighted length and the moderation id are X and moderation details in `extras`. Media upload state is `x_media`. |
| `x_publications` | `approval_request_id`, `published_by_kind`, `deleted_by`, `owned` | Approval is the governor. Who published is the member on the effect. Ownership is "the account published it", which `conv_publications` already is. |
| `x_dm_conversations` | `participant_x_user_ids` | The people who wrote are interactions. A stored participant list is a list of people. |
| `x_dm_events` | `attachments` | Files are `media_objects`. The event text is the interaction. |
| `x_chat_conversations` | `participant_x_user_ids`, `kind`, `status`, `last_message_at` | The thread and its messages are conversations. Only `encrypted` remains, on `x_chat_state`. |
| `x_chat_messages` | `body` | The text is the interaction, once. |
| `x_inbox_items` | `mention_id`, `dm_event_id`, `chat_message_id`, `monitor_match_id`, `community_note_id`, `author_x_user_id`, `handled_by` | One inbox row points at one interaction. The author is the interaction's person. Who handled it is the assignee. |
| `x_follow_snapshots` | the whole table | Point F. |
| `x_list_members` | the whole table | Point F. |
| `x_likes` | `direction`, `x_user_id` | Point F. |
| `x_monitors` | kinds `account`, `competitor`, `list` | Point F. |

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
   **Done 11 Dec 2026:** `kazmax.kernel` (manifest, loader, registries,
   `Permit`, gates) and `tests/test_kernel_*.py`. In step 3, `kazmax.core`
   became part of the kernel, and `kazmax.ports.base` became `kazmax.kernel.base`.
2. `conversations` and the network contract. This step also lets a module's
   options join the catalogue: `Option.area` takes one of today's areas, so
   it must accept a module id instead.
   **Done 11 Dec 2026:** `kazmax.modules.conversations` (layer 3): the shared
   records and their `conv_*` tables, `ConversationStorePort`, `NetworkPort`,
   interaction and action kinds, event types, 17 options, and stub adapters
   (Postgres, in-process, and a made-up network for tests). `Option` and
   `Status` now live in `kazmax.kernel.options`; a module's options carry its
   id as their area. Until the step 3 modules exist, it declares no
   `requires` and uses their legacy contracts. The legacy X and audience
   tables (`x_inbox_items`, `audience_people` and so on) stay until steps 4
   and 6 move their users. Escalation records are left to the governor
   (step 5).
3. Move the layer 1 and layer 2 modules, and fix their Python and SQL
   mismatches as each module's tables move.
   **Done.** 3a (done): `kazmax.core` became part of the kernel, and
   `kazmax.ports.base` became `kazmax.kernel.base`. 3b, `storage` (done): its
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
   loop are in `kazmax.modules.flows`. Nothing is wired.
   **Analytics done 16 Dec 2026.** `kazmax.modules.analytics`. Shared metrics
   are the `METRICS` registry. `x_quota_used` is not one of them.
   **Evals done 16 Dec 2026.** `kazmax.modules.evals`. Nothing in step 5 is wired.
6. Move X into `networks.x`, with XDK only and its floors.
   **6a, the move, 16 Dec 2026.** The contract, services, adapters, tables
   and options are in `kazmax.modules.networks.x`. `client_v2` is gone.
   XDK is the only client, behind `XApiPort`, and it is not wired. The X
   record classes and the `x_*` tables still disagree, so the records do not
   name the tables yet. The next commit keeps an `x_*` table only when X
   alone has that idea, and reconciles the records that remain.
   Before the move, on 16 Dec 2026: an active flow's scope and its id agree
   (person, circuit, workspace). Deleting a workspace stops the flow, as
   deleting a person or a circuit does. Deleting who created the flow does
   not. `flow_answers` keeps the answer slot after the interaction is removed:
   the account and a keyed digest of the post id, no text. The run, its
   interaction and its slot name one account. The schema test
   refuses to drop a database whose name does not contain `test`.
7. The profiles.
8. Rewrite [docs/06-architecture.md](06-architecture.md),
   [docs/07-conventions.md](07-conventions.md) and [AGENTS.md](../AGENTS.md)
   for modules, and run `scripts/gen_catalog.py --write`.
9. The first working path: the Personal profile, X summons and mentions by
   polling, first on the simulator, then on a live account; a local model;
   approvals in Telegram; Postgres. A module's contract becomes `frozen`
   only once a working path runs through it.

Option ids are not published yet, so this is the last time renaming them is
free. A module declares the prefixes it owns, so most ids stay as they are;
options that change module (such as `behaviour.engagement.*`, which moves
to `governor`) take the new module's prefix now.

## Open questions

1. **X: self-hosted installs.** X's restricted use cases say that requiring
   end users to register their own apps to use a tool can bring enforcement
   against the tool, its apps, its customers and its users. Does that cover
   a free, self-hosted install in which each operator runs their own app for
   their own account? Ask X in writing before the first public release.
2. **X: outside models.** May X content be sent to an outside model to draft
   a reply? The pages read do not say. Until X answers, the profiles offer
   local models first.
3. **X: watches.** Does watching a named account count as monitoring users
   without consent? Until X answers, watches of named people stay off in
   every profile, and a watch never replies on its own.
4. **XDK.** The X module depends on `Client.session`, which XDK does not
   document. Ask X to support a caller's session and raw responses.
5. **Borderline places.** Calendars (`jobs` or `i18n`) and escalation
   records (`conversations` or `governor`) are settled during the move.
6. **xAI terms.** Not yet read; needed only if Grok through the xAI API is
   offered as a model.
