# Progress and handoff

This is the living record of the work: where the project is, what was built,
where the last agent stopped, and where the next one starts. Every agent
updates it before it stops (the rule is in [AGENTS.md](../AGENTS.md),
"Record your work before you stop").

The plan itself is in [docs/08-modules.md](08-modules.md), "The move, in
order". This file says how far along that plan the code is.

## Start here

*25 Dec 2026.* If you take over the work, read this section first.

- **31 Dec 2026, branch `fix-rest2` (local only: not merged, not pushed, no PR).** Two medium
  items of [first-run-open.md](first-run-open.md) are fixed test-first, and their detail, tests
  and read-inventory lines are recorded under "Settled by `fix-rest2`" there:
  1. A moderation rule added **after** a person approved no longer rides that old yes. The
     approved-resume path detects the changed rules and asks the same person again under a new
     request; the shared hand-off refuses to send under the stale approval.
  2. A failed **read** behind the embedding call is raised instead of being swallowed into a
     words-only search; a missing/unreachable model still falls back.
  **The branch is green on the owner's PC: on 1 Jan 2027
  `python scripts/run_tests.py --together 8` reported `5442 passed. Clean.`** (33 parts,
  each with its own disposable Postgres; the 15 Helm tests and the 96 schema tests included).
  The first full run the same day counted 5,439 passed with three not counted: two were the
  missing `openssl` on the runner's `PATH` (the Discord example's signature cross-check and
  `test_http_client.test_tls_is_verified`; Git's `usr\bin` provides it), and one was a real
  gate miss in this branch's first fix — the new Governor helper was public; it is private
  since `a31c8cf4`. The second run had `uv` (`%USERPROFILE%\.local\bin`), Helm 4.3.3
  (`G:\GitHubRepos\KazSocial-Works\helm`) and OpenSSL (`C:\Program Files\Git\usr\bin`) on
  `PATH` and was fully clean. Targeted runs before that covered `test_private_approval.py`
  (69), `test_runtime_repair.py` (209), `test_knowledge_core.py` (24), the moderation and
  knowledge-document suites, `test_platform_adapters.py` (370), the gate files (204), the
  composition/company/agent proofs (53), and the two affected sweep shards.
  **Linux CI is green too.** The branch is PR [#6](https://github.com/KazmaAI/KazSocial/pull/6);
  after the repository became public (MIT, see decision 2 and `LICENSE`), run
  [53059943079](https://github.com/KazmaAI/KazSocial/actions/runs/53059943079) passed `quick`
  and all eight test jobs on Ubuntu (the hosted image supplies Helm and OpenSSL; no Linux-only
  fix was needed). Both checks the plan asked for — the full PC run and the Linux run — are
  clean. The PR waits for the owner's word to merge to `main`.
- **Branch.** `main` holds the first version, closed on 25 Dec 2026. Branch from it.
  Nothing goes to `main` before a clean full run. One on the owner's PC is enough (the
  owner, 25 Dec 2026). Do not open a pull request before 1 January 2027: it starts a run
  on GitHub Actions, whose minutes return then.
- **Tests.** The fourth full run on the owner's PC (commit `dd5244d1`, 25 Dec 2026)
  passed 5,437 of 5,439. The two others are the Helm chart tests, which had no `helm`
  there. With Helm 4.3.3 the whole of `tests/test_round6_deploy.py` passed (15 of 15) the
  same day. Only documents changed between the two runs. Nothing has run on Linux yet.
  Run all with `python scripts/run_tests.py --together 8` (Docker, and `helm` on PATH).
- **The owner's rule now.** The first version is closed, and nothing new is built until
  the owner chooses a second. What is open is in [first-run-open.md](first-run-open.md)
  and under "Known debts".
- **Nothing new is built after this.** `web-connect` (Instagram, Messenger and
  WhatsApp connected in the browser; the first organisation still needs the
  `first-org` command, see `docs/progress-web-connect.md`), `escalation` (the next
  person is asked, `docs/progress-escalation.md`) and `fix-sweep` are joined.
- **Next, in order:**
  1. The full run on GitHub Actions (Linux) in January, as a second check. Repair what
     it finds.
  2. The owner chooses what the second version holds.
- **Postponed by the owner** (25 Dec 2026): the one audit of the whole and the two
  proof rounds. Do not start them, or any outside review, until the owner says so.
  They come before a real account is connected. The audit reads
  `modules/security/adapters/websocket.py` first.
- **Not before all that:** connecting a real account. The owner decides when.
- **Not in this version:** what "Known debts" and
  [13-routes-not-built.md](13-routes-not-built.md) list.

## Where we are

*Last updated 25 Dec 2026. `main` is the first version: 5,439 tests, all passed on the
owner's PC (the two Helm chart tests in a run of their own), and 2,852 options. The full
run on GitHub Actions (Linux) has not seen it yet. Finish line (the owner,
24 Dec 2026): two proof rounds in a row with no serious problem, each an outside
builder with the guide alone and an outside review. Serious means a message sent
twice or without approval, a lost message, one organisation seeing another's
data, deleted words kept, or a platform that cannot be added without changing
the core. Critical and high problems are repaired. Medium and low ones are
written under "Known debts" for later work and do not restart the count. The
count is zero.*

What is merged, each with its own record:

| Record | What |
|---|---|
| `docs/progress-send-records.md` | One send path keeps what it sent and what it could not learn |
| `docs/progress-fix-intake.md` | Intake keeps a message until it is answered |
| `docs/progress-fix-privacy.md` | Private text is cleared, and outbound requests are pinned |
| `docs/progress-org-settings.md` | An organisation's settings reach the modules |
| `docs/progress-guide-answers.md` | The guide answers what outside builders asked |
| `docs/progress-grok-check.md` | The module check, its codes and its hostile inputs |
| `docs/progress-could-not-tell.md` | A failed read ends nothing, releases nothing and sends nothing |
| `docs/progress-small-debts.md` | Link-code lifetime, Bluesky rate limits, connection history |
| `docs/progress-line-approve.md` | Private replies need approval, and a send can wait for its time |
| `docs/progress-line-inbound.md` | Platform deletions, blocks, reply tokens and a secret for each account |
| `docs/progress-line-start.md` | From an empty database to one approved reply |
| `docs/progress-line-setup.md` | Public calls to set up an organisation; a suspended one stops; a narrow runtime role |
| `docs/progress-line-rebuild.md` | The LINE example without workarounds; publications repaired from the journal |
| `docs/progress-round4-send.md` | An attempt's lease, one settlement for each send, and a last read before the handoff |
| `docs/progress-round4-approval.md` | Approvals follow the present setting and membership; the runtime role changes in one step |
| `docs/progress-gap-events.md` | A delivery that fails after it was accepted, opt-out words for every network, edited messages |
| `docs/progress-gap-webhook.md` | One way in for a network's webhook, its challenge secret, templates, approvals of several accounts at once |
| `docs/progress-round4-check.md` | The module check refuses a send before a bad permit is refused, runs a wired intake to its end, and names the failing line |
| `docs/progress-round4-worker.md` | A hanging platform or organisation holds up no other |
| `docs/progress-round5-send.md` | Action stop switches, template revisions, and settings asked again at the handoff |
| `docs/progress-round5-intake.md` | Stale saves, edits, opt-out words, webhook addresses and mismatched threads |
| `docs/progress-round5-check.md` | The check drives a signed webhook through intake; a runtime role with indirect rights is refused |
| `docs/progress-gaps-receive.md` | Polled networks are read on a schedule, a deleted person is erased, and a public request to stop counts |
| `docs/progress-gaps-staff.md` | Staff cards lose removed words, quiet hours hold a reply, plain refusals, and a module says whether the terms were read |
| `docs/progress-round6-quiet.md` | Quiet hours, crisis watch and approvals that wait |
| `docs/progress-round6-poller.md` | Polling: deadlines, schedules and accounts that hang |
| `docs/progress-round6-people.md` | Blocks, early requests to stop and deleted people |
| `docs/progress-round6-checks.md` | The module check and the start of an installation |
| `docs/progress-round6-deploy.md` | The image prepares its own database, from locked packages |
| `docs/progress-round6-guide.md` | What an outside Matrix builder could not learn from the guide |
| `docs/progress-round6b-send.md` | A second draft, a closed circuit, daily limits, expired approvals and permits |
| `docs/progress-round6b-desk.md` | Link codes in groups, answered presses, and the Discord and Slack examples |
| `docs/progress-round6b-check.md` | The module check: correct modules pass, and every column with words is proved deleted |
| `docs/progress-round6b-inlet.md` | Deleted edits, unreadable messages, and an account that needs a new sign-in |
| `docs/progress-round6b-edge.md` | Webhook challenges and signatures as data, who may remove whom, and lookalike addresses |
| `docs/progress-round7-send.md` | Expired approvals, third drafts, suspended members and early requests to stop |
| `docs/progress-round7-desk.md` | One stopped desk holds up no other, unreadable key files, and refused LINE sign-ins |
| `docs/progress-round7-check.md` | Deleted edits in any order, and the deletion kind the runtime writes |
| `docs/progress-round7-inlet.md` | One webhook address for many organisations, answers made for a delivery, and refusals staff hear of |
| `docs/progress-round8-send.md` | Permits that never outlive an approval, edits during a send, blank ids, and floor words that are not kept |
| `docs/progress-round8-inlet.md` | A shared webhook address never guesses whose a message is, and the check proves the first copy and the first poll |
| `docs/progress-round8-consent.md` | A platform rule can demand a person, withdrawn consent erases, and a platform's storage limit |
| `docs/progress-round9-inlet.md` | One webhook address for one organisation, one holder of an account, and housekeeping that hangs |
| `docs/progress-round9-erase.md` | A withdrawn connection is closed for good, and one platform message gets one answer |
| `docs/progress-round9-guard.md` | The core stops a module's second send, late send and send after a lost answer |
| `docs/progress-round9-check.md` | The module check: what it proves, and what it says it does not |
| `docs/progress-round9-examples.md` | Secrets in logs, wrong times in the LINE example, and an account in standby |

The vault, the connection store and staff webhooks (`ChannelService.receive_webhook`)
came from `modules-step-5`. A webhook body is verified before anything in it is
answered, and no HTTP server is included yet.

The fourth outside review found 23 problems, and the fixes of all 23 are
merged. An outside developer built a WhatsApp module from the guide alone, and the
core gaps it showed are closed: see the two `progress-gap` records.

The fifth outside review found 20 problems, and the fixes of all 20 are
merged (the three `progress-round5` records). Outside developers built Telegram
and Reddit modules from the guide alone, and the gaps they showed are closed
(the two `progress-gaps` records). The project is renamed to KazSocial
(decision 1).

The sixth proof round was not clean. An outside review found 24 problems, a
second, deeper one confirmed 36 more, and an outside developer built a Matrix
module from the guide alone and listed 18 places where it stuck. They are
repaired in the `progress-round6` and `progress-round6b` records, apart from
what those records list as open and installations made under the old name, of
which there are none.

The seventh proof round did not count. An outside review found 20 problems, 14
of them serious, and an outside developer built an Instagram module from the
guide alone: it works, and it showed five more serious gaps. All 19 are repaired
in the `progress-round7` records. The medium and low ones are under "Known
debts".

The eighth proof round did not count either. An outside review found 15
problems, 8 of them serious, and an outside developer built a YouTube comments
module from the guide alone: it works, and it showed three more serious gaps.
All 11 are repaired in the `progress-round8` records, with one more found when
they were put together: a platform rule that asks for a person kept its own words
about a private message. The medium and low ones are under "Known debts".

The ninth proof round did not count. An outside review in two halves found 28
problems, 21 of them serious. Two repairs, of shared webhook addresses and of
erasing after withdrawn consent, failed a second review, so the owner chose
simpler designs (decisions 13 and 14). The core now stops the serious mistakes
of a module while it runs (decision 15). The repairs are in the
`progress-round9` records and joined on the branch `round9`. All of
it is tested since 25 Dec 2026 and is on `main`.

**The first usable version (since 25 Dec 2026).** The owner asked for the parts to
be built side by side and for one audit at the end instead of an audit of each
step. The first version is X, WhatsApp, Instagram, Messenger, approvals in
Telegram, three kinds of model provider, memory, knowledge, content checks and
staff accounts. Every other alternative (about 2,700 declared stubs) waits until
it is needed. Joined on `round9`, each with its record, none of it tested:

| Record | What |
|---|---|
| `docs/progress-meta-whatsapp.md` | WhatsApp on the official Cloud API |
| `docs/progress-meta-social.md` | Messenger and Instagram on the official Graph API |
| `docs/progress-telegram-desk.md` | Approvals, stops and edited drafts in Telegram |
| `docs/progress-channel-service.md` | Chat connections, the outbox, commands and notifications |
| `docs/progress-models-core.md` | Three kinds of model provider and the gateway |
| `docs/progress-staff-accounts.md` | Organisations, members, invitations, passwords, sessions, second step and keys |
| `docs/progress-x-signin.md` | Sign-in with X through the official SDK, and the account records |
| `docs/progress-x-client.md` | Posting, replying, messages and reads through the official SDK |
| `docs/progress-moderation-core.md` | Checks of what comes in and goes out; a floor about words can ask moderation |
| `docs/progress-knowledge-core.md` | The organisation's documents, approved answers and search; voice, stances and occasions; the audit record |
| `docs/progress-memory-core.md` | Memory about people with their consent, and their rights: access, export, erasure, legal holds |
| `docs/progress-web-api.md` | The web API: sign-in, members, approvals, X accounts and the stop switch |
| `docs/progress-x-ledger.md` | X's post ledger and rate limits |
| `docs/progress-agent-core.md` | The agent that drafts, its tools and its checks; a doubt always needs a person |
| `docs/progress-web-pages.md` | The staff screens: frame, sign-in, home, approvals, inbox, my account |
| `docs/progress-link-checks.md` | Checks of links and bots, and the pages for unknown outcomes, approval policies and agent runs |
| `docs/progress-runtime-jobs.md` | The runtime's jobs, and how the parts are put together |
| `docs/progress-sql-check.md` | The SQL read by Postgres' own grammar, and names and types compared; no database was started |

Also joined, in the records above: approval policies, quiet hours, caps,
escalation and crisis (`moderation-core`); workspaces, roles, settings, API keys
and connecting accounts (`x-signin`); setting up from the command line
(`telegram-desk`); the staff's inbox and backups (`knowledge-core`); costs, logs,
health, alerts and numbers (`memory-core`).

Joined later on 25 Dec 2026, in the same records: platforms that keep a
connection open (`stream`, in `x-signin`); deleting a post with an approval, and
the pages to write, schedule and list posts (`knowledge-core`); people and memory
pages, private words kept from staff without `dm.view` (`memory-core`); setting up
X from the web, approvals with no chat app, and an organisation of one
(`telegram-desk`); trying an answer without sending it (`web-pages`).

Nothing is being built now. Read first at the final
audit, because no installed package does it for us and nothing has run it:
`security/adapters/websocket.py`.

Next, in order: the full test run (GitHub's minutes return on
1 January 2027); one audit of everything, with its fixes; then the two proof
rounds.

One exception to "the stop-all switch is checked first": replacing a staff card
whose words are gone (`REMOVAL_ONLY_ACTIONS`). A switch stops sending, and this
only takes words away.

A poll whose time ends while it queues for the database is not counted against
its account. Polls use at most a third of the database's connections and hold none while
they wait for a platform. At most 64 run at once in one worker, so 64 accounts
that hang together delay the other polls by up to the poll deadline. An
organisation claims at most 20 at a time.

Step 15 part B is under way. The supported composition is in:
`kazsocial.composition.build_runtime` builds the whole runtime (stores,
governor, effects, drafting, flow loop, Host, worker, one desk per chat
connection) from the installed modules and a documented `RuntimeNeeds`;
`Runtime.start`/`stop` run it and leave nothing open. Both guides document it,
and the two runtime proofs (`tests/test_step11_proof.py`,
`tests/test_company_path.py`) build their runtime through it instead of by hand. The worker was repaired after the review of
473b5a8 and 548fb05: it wakes for every store that keeps due work (cards,
approval completions and approval expiries, each through its owner's
function), walks every organisation from storage at start so a restart needs
no wake, gives blocked and stopped work its own retry instead of spinning,
bounds each unit by a fixed item count and a time budget, isolates one
failing organisation, renews a claim while its item runs (and stops the item
when the renewal fails), and stops with a bounded wait that cancels and gives
the claim back. Housekeeping runs beside the units, never before them: one
bounded run per organisation at a time, with a time limit, so a hanging
clean-up delays nobody. Two more repairs came before it: a pool release wakes its
waiter before it expires the
connection, so a slow, failed or cancelled close is not the caller's error;
and intake writes people and threads in one fixed order (external id), so two
workers with the same batch in another order cannot deadlock. The Postgres pool
keeps the adapter that owns `_HELD` and nests only for that adapter, expires
every due idle connection on acquire and release, and closes a connection that
fails to configure after it opened. The journal's `begin`, `finish`, `refuse`
and `reclaim`, and `EffectService.perform`, refuse to run inside the caller's
open transaction, where the record would be a savepoint. A card refused before
sending waits on the same stored, increasing delay as a fault; a card the chat
app itself refused is settled, and its run is marked with the reason instead
of being drained for ever. A role grant or delegation that confers
`approval.decide` has the desk's `reviewers_changed` event (the same path as a
new link); its role and delegation stores are still stubs, so nothing raises it
in production yet. The worker now stops a drained item and waits for it
before giving its claim back (stop during a slow draft or send runs nothing
afterwards; a stopped send is reconciled, never repeated), blocks only a
closed account instead of its whole organisation, and bounds its idle wait
by the declared `runtime.worker.idle_s`, so work stored by another process
is served within it. Units of different organisations now run together up to
the declared `runtime.worker.units`, lowered to the database pool's limit;
one organisation still runs one unit at a time, and stop cancels and waits
for every unit. Passes no longer meet at a barrier: while any unit runs, a
freed place starts the next ready organisation at once, so a slow unit holds
only its own place. The Postgres repair tests keep one administrator connection
per event loop, closed at the end of its run, instead of one per migrator
call: a run of `tests/test_runtime_repair.py` opened 2,470 connections
before and 419 after. `Runtime.start` now marks the runtime started only
after the worker started, so a failure half way leaves nothing running; the
composition says the caller owns and closes the database and the HTTP
client. K6 is repaired: a request names no single desk. It is opened once,
and `DeskDirectory.send_card` asks every active connection of the
organisation, so each eligible reviewer gets their card through the
connection where they are linked. `desk_for` no longer narrows by a
request's card, and its unused card lookup is gone. K3 is done:
`RuntimeNeeds.policies` and `moderation` are optional, and the built-in
`PostgresPolicyStore` and `PostgresModerationStore` are the defaults. They
read what a decision needs (subject policies, quiet hours, blackout periods,
posting caps, crisis mode; moderation policies and blocklist matches),
answer with no rule when their tables are empty, and raise on a failed read,
so the governor denies. Their saves, the escalation methods and the
moderation-provider checks are still unwired, and both guides say so.
Blocklist matching applies each match kind the table allows (`exact`,
`whole_word`) and refuses an unknown one, so a list it cannot apply denies
instead of silently not applying; the table allows no regular-expression
kind, so stored text is never run as a pattern.
K4 is done: the composition and both guides say the caller owns and closes
the database, the HTTP client and the registries, and the runtime owns only
the worker's task. `test_start_and_stop_leave_no_session_open` holds one
server-side session on a dedicated pool, runs start/stop twice, finds no new
session, then closes the pool and finds none.
K5 is done: both guides print one runtime example (`python runtime`,
the same code in English and Arabic), and
`test_the_composition_example_in_both_guides_runs` executes each exactly as
printed. From an empty organisation and the installed modules, it creates the
account, the interaction and the draft through documented calls, then
`reply_now` asks the governor (which stores the waiting run, opens the request
once and sends every reviewer's card through their own connection), a press
decides it, and one worker pass resumes the waiting run and sends the
approved reply on the simulators.
Group 6 is done: Third 28 (the starter's reply route is declared as a flow
action and bound, with a simulated delivery), Third 29 (the intake walkthrough
resolves the platform account id, keeps stable event ids, advances the cursor
and runs through `Host.poll`), and the Discord builder's guide items 1 to 14
and 17 to 22 answered in both guides; the channel contract tables are
generated from the code by `scripts/gen_guide_contracts.py`.
2,455 tests (the whole suite passed at the end of the review-repair pass). The catalogue is 2,700 options, 123 wired (`storage.pool.builtin`,
`governor.store.postgres` and `moderation.store.postgres` are wired). Group 1
is done: Third 33 (circuit), 13, 15, 19, 35, 17 (rechecks), 18 (no request
path runs completion work), 34 (claim token, lease, bounded retries), the
worker split (`RuntimeWorker`: start, stop, one pass, what is due next,
fair across organisations), and the one-transaction intake. Then groups 2
to 6 of t15b.md. The worker's worst case between a due time and its work is
one pass plus one rotation: after a pass every organisation's next time is
the minimum of its retry, its blocked time, its claim lease and its stores'
next due times, and the pass waits exactly that long (never less than one
second when a due time is already past). A wake runs a pass at once, so the
release of a switch or a reopened account is served without waiting.

The record of the pass before it:

Step 15 has started: the third outside review is recorded, unchanged, at
`docs/reviews/2026-12-19-codex-third-review.md`. Its runtime findings are
repaired by rebuilding the flows send path around one record and one executor,
and its profiles finding 8 by reconciling held options when rules are installed.
The one send path is in: `SendRecord`, `ActionSemantics`, one resolver
(`_semantics`) and one executor (`_execute`). Every route (`run`,
`reply_now`, `send_private`, `_publish_approved`, `_recover_approved`) only
builds the record. The permit binding is checked in `_deliver` for every
route, and recovery rebuilds from the claimed decision's version and digest.
The governor now takes the flow's approval mode, the desk carries the
original proposal, and the waiting run is stored before the card is sent.
EffectService enforces `needs_permit`, the HTTP transport separates
"not sent" (`DeliveryNotStarted`) from "may have been sent"
(`DeliveryUnknown`), and a failed delivery no longer releases a claim it does
not own. The second builder pass repairs what the review of those commits
found: the module import and SQL-ownership gates are green again; the final
gate re-reads the interaction; a release names the effect or waiting run it
owns; a flow that names a policy is satisfied only by a request under that
policy; an early completion is retried and then recorded as failed; the
cards of a stored waiting run are retried under the request-and-link key;
recovery settles the effect of the claimed decision's own version; the
journal permit check compares EffectIntent fields (network, interaction,
draft, version, digest); the held-option install reconciles every
organisation as an ordinary role; and the literal gate covers all of
src/kazsocial. The Settlement table now has one line per third-review finding
("Third 1" to "Third 40"), an `open` state, and the earlier lines the third
review judged overstated are corrected to `partly` with what is missing.
Third 8 (held option) and Third 9 (permit at the journal) are settled with
tests; the rest say what is missing. Races 6, 7 and 11 are proved with two connections
(`test_a_live_delivery_is_not_reconciled_from_under_its_worker`,
`test_a_failed_preflight_does_not_release_another_workers_claim`,
`test_an_approval_that_completes_before_the_run_names_it_sends_once`).
The repair list is done (policy, early completion, durable cards, recovery by the
claimed version, the journal binding fields, the held-option install as a
plain role, the widened literal gate). A third builder pass closed what the
review of those commits found: the waiting send loads its own flow's approval
mode and policy, names the exact request it waits for, and only that request
releases it; a crash at any of the three card steps is drained by the same
worker that drains completions, with the waiting run as the durable record;
a run whose outcome another delivery stored is settled from it; an exhausted
completion or a lasting refusal after approval ends the run and releases its
slot by its owner. The route-by-violation matrix now runs eight routes
(automatic, automatic private, reply_now, send_private, a module's own public
action, a module's own private action, approved, recovered) against all
sixteen violations. Every cell asserts its own refusal (policy id, governor
step or recorded status), the slot, the run status and the journal, every
request it opens names the action being sent, and the impossible cells are
one named list with reasons, checked for completeness and not parametrised.
The real transport matrix runs six cases through `PinnedHttpClient` to a
local server: refused connection, reset, timeout after the request, truncated
response, oversized response and a redirect to a refused address.
2,319 tests.
Step 5 is complete. Step 6a is complete. Step 6b is complete.
Step 7 is complete. Step 8 is complete. Step 9 is complete on the
simulator. Step 10 is complete. Step 11 is complete on the simulator.
Step 12 is complete, including the isolation repair.
Step 13 is complete, including the return repair.
Step 14 is open. The second outside review is recorded, unchanged, at
`docs/reviews/2026-12-18-codex-second-review.md`. Every finding in it is
settled, the eight critical ones, the twenty high ones and the twelve
significant ones. Three parts of step 14 remain after that repair: the
Mastodon builder's guide gaps, the first review's 37 findings that the
second review judged partly or not settled, and an honest settlement table.
The first part is done: both guides answer items 1 to 14 and 23 of
`examples/mastodon/STUCK.md` under "The answers a builder needs" /
«أجوبة يحتاجها الباني», with four runnable fences from the network starter.
Part 2 is done: every one of the first review's 37 findings is settled
or recorded as debt, and so is every one of the second review's 40. Part 3 is done: the
Settlement table below is one line per item, with a state and the test that
proves it, and `tests/test_settlement_table.py` fails when a named test does
not exist. A later review of that work found two defects, now settled in one
commit: recovery after a claimed approval sent a module's own action as a
public reply (it now uses the run's registered action and refuses when there
is none), and a module's own action counted as private when it was undeclared
(it now runs on a private interaction only when declared private, and the
check reports an undeclared or doubly declared flow action). The rest of
part 2 continues from the table: each line marked
partly says what is still missing. Critical findings 6, 5, 1, 2, 3, 4, 7 and 8 are settled. High findings 9, 10, 11, 12, 13 and 14 are settled. An approval policy is resolved
for the account, the workspace and the flow's named policy. Another
account's policy is not a candidate. A named policy that does not cover
this account is refused, and two policies of equal specificity and
priority are a conflict. The desk sends a draft only to a member who may
decide that request, and a press decides a card only on the link that
issued it. The channel stored at issue does not change. An approval binds one
account, action, interaction, draft, version and content digest, and
that approval is claimed before the send. One delivery claims the answer
slot and the journal in one database function before the network call.
An approval card is journaled under one request-and-link key. The stop
switch is checked before the request is opened. An unknown card is not
sent again. Two `open_request` calls for one account, action, interaction,
draft and version leave one pending request. The insert is the claim.
Finding 8 is settled. A one-time code is consumed by one conditional
update that requires it to be unspent, unrevoked and unexpired, and that
stores the sender and the direct chat in that same statement. A second
redemption cannot replace either. An action's option is the option's
`action` field. `option_for_action` does not read notes. Two options for
one action deny. `action_option_problems` requires exactly one option,
in the module that owns the kind.
A refused or unknown send after approval is not recorded as a completed
run. The waiting run stores the delivery outcome. A refused send releases
the answer slot and the run stays. An unknown send stays unknown and keeps
the slot. The approval is marked sent only when the outcome is done.
The permit still claims the approval before the network call. The database
records that claim once, so a refusal cannot clear it.
Finding 13 is settled. A request that leaves pending writes one completion
event in that same transaction. The desk and the intake loop resume that
event. An approval sends the waiting run once. A rejection, an expiry, a
cancellation and a request for changes refuse the run and do not send. A
superseded request does not send, and the run stays so the replacement
approval can. A second worker leases nothing and does not send. A card
with no other live card expires its request.
Every send, including recovery after a claim, passes one gate in
`_deliver` before the journal is opened. The gate reads the feature, the
person's opt-out and restriction, and the network adapter's `check()`.
A floor grants only when the verdict is a real `FloorVerdict`, the
declared floors are covered, and `allowed is True`. The string `"false"`
does not grant. An opt-out or a restriction stored after the claim sends
nothing, and a floor that now refuses sends nothing. A claim with no
journal row still sends once, through `_permit_for_claimed`. The stop
switch stays in `EffectService.perform`.
Finding 14 is settled. A private send names the account, the person and the
thread of the interaction it answers. Intake stores one thread for that
account and external id. A second insert keeps the first row, including
when the second connection waits on the first's lock. A conversation-role
send uses that thread's external id. A missing thread is refused before a
permit and writes no journal row. Another account's thread with the same
external id is not used. The opt-out, the reply window and the approved
template are read before the permit. An unknown or closed window refuses a
free-form send. A closed window allows only a template approved for this
account. A network that declares no reply window, and whose account is not
`timed`, is treated as window kind `none`, so an `unknown` stored window
on X does not refuse a private send. A `timed` account is still enforced.
A draft whose conversation differs from the interaction's is refused.
Finding 15 is settled. `advance_intake` stores each interaction, a pending
`conv_intake_work` row, and the cursor in one transaction, and returns the
stored interaction ids. A repeat keeps the stored id and does not reopen
work that is claimed or done. Intake then claims pending work one row at a
time. A model failure releases that row and the rest of the batch still
runs. The next poll claims what is still pending, including when the fetch
is empty because the cursor already moved. Two polls of one batch hand each
stored interaction once. A claim older than 60 seconds can be claimed again.
A request timeout must be shorter than the 60 second stale mark. The pinned
client refuses a longer request before it connects. Start refuses when a
declared adapter timeout meets the mark.
Finding 16 is settled. Private text without consent is kept only until
`kazsocial_private_text_max_age`. A setting of 0 stores the interaction with
empty text, so intake does not ask for a day the organisation refused. A
missing expiry uses that cap. A longer request is shortened. A read of an
expired row clears it, and the job clears the rows nobody read. Consent, a
public row and an expiry that has not passed stay. A handled or refused
interaction releases its text. A model failure does not, so the retry still
has the words. An unknown send keeps the text until the cap. Two reads of
one expired row overlap on its lock and leave the text clear.
Finding 17 is settled. A reconciliation uses the effect's stored account
and network. Another account, another network, or a result that names
another effect writes nothing. A finished effect is not asked again.
`kazsocial_apply_reconciliation` moves an unresolved effect, its publication
and its run in one transaction. Two checks take the row lock, and the
second keeps the first outcome. Absence releases the answer slot there.
A deleted publication stays deleted.
Finding 18 is settled. A missing adapter, binding, method or role argument
is a refusal before the journal and the publication exist. A dispatch
refusal that still surfaces inside the send is recorded as refused, and
the publication is marked failed. A transport failure after the call stays
unknown.
Finding 19 is settled. `add_module` accepts a profile only when the module
ships it. Another module's profile writes nothing. A module that ships
more than one profile requires the caller to name it. The addition uses
the same extends chain as `apply_profile`, so a parent input stays required
when the caller names the options. A profile that does not name the module
is not used to add it.
Finding 20 is settled. The database keeps a catalogue of each module's
options, profiles, required inputs and networks. An addition that omits a
dependency, or sends an input list other than the profile's, writes nothing.
A removal that names another module's option, or leaves one of the module's
options enabled, writes nothing.
Finding 21 is settled. `choice_sql` records `off_cause` `organisation` and
clears `removed_with`. `module_choice_sql` clears `kept_floors`. An off
made while a module is removed is not restored by the next addition.
Finding 22 is settled. Disabling `bluesky.reply`, removing Bluesky and
adding it again leaves reply off. The same addition a second time does
not raise. The returned options omit reply and include an option the
removal turned off. The service reads `kazsocial_tenant_option_choices_json`.
Finding 23 is settled. Profile apply, add, remove and a deliberate choice
take one tenant lock before they read what is enabled. Two connections,
one adding `security` and one removing `storage`, cannot leave `security`
on while `storage` is off.
Finding 24 is settled. An upgrade from a removal that recorded no origin
does not classify those options as the organisation's own off. They stay
off, with `off_cause` `unresolved` and `removed_with` naming the module.
An option turned off on a module that stayed on remains `organisation`.
`add_module` restores the module, leaves the unresolved options off, and
names them on the return. A deliberate choice turns one of them on and
leaves the others unresolved. The classification runs once, on the first
install of the rules after the upgrade.
Finding 25 is settled. The check builds the runtime registry. A network id
that is not the adapter's option id is not reachable. An action role the
runtime rejects, a duplicate binding, a method the adapter does not have,
a signature the role cannot call, and an action id that is not an action
kind each fail the check. Intake and each declared action run through
`Host` and `perform_network`, twice, with the port's own types and two
different realistic values. A `FetchResult` or an `EffectResult` passes.
A module that returns its own result type fails. A module that returns
the port type only when it sees `_Arg`, or only for one of the two texts,
fails. `NotWired` from a stub is still allowed. A wired method that raises
is finding 26.
Finding 26 is settled for an outside module. A wired method that raises
`NotWired` or any other error fails the check. `verify_webhook` is false
for a missing signature, a wrong signature, a stale timestamp and a body
that is not text. A staff module that is not built in must ship its
simulator. The built-in network classes stay marked wired while single
methods are still stubs, so that rule is not applied inside
`kazsocial.modules`. The product `channels` module is the desk, so it is not
asked for a staff simulator.
The check does not take its permit from `governor/ports.py`. A function
there built a valid `Permit` with a new `decision_id` and no stored
decision, and every module may import a module's `ports.py`. The check
calls `_permit_for_check` in `kazsocial.testing.permits`. `permit_problems`
allows `Permit(...)` only in the governor and in that module. A module
that imports the factory fails. A call through an alias, or through a
helper that is handed the class, fails. No public function outside the
governor returns a new permit. The factory is private because the binding
drive and the wired-method probe have no organisation database: `decide`
then `permit` needs a stored allow decision, an account and the decision
log. `kazsocial.options` cannot import `kazsocial.testing`, so the option gate
receives the factory as an argument from the check and from the tests
that drive built-in adapters.
`Permit.allows` does not prove that decision exists. That is a known debt.
Finding 27 is settled. The deletion proof uses one account per network,
writes the probe text `back` before the tombstone, and requires every text
copy to be cleared. An insert that does not clear is a failure even when a
later kind change would clear the row. A constraint that rejects `back` is
not counted as protection. A kind change that drops the lift must clear text
written while the tombstone was lifted. The tombstone does not change the
external id it names. `examples/mastodon` still fails the check: it returns
its own result types and does not answer a wired call. That failure is the
record that the check catches a module that does not answer.
Finding 28 is settled. A person tombstone does not clear a note that shares
its external id. The note write and the content tombstone take one
transaction lock on the tenant, the account, the subject `content` and the
external id, in the starter and in the Bluesky and Mastodon note migrations.
A person and a post that share external id 42 keep the post's note. A
content insert and a content tombstone on two connections, forced to overlap
before either commits, cannot both commit while the note still holds text.
Finding 29 is settled. `kazsocial_add_module` stores a profile's `options_off`
for an option that has no row yet. The guard records `off_cause`
`organisation`, the same origin `apply_profile` records. An option this
addition also turns on stays on. A later addition does not turn the stored
off on.
Finding 30 is settled. Installed setting rules include the declared type
and the choice list, and the rules digest covers both. A token outside
its choices is refused. An integer with no numeric floor is still refused
when the value is not a number. `governor.public_approval` set to
`sometimes` writes nothing. The personal path no longer stores the
unknown token `wide`. The governor still names an unknown mode when that
value is already present. That answer stays in the in-memory circuit test.
The Bluesky Personal path and the Slack Company path run through the
runtime in one process, beside the step 9 X and Telegram paths. The
Personal path adds Bluesky with `add_module`.
Finding 31 is settled. `add_module` consults the organisation's stored
governor settings only when the addition names a network. Adding an
independent module such as `i18n` does not require the addition to
include `governor`, and writes none of those settings.
Finding 32 is settled. Intake refuses a report that names another account
or another network than the account's, a visibility that is not the
port's own type, and a kind no installed module registered. The batch is
refused, not half stored. `advance_intake` makes the same checks against
the account's stored network before it writes.
Finding 33 is settled. Handle history is written from the stored person
row, so a tombstoned person's blank handle records nothing, and a trigger
on `conv_handles` refuses a direct insert while the tombstone applies.
After a lift, a new handle is recorded again.
Finding 34 is settled. The desk reads the active links with a direct chat
for its own connection from the database, in one query, so an old
connection's links cannot fill a page and hide a reviewer. Only a linking
request takes an attempt, the count expires after 15 minutes, and a
verified link clears it.
Finding 35 is settled. A card is in the connection's language, English or
Arabic, and carries text commands when the app has no buttons. The desk's
text decision goes through the same linked-member check as a button
press.
Finding 36 is settled. Both guides give the pure-method matrix - `False`,
`None`, `()`, one floor value per declared id - and none lets a stub call
the platform before it raises `NotWired` or calls a pure method unwired.
Finding 37 is settled. The documented channel command keeps the `riverch.`
prefix, the guides use the starter's real setting example, and they state
what the runtime does with polling, webhook and stream intake. The
documented pair is run together by `tests/test_module_template.py`.
Finding 38 is settled. Both guides explain the transition from the starter
to a working path. Each starter's tests wire one capability to its
simulator through the runtime registry, and the guide fences are that
starter text: `tests/test_doc_paths.py` runs them, and the copied packages
run the same tests when they are installed.
Finding 39 is settled. `kazsocial.kernel.decisions` carries the decided
numbers, versioned, so the check reads no repository checkout. An outside
module records its own decision in `decisions.md` beside `module.toml`, and
a test keeps the repository document in agreement with the packaged set.
Finding 40 is settled. The check reads the public schema's catalogue before
and after each migration file, refuses a relation it did not see (or one
created outside the modules) by name, and runs the row insert, the row
security probe and the deletion proof on the actual relations.*

- **Scope agreed with the owner: foundations and rules only.** Steps 3 to 8
  build structure and contracts: modules, ports, records, tables, options,
  gates. Nothing is wired. Wiring starts at step 9 (the first working path).
- **Branch:** `modules-step-5`, from `modules-step-1`, not pushed. The last pass repaired the review of cdd8994 to b89d60f: housekeeping runs beside the units (bounded, timed, cancellable); the profile read in the writing transaction holds a removal out; the drain rechecks the account at the hand (Third 17); the claim is recorded apart from the execution (Second 12); an outside module runs from its wheel through the guide's runtime (Second 38); and the vault, connection store and tenant routes are inventoried (Codex 12, partly: see "Codex 12: what is not wired"). One commit per step or sub-step,
  each with the test count in its message. `.cursor/` is never committed.
- **Tests:** 2,463 pass, including the schema load when
  `KAZSOCIAL_TEST_PG_CONTAINER` or `KAZSOCIAL_TEST_DATABASE` is set. The database
  name must contain `test` (the container database is `kazsocial_test`). Without
  a database that test skips. The start path uses psycopg against a
  pgvector Postgres 18 container published on 127.0.0.1, or
  `KAZSOCIAL_TEST_DATABASE` when that is set. The catalogue is current
  (`scripts\gen_catalog.py --check`).
- **Modules:** 34, in `src/kazsocial/modules/`, with 2,700 options in the
  catalogue (127 wired). `profiles.load`, `profiles.validate`,
  `profiles.apply`, `profiles.add_module` and `profiles.remove_module`
  are wired. They are services, not adapters. The examples
  gained three wired options: `bluesky.fetch_new`, `bluesky.reply.send`
  and `slack.send_card`. `profiles` holds the loader and the validator. `plugins` holds
  the installation record. `x.network`, `instagram.network`, `whatsapp.network`,
  `messenger.network` and `x.quota_used` are registered. `client_v2` is gone.

| Layer | Modules | State |
|---|---|---|
| 0 | `kazsocial.kernel` | done (step 1) |
| 1 | storage, backups, security, events, effects, jobs, audit, observability, i18n | done (step 3) |
| 2 | tenancy, identity, privacy, metering, profiles, plugins | done (steps 3 and 8) |
| 3 | conversations | done (step 2) |
| 4 | models, knowledge, moderation, memory, scheduling, governor, behaviour, tools, agent | done (step 4) |
| 5 | flows, analytics, evals | done (unwired) |
| 6 | networks.x, instagram, whatsapp, messenger, channels | done (unwired). The conformance checks are `kazsocial.testing`. `channel.links.postgres` is wired |
| 7 | runtime | done (step 11). api and ui stay outside |

Still legacy, outside `modules/`: `kazsocial/api`, `kazsocial/ui`, and
`kazsocial/plugins` (discovery, compatibility, signatures and wiring).
The legacy migrations no longer create tables. `0022_plugins_backups.sql`
is a stub. The UI stack is still the owner's decision.

## What step 4 built

Commits `1b94f4b` to `84e962e`; the details are in each commit message and in
docs/08, step 4.

- Each layer 4 area became a module. Its contract, adapters, services,
  tables and options moved together, and its X fields became conversations
  types.
- **governor** is new: approvals, the governance rules from behaviour and the
  tool tiers, plus its own decision contract. That contract has circuits
  (open, allowlist, closed, per kind of use), `CHECK_ORDER`, the decision
  log, `GovernorService` and the only `Permit` issuer.
- **memory** keeps no people of its own: it uses conversations' people. A
  fact may carry a stated like or dislike (`Polarity`). The table allows it
  only from the person's own words, never inferred and never for a
  sensitive trait. The person card carries per-kind interaction counts
  ("you summoned me 11 times").
- Cross-module services are Protocols in `ports.py`:
  `KnowledgeSearchService`, `MemoryRecallService`, `MemoryForgetService`,
  `GovernorService`, `AgentService`.
- The record gate now checks every declared record against its table. A
  column named like a SQL keyword (`exclude`) is no longer mistaken for a
  constraint.

## Step 5 preparation (16 Dec 2026)

Done before flows, analytics and evals. Nothing was wired.

- **`ExportFormat` moved down.** `memory.services.export` imported it from `kazsocial.ports.analytics`, which will sit above memory once analytics is a module. The file-export enum (csv, xlsx, json, pdf) now lives in `kazsocial.modules.memory.ports`. The audit log keeps its own `ExportFormat`. The legacy analytics port imports the memory enum so existing anchors still resolve.
- **Metrics registry.** The kernel registry has a `METRICS` kind (`kinds.py`, tuple `METRICS`), with a test. Shared metrics stay in analytics when that module moves. `X_QUOTA_USED` and any other metric that belongs to one platform become a registered id of that platform module in step 6 (`x.quota_used`), not a shared analytics metric.
- **Scheduling no longer stands in for the governor.** `scheduling` requires `governor`. `blocked_by` and `next_allowed_time` take a `ConnectedAccountId`. Holidays and weekends stay scheduling's. Blackouts, quiet hours and the stop switch stay the governor's. Both methods still raise `NotWired`.
- **Network id format, for step 6.** A network id is a dotted registered id under that module's prefix: `x.network`, later `instagram.network`, `whatsapp.network`, `messenger.network`. A bare `x` is not an id. `networks.x` will declare the prefix `x.` so `x.network` and `x.summon` fit. `NetworkPort` stays in `conversations.ports`. A network module implements it in `adapters/`, not in its own `ports.py`.

## What the flows module took from the mention and DM pipelines

`kazsocial.modules.networks.x.services.mentions` and `kazsocial.modules.networks.x.services.messages` stay where they
are until step 6. The loop they describe is now the flows contract. The X
transport stays for `networks.x`.

| Becomes flows | Stays for `networks.x` |
|---|---|
| triage (quiet hours, blocks, limits) — the governor, asked by the run | poll, backfill, stream, webhook, cursor |
| summon, mention and DM as conditions on `flows.interaction` | ingest, and the X-shaped records of a mention or a DM event |
| skip — a refused run | the list of mentions |
| draft a reply — `flows.draft` (a task) or the draft step of `flows.answer` | reading the X thread (`conversation`) |
| publish the reply — `flows.answer`, after a permit | `reply` as the X call that carries the permit |
| draft and send a private reply — `flows.send_private`, only after the person wrote first | `send`, `start_group`, `delete`, `download_media`, `block_sender` as X calls |
| | `opt_out`: the opt-out words and the X call. The never-reply list stays the governor's |

The agent's closed `RunTrigger` list is gone. A run stores a registered
trigger id. The agent does not import flows.

## Where to pick up

Step 15 part B, after W12 and the composition's K1 to K5: **groups 3 to 6 are
next.** Group 6 is done (Third 28, 29 and the Discord guide items; the channel
contract tables are generated). K5 is done: the guide example now starts from
an empty database, creates the account, interaction and draft through
documented calls, and reaches one approved, sent reply. K3 made the built-in
Postgres policy and moderation stores the defaults, failing closed, and both
guides say what is still missing for production. K4 named the owners and
proved that start/stop leaves no server-side session.
The Discord builder's 23 items are in the Settlement table (15 and 16
platform-side, 10 and 23 partly), and its test expects them.
Group 6's remaining work is none; groups 3 (profiles), 4 (check) continue.
Group 5 (request signatures) waits until the branches are merged.

Step 14 has three remaining parts. Part 1, the Mastodon builder's guide
gaps, is done (see "Where we are"). Part 2 is the first review's 37
findings: for each one the second review judged "partly" or "not settled"
(its section 1: 11 settled, 25 partly, 1 not settled), read the evidence,
check the current code, and finish what is missing: a test that reproduces
the remaining gap and fails first, then the fix. Where a later commit
already closed it, name the test that proves it. Finding 3 (no working
entry point for a newly declared action) deserves particular care. Part 3
replaces the "Settlement" table below with an honest one, one line per
item with a test name, plus a test that reads the table and fails when a
named test does not exist.

Step 13 commit 1 is done. The return repair follows it. `add_module` (`kazsocial_add_module`) adds one
installed module, the options its profile or the caller names, and the
settings the organisation has not set. A different setting, a held option,
a loosened floor, a missing input and a module that is not installed each
refuse, in the service and in the database, and write nothing. The same
addition again writes nothing. `remove_module` turns that module and its
options off, deletes no rows, and keeps the module's floors applying
through `kept_floors`. Reset still replaces every choice. It is how an
organisation starts over. The guides say this in both languages.

`kept_floors` is the module's removal mark. An option the organisation
turned off is `off_cause` `organisation`. An option `remove_module` turned
off is `off_cause` `removal`, and `removed_with` names the module.
`add_module` after `remove_module` turns the module back on and turns those
removal options back on. It does not turn on an option the organisation
itself turned off. A module the organisation turned off (`kept_floors`
false) stays off until reset. `add_module` reads settings with
`kazsocial_tenant_settings_json`. It does not take a map of them. The database
reads that function again and still refuses a different value.

The adapter gate `stub_problems` does not see a service function. It builds
adapter classes and calls port methods. A module-level check,
`running_stub_problems`, reads a stub function and reports it when the
function does not call `not_wired`. It does not call the function.
`profiles.load`, `profiles.validate` and `profiles.apply` are wired, so
the list is empty. A new name in it fails the test.

Step 14 is the repair of the second outside review. The review is
`docs/reviews/2026-12-18-codex-second-review.md`, copied unchanged. The
first part is its eight critical runtime findings, in this order:

1. Intake must not write tags, restrictions, groups or opt-outs, and must
   check them before processing. **Settled.** `observe_person` is the
   network write. `upsert_person` remains the organisation write.
   `tests/test_runtime_repair.py` polls twice, including the duplicate, and
   the opt-out, the group, the restriction and the consent digest stay.
   The flow is not run.
2. A floor verdict grants only when it is a real `FloorVerdict` and
   `allowed is True`. **Settled.** `floor_verdict_problem` is the shared
   shape check, inside the governor's fail-closed step and in the option
   gate. `tests/test_floor_shape.py` passes the string `"false"` and a
   lookalike object. Neither grants. A real `False` still names its floor.
3. A flow evaluates every condition and dispatches its own action. A
   private interaction never produces a public action. **Settled.**
   `tests/test_flow_dispatch.py` uses the review's draft-only Arabic flow
   on another workspace, a matching draft flow, and a matching public
   action on a private interaction. None of them reaches `conversations.reply`.
   A named subject does not match, because an interaction stores no subject.
   That is the stricter reading.
4. An approval and its permit bind one account, action, interaction, draft,
   version and content digest, and that approval is claimed before the send.
   **Settled.** `tests/test_runtime_repair.py` approves draft A, then
   `reply_now` with draft B sends nothing and leaves A's approval open.
   `reply_now` with A sends once, and the approval is already claimed when
   the network is called. A second send is refused.
5. One delivery claims the answer slot and the journal before any external
   call. A stale in-flight record is reconciled, not sent again.
   **Settled.** `kazsocial_claim_delivery` inserts the slot and a running
   journal row in one function. Only that insert sends. Two versions of
   one interaction, on two connections, produce one send. The first send
   holds an advisory lock until the other delivery has finished. A pending
   row older than 60 seconds is reconciled and is not sent. A request
   timeout that meets that mark is refused by the pinned client, before
   any connection, and start refuses when a declared adapter timeout
   meets it. A row one second younger stays in flight. When the
   network says that send did not happen, the slot is released and a later
   version can send. A younger in-flight row is left for its owner.
6. Intake, the desk, the governor's feature step and the moment before
   execution each read the module, the option, the account and the connection.
   **Settled.** A removed network is not polled and is not drafted. A
   disconnected account is not polled. A disabled connection does not mint
   a code or verify a webhook. The reply option can be off while the
   network stays on, and then nothing is sent. `kept_floors` still answers
   a floor. It does not keep the module running.
7. An approval card is journaled under one request-and-link key. The stop
   switch is checked before the request is opened. An unknown outcome is
   not sent again. **Settled.** `desk.open_card` sends through
   `EffectService.perform`. The key is `channel.card:<request>:<link>`.
   A second call reuses the pending request, so it hits the same key.
   The governor returns the pending request for that draft version, so the
   second call uses the same key. `tests/test_runtime_repair.py` accepts
   the card, then times out before the note. The second call does not send.
   An engaged tenant stop sends no card and opens no request. Two
   `open_request` calls that both pass the lookup still leave one pending
   request. The unique index is the claim, and the second insert returns
   the stored row.
8. A one-time code is consumed once, with the sender and the direct chat,
   in one locked transaction. **Settled.** The consume is one update. It
   matches only an unspent, unrevoked, unexpired code, and it stores the
   sender and the direct chat in that statement. Two connections that both
   reach the update still produce one link, and the loser does not replace
   the winner's sender or chat. `redeem_code` takes the direct chat.
   The desk does not write it afterwards. A direct message with no chat
   does not burn the code, because there is no destination to store.
   An action's option is declared on the option (`action`), not parsed
   from its notes. The registry gate requires exactly one option in the
   owning module. A missing option and a duplicate each fail. Two claims
   deny at the governor as well.

The Mastodon gaps in `examples/mastodon/STUCK.md` stay guide questions.
They are not this part.

The step 12 record stays below.

Step 11 is complete on the simulator. Step 12 commit 1 is the check.
The review is `docs/reviews/2026-12-17-codex-guide-review.md`. Do not
weaken a gate to close one.

Commit 1 settled, in the check:

- D-a. A pure method for a feature the platform does not have returns the
  closed answer. `verify_webhook` on an empty request is false. `receive`
  and `parse_webhook` return `()`. `accept_challenge` and `handshake`
  return `None`. The ports already allowed those answers, so no port type
  changed. Bluesky's `accept_challenge`, `receive` and `verify_webhook`,
  and Slack's `handshake`, return those answers. The negative is a
  non-empty `receive` and a literal staff code.
- D-c. The container name is `kazsocial-module-check-` plus a new id. The
  check removes it only when that run created it. A name that already
  exists refuses the run.
- D-d. The socket guard lives in `kazsocial.modules.security.adapters.isolate`,
  the only package the socket gate allows to import `socket`. The testing
  layer may import that one module. Any other address fails the run in
  both languages. 127.0.0.1 and ::1 stay open. The repair covers plain
  sockets, `getaddrinfo` and `gethostbyname`, both asyncio loops (including
  ConnectEx), and httpx. A non-loopback name is refused before DNS.
- D-e, Codex 19 and 21. Tombstone ids are new each run. The proof keeps a
  second row and fails a trigger that clears it. The network starter and
  Bluesky refuse text on an active tombstone. The proof fails a trigger
  that accepts the text back.
- Codex 18. A named check still compares uuids with every installed plugin.
- Codex 20. A module with no text copy has nothing to prove. The column
  need not be named `body`.
- Codex 23. Row security is tested for update and insert as well as select.
- Codex 30. A staff channel that declares a network id, an interaction
  kind or a floor is refused. An adapter that also implements `NetworkPort`
  is still checked as a channel.
- Codex 31. The check runs the layer and kernel gates, the frozen-fingerprint
  gate, option anchors, async methods, and `capabilities` intake against
  `INTAKE`.
- Slack 35. The channel check exercises a simulator when the module has
  one: a card bound to a draft version, a code that is not the literal
  `one-time`, and a second redeem that fails.

The starter simulator and its guide fence changed in this commit because
the new check refuses the old literal code, and `tests/test_doc_paths.py`
requires the fence to be copied from the starter. The rest of the starter
work is commit 2.

Commit 2 settled, in the starters and `scripts/new_module.py`:

- D-b. `floors` returns `NetworkFloor`. `check` returns `FloorVerdict`.
- Codex 17. The channel sample prefix is `desk.`. A channel copy defaults
  to `<name>ch.`, so it does not share a prefix or a profile id with a
  network copy of the same name.
- Codex 29. `place.reply` is a public action, and the profile turns it on.
- Codex 33. The copy command refuses a reserved or broken name, a bad
  prefix, a title with a quote, and a title that contains the sample name.
- Codex 34. `acknowledge` takes `text` as optional. The simulator does not
  issue the literal code `one-time`.
- Bluesky 7 and 16. The copy replaces the sample private-kind uuid.
  `OutboundRequest` sets `allow_private` for the loopback sample and leaves
  the other fields at the port defaults. The sample URL is `https://127.0.0.1/`.
- Bluesky 18. The command prints a uv install line for an environment with
  no `pip` module.
- Slack 3, 6, 10, 19, 22, 25 and 29. A staff channel declares no floors.
  The copy does not rewrite `place` inside a hyphenated token such as
  `x-place-secret`. A card records buttons. `verify_webhook` treats
  `secret` as the resolved value and refuses a `secret://` reference.
  The starters declare no maximum the platform did not state.

Commit 3 settled, in the profile service, the starters and the guide:

- Codex 12. One path: parse `secret://<uuid>`, then `SecretStorePort.resolve`.
  The approval desk uses it. `SecretValue.reveal` is the string for the call
  that needs it. The store is not asked to reveal.
- Codex 16. A setting declares `value_type`. `email`, `token`, `integer` and
  `boolean` are checked in Python and in SQL. The token pattern stays
  `[A-Za-z0-9_.]+`. `tenancy.contact.email` is the built-in email setting.
- D-f, Codex 10 and 11. A profile that turns a network on must set
  `governor.circuit.default` and `governor.public_approval`. A second
  profile is refused. The database says to apply one profile with reset
  true. Reset replaces every module and option choice. Profiles are not merged.
- D-g, Codex 32. A profile that turns no module and no option on is refused.
- Codex 35. The guide says how to install from a local path, name migrations,
  apply them, register the profile, run the check and publish a wheel.
  `tests/test_module_template.py` runs the wheel install and the package tests.

Commit 4 settled the guide in both languages. The two files were compared
paragraph by paragraph across the whole file. Each pair says the same thing.
The Arabic verdict paragraph names `NetworkFloor` and `FloorVerdict`.

Step 13 is a third outside builder and a second outside review. The builder
uses the guide, the starters, and the check, and no other repository
context. The step is done when two proof runs in a row report only
platform-side questions.

## Settlement

One line per item: the 37 findings of the first outside review (`Codex`),
the 40 of the second (`Second`), and the STUCK items of the Bluesky, Slack,
Mastodon and Discord builders. The state is one of:

- **settled**: a named test fails without the fix and covers the whole
  finding.
- **partly**: some of it is proved; the line says what is missing.
- **open**: nothing is proved yet; the line says what is missing.
- **debt**: accepted and recorded, with the reason.
- **platform-side**: only the platform or its admins can answer it.

A dash means no test proves that line yet. `tests/test_settlement_table.py`
reads this table: every item appears once, and every test it names exists.

| Item | State | What the test proves, or what is missing | Test |
|---|---|---|---|
| Codex 1 | settled | `kazsocial.composition.build_runtime` builds the whole runtime (stores, governor, effects, drafting, flow loop, Host, worker, desks) from the installed modules and a documented `RuntimeNeeds`; start/stop run it. | test_one_function_builds_the_runtime_and_stop_leaves_nothing_open, test_both_examples_run_through_the_runtime_beside_the_step_9_paths |
| Codex 2 | settled | The gate requires a real NetworkFloor for every declared floor, and check returns one FloorVerdict per floor. | test_floors_returns_network_floors_not_verdicts, test_floors_check_and_capabilities_answer |
| Codex 3 | settled | The starter declares its reply as an action kind and a flow action, binds it and the shared reply action, and the unmodified profile delivers through the simulator. | test_the_profile_runs_one_reply_route, test_an_outside_modules_own_action_runs_through_the_flow |
| Codex 4 | settled | A missing, unknown or duplicate floor verdict is refused, and a network that declares no floors is refused by the governor and by the check. A floor from a module that owns no network may be answered: that is the shared opt-out. | test_floor_gap_names_a_missing_unknown_or_duplicate_verdict, test_a_network_with_no_floors_is_refused, test_a_network_that_declares_no_floors_is_refused |
| Codex 5 | settled | Both starters raise before any HTTP, and the starter test requires an empty request history. | test_publish_refuses_a_permit_that_does_not_cover_the_call |
| Codex 6 | settled | Only the governor constructs a permit. The five bad permits are tried even when the covering call does not complete, and a call that accepts one fails. | test_only_the_governor_makes_permits, test_an_action_that_accepts_a_non_covering_permit_fails_the_check, test_a_bad_permit_is_tried_when_the_call_does_not_complete, test_an_action_that_never_completes_is_refused |
| Codex 7 | settled | Every declared floor denies a well-formed proposal. | test_floors_check_and_capabilities_answer |
| Codex 8 | settled | The desk's default link store is PostgresChannelLinks, and the SQL it writes lands in channel_links. | test_the_desk_links_through_the_postgres_store |
| Codex 9 | settled | A channel package declares its capabilities in its own kinds.py, the desk reads them for the connection's adapter, and the central map is only the built-in fallback. | test_a_channel_declares_its_own_capabilities |
| Codex 10 | settled | The starter demo applies the Government profile with load_registered, apply_profile, the organisation id, the writer and supplied; both guides quote it and the fence test runs it. | test_guide_examples_run_and_come_from_the_templates |
| Codex 11 | settled | The starter declares its reply as an action kind and a flow action, binds it and the shared reply action, its unmodified profile validates, and the bound simulated reply delivers. | test_the_profile_runs_one_reply_route, test_the_starter_profile_can_run_the_path_alone |
| Codex 12 | partly | The built-in vault stores, resolves (the current version only, never an older one after it is destroyed), rotates, describes, lists, destroys and deletes a secret sealed in Postgres with envelope encryption, and a key version is kept while a live secret uses it. Tenant routes are fully wired and resolve only an active organisation. The connection store creates a webhook key's digest in tenant_routes, routes a webhook key to its organisation and connection, removes the route with the connection, and stores and reads back every declared field. Not wired: the connection history (the log keeps no sender id or chat type), the channel and events outboxes, the outside vaults and the column and blind-index ciphers. Every remaining operation is listed with its reason in "Codex 12: what is not wired". | test_a_secret_is_sealed_stored_and_resolved, test_a_connection_is_saved_read_and_logged, test_a_connection_routes_by_its_webhook_digest_and_leaves_with_it, test_a_slack_press_routes_approves_and_replies_once, test_both_examples_run_through_the_runtime_beside_the_step_9_paths |
| Codex 13 | settled | Neither starter runs a demo at import. | test_each_template_installs_and_checks_clean |
| Codex 14 | settled | The gate rejects NotWired from a pure method. | test_a_pure_method_answers_and_a_send_before_not_wired_is_caught |
| Codex 15 | settled | The guide documents Status.WIRED, and a wired method that raises NotWired is refused. | test_a_wired_method_that_raises_not_wired_is_refused |
| Codex 16 | settled | An email setting is a declared type, checked in Python and SQL, and the token pattern is unchanged. | test_an_email_is_a_declared_type_and_the_token_pattern_stays |
| Codex 17 | settled | The two documented copies get river. and riverch. and do not share a profile id. | test_the_two_starters_do_not_share_a_prefix |
| Codex 18 | settled | A named check keeps every installed plugin for uuid comparison. | test_a_named_check_keeps_every_plugin_for_comparison |
| Codex 19 | settled | Tombstone ids are new each run, so two networks do not collide. | test_each_template_installs_and_checks_clean |
| Codex 20 | settled | A unique column gets a value of its own type, a secret form exempts only the column it forces, and a network that stores no text, json or bytea copy needs no deletion handler. A text column still requires one. | test_a_typed_unique_key_inserts_before_the_tombstone, test_a_check_does_not_exempt_a_column_it_does_not_force, test_rows_does_not_exempt_a_content_column_from_the_deletion_proof, test_a_network_with_no_copy_needs_no_deletion_handler |
| Codex 21 | settled | An insert of a typed unique key is not counted as the tombstone, and a kind-only change leaves another account's text. | test_a_typed_unique_key_inserts_before_the_tombstone, test_a_kind_only_change_leaves_the_other_account, test_a_person_tombstone_does_not_clear_a_content_row |
| Codex 22 | settled | The starter scopes the clear to content and locks the note write; the checker's post-deletion text probe reports a trigger that accepts it and a kind update that keeps it. | test_a_person_tombstone_leaves_the_post_note, test_repopulated_text_that_a_kind_update_clears_is_still_reported, test_repopulated_text_that_stays_is_reported |
| Codex 23 | settled | The probe moves the row's tenant and counts only a row-security refusal. A check constraint and a 42501 that is not the policy are their own problems. | test_a_reassignment_refused_by_another_constraint_is_not_row_security, test_a_permission_error_is_not_row_security, test_a_refusal_that_is_not_row_security_fails_the_check |
| Codex 24 | debt | Process-wide isolation is a recorded debt and is left in place. An outside import and a constructed permit fail the check. Journal use, consent and secret handling are not established at the adapter boundary. | test_an_outside_import_and_a_made_permit_fail_the_check |
| Codex 25 | settled | The container name is unique to the run and only that run's container is removed. | test_an_existing_container_name_is_not_removed |
| Codex 26 | settled | The guide has the supported composition, says the first matching flow runs in the store's order, and its intake walkthrough resolves the platform account id and runs through `Host.poll`. | test_the_guides_walk_through_intake_and_name_each_private_send_check, test_the_composition_example_in_both_guides_runs |
| Codex 27 | settled | Automatic drafts carry the interaction's conversation id, and a module's own private action runs the same private rules as the shared one (the matrix proves every violation sends nothing for it). | test_intake_keeps_one_thread_per_account_and_the_send_uses_it, test_a_matrix_cell_sends_nothing, test_the_guides_walk_through_intake_and_name_each_private_send_check |
| Codex 28 | settled | Both guides say a reconcile answer enters the journal only through `journal_reconciliation`: done happened, refused did not, unknown cannot tell and is never a reason to send again. | test_reconciliation_maps_done_refused_and_unknown, test_the_guides_name_the_journal_reconciliation_contract |
| Codex 29 | settled | capabilities advertises only what is declared and bound; private messages and deletion are false until their action ids exist. The guide maps shared and platform action ids. | test_an_advertised_capability_has_a_declared_action |
| Codex 30 | settled | An adapter that implements both ports is checked as a channel, and a channel declares no network id, kind or floor. | test_a_channel_that_also_implements_network_port_is_refused |
| Codex 31 | settled | A platform is recognised by its declaration or its port, and a call shape includes the parameter kind and default. A record that names its table in prose or quotation marks, or that maps columns and names no table, is refused. A value type that names no table is not a record. | test_a_platform_is_its_port_or_its_declaration_not_its_id, test_a_required_argument_where_the_port_has_a_default_is_refused, test_a_changed_default_is_a_different_call_shape, test_a_record_without_the_table_annotation_is_refused |
| Codex 32 | settled | An unbound outward action and a network with no action are refused. Terms need both languages, a date, and an https page. The check cannot prove the page is the platform's; a person confirms it. | test_an_outward_action_needs_a_binding_and_an_approval_does_not, test_a_network_profile_that_enables_no_action_is_refused, test_terms_need_an_https_page_and_a_date |
| Codex 33 | settled | Broken names, prefixes and quoted titles are refused; the developer's Arabic title is no longer rewritten. | test_an_accepted_arabic_title_is_not_rewritten |
| Codex 34 | settled | acknowledge takes an optional text, and the simulator issues and spends fresh codes. | test_a_literal_staff_code_is_refused |
| Codex 35 | settled | The guide names `setuptools>=68` before `--no-build-isolation`, builds the network and the channel, and installs both wheels into a clean environment with the check commands. | test_a_published_wheel_installs_from_a_local_path |
| Codex 36 | settled | Held ids, the outside package, consent, the header and the tombstone columns each have one reading, and the guides do not prescribe what the check refuses. | test_the_guides_do_not_instruct_what_the_check_refuses |
| Codex 37 | settled | A problem the check can name has its own Arabic and a remedy. The five guide sentences agree: manifests, the Option class name, the body default of None, two backticks, and a channel declaring no network id. A sentence with no code is Third 40. | test_every_problem_of_a_broken_module_has_its_own_arabic, test_the_five_guide_sentences_agree |
| Second 1 | settled | A subject-scoped flow is refused at create and update (and never matches), and a circuit scope matches only the circuit the governor resolves for that use. | test_update_refuses_a_subject_flow_as_create_does, test_a_flow_scoped_to_a_circuit_matches_only_that_circuits_use, test_a_scoped_draft_flow_does_not_publish_a_private_interaction, test_a_private_interaction_cannot_become_a_public_reply, test_a_modules_own_action_runs_private_only_when_it_says_so |
| Second 2 | settled | Recovery uses the claimed decision's own version: version 1 approved, version 2 written after, nothing is sent, and the effect of the claimed version is settled. | test_recovery_settles_the_effect_of_the_claimed_version, test_an_approval_of_one_draft_does_not_send_another |
| Second 3 | settled | A failed preflight on one connection cannot release another worker's live claim (the race runs on two connections). | test_a_failed_preflight_does_not_release_another_workers_claim, test_two_deliveries_of_one_interaction_send_once, test_a_stale_delivery_is_reconciled_and_not_sent |
| Second 4 | settled | A removal cannot leave work proceeding against the old state. Intake rechecks the account and its module and option inside the writing transaction (under the account row's lock), and the card insert rechecks the connection, its module and its option inside its own transaction. The profile read takes the profile lock shared (`kazsocial_profile_read_lock`), so a removal, which takes it exclusively, either commits before the read or waits for the reader's transaction: it cannot commit between the read and the write. Two real connections prove on each route (fetch, webhook, card send) that a removal which commits first wins: the write waits on the removal's lock, then refuses; and two prove a removal cannot slip between the profile read and the intake write. | test_a_removed_network_does_not_take_in_or_draft, test_a_disconnected_account_is_not_polled, test_a_disabled_connection_does_not_issue_or_verify, test_a_reply_option_that_is_off_does_not_send, test_a_removal_that_commits_first_wins_over_the_intake_write, test_a_disabled_connection_that_commits_first_wins_over_the_card_write, test_a_removal_cannot_commit_between_the_profile_read_and_the_intake_write |
| Second 5 | settled | Only a real FloorVerdict with allowed is True grants. | test_the_string_false_does_not_grant, test_only_a_real_true_verdict_grants |
| Second 6 | settled | Intake observes a person and never writes tags, a restriction, a group or an opt-out. | test_intake_keeps_an_opt_out_and_does_not_process_it |
| Second 7 | settled | A card is journaled under one request-and-link key, the stop switch is first, and an unknown card is not resent. | test_an_approval_card_is_not_sent_twice_and_a_stop_sends_none, test_two_open_requests_for_one_draft_create_one |
| Second 8 | settled | One conditional update consumes an unspent, unrevoked, unexpired code and stores the sender and chat. | test_one_code_is_redeemed_once |
| Second 9 | settled | An approval policy is resolved for the account and workspace, and another account's policy is not a candidate. | test_an_account_policy_is_not_applied_to_another_account |
| Second 10 | settled | The desk sends a draft only to a member who may decide it. | test_the_desk_does_not_disclose_a_draft_to_unrelated_staff |
| Second 11 | settled | A press decides only the card on the link that issued it, and the channel does not change. | test_a_press_on_another_link_does_not_decide_the_card |
| Second 12 | settled | A permit's claim is `claimed_at`; `executed_at` means the action ran (the desk marks it sent only on a done send). The stored row is checked for done, refused and unknown, and an upgrade of a database that already has rows keeps the old `executed_at` (never re-sent) and copies it into `claimed_at`. | test_a_refused_or_unknown_approval_is_not_recorded_as_done, test_an_upgrade_keeps_an_old_execution_and_records_it_as_a_claim |
| Second 13 | settled | A completion that arrives before its waiting run is named stays pending with a bounded retry, and two workers resuming one approval send once (both on two connections). | test_an_approval_that_completes_before_the_run_names_it_sends_once, test_an_approval_resumes_the_waiting_flow, test_two_approval_resumes_send_once |
| Second 14 | settled | A module's own private action runs the same route as the shared one, and the matrix proves every private violation sends nothing for it. | test_an_outside_modules_own_action_runs_through_the_flow, test_a_matrix_cell_sends_nothing, test_a_private_send_addresses_only_the_author, test_intake_keeps_one_thread_per_account_and_the_send_uses_it, test_a_closed_reply_window_needs_this_accounts_approved_template |
| Second 15 | settled | The worker retries pending work on its own clock, and a claim carries a token and a lease: an expired holder can neither finish nor renew over the new holder. | test_an_expired_claim_cannot_finish_over_the_new_holder, test_a_committed_cursor_cannot_skip_unfinished_work, test_two_workers_claim_each_unfinished_interaction_once |
| Second 16 | settled | The worker runs the private text cleanup for each organisation on its own interval, so it runs when the runtime is started and no request path does it; `test_the_composition_clears_an_expired_private_text` starts the real composition against Postgres with one expired private text and sees it cleared. A failing cleanup never holds back the organisation's work and keeps its own increasing wait. | test_start_runs_the_private_text_cleanup, test_the_worker_runs_the_private_text_cleanup, test_the_composition_clears_an_expired_private_text, test_a_failing_housekeeping_does_not_hold_back_the_organisations_work, test_a_read_clears_private_text_after_its_expiry, test_the_cleanup_job_clears_only_expired_text_without_consent |
| Second 17 | settled | The Host reads the stored effect, requires the account and network it names, and proves the effect's kind belongs to that network's adapter: a channel card is not reconciled through a network. A live or finished effect is not reconciled. | test_a_channel_card_is_not_reconciled_through_a_network, test_a_live_delivery_is_not_reconciled_from_under_its_worker, test_another_account_cannot_reconcile_this_effect, test_another_network_or_effect_is_not_recorded, test_a_completed_effect_is_not_reconciled_again, test_two_reconciliations_leave_one_consistent_record |
| Second 18 | settled | The dispatch check runs before the journal, the answer slot and the publication, and refuses a missing adapter or method, a method that is not callable, a method that is not async, and an option declared as a stub. A failure after the dispatch stays UNKNOWN, which is honest: the call may have happened. | test_a_missing_binding_is_a_refusal_not_an_unknown_effect, test_a_binding_to_an_unusable_method_is_refused_before_any_effect, test_a_reply_bound_to_a_person_is_refused, test_a_role_that_does_not_match_the_method_is_refused |
| Second 19 | settled | add_module accepts only a profile the module ships and resolves the same inheritance chain. | test_another_modules_profile_cannot_skip_required_inputs |
| Second 20 | settled | A caller cannot add a network without its dependencies or with an empty input list, and cannot remove it by naming another module's option or by omitting its own. | test_sql_does_not_trust_the_caller_module_lists |
| Second 21 | settled | A deliberate off records its origin and clears the restoration mark. | test_an_explicit_off_during_removal_is_not_restored |
| Second 22 | settled | Disabling an option, removing the module and restoring the same addition twice leaves that option off, and the reported set does not list it. | test_a_repeated_restore_keeps_the_organisation_off_and_reports_it |
| Second 23 | settled | A deferred check at the end of the locked transaction refuses a module that is on while one it requires is off. | test_a_deliberate_enable_cannot_skip_its_dependency |
| Second 24 | settled | An upgrade from a 0007 removal leaves the options off as unresolved and names them. | test_an_upgrade_from_0007_removal_surfaces_unresolved_options |
| Second 25 | settled | A malformed action role and a network id with no reachable adapter are refused. A network action with no binding is refused, and person is not reply and external is not publish. | test_a_malformed_action_role_is_refused, test_a_network_id_without_its_adapter_is_refused, test_an_advertised_action_without_a_binding_is_refused, test_a_reply_bound_to_a_person_is_refused, test_a_publish_bound_to_an_external_id_is_refused |
| Second 26 | partly | A wired method that raises NotWired and a verifier that accepts any body are refused. Missing: the intake drive in conversations and runtime still swallows an unexpected exception after the signature has bound. That half belongs to the other builder. This copy does not change those modules. | test_a_wired_method_that_raises_not_wired_is_refused, test_a_verifier_that_accepts_any_body_is_refused |
| Second 27 | settled | A name, a foreign key and an unforced secret pattern are copies, a typed unique key inserts, and json, jsonb and bytea are copies. | test_a_check_does_not_exempt_a_column_it_does_not_force, test_a_typed_unique_key_inserts_before_the_tombstone, test_a_constraint_that_rejects_only_the_probe_is_not_protection, test_json_and_bytea_are_content_copies |
| Second 28 | settled | The note trigger clears only a content tombstone, and the note write and tombstone take one lock. | test_a_person_tombstone_leaves_the_post_note, test_a_content_note_and_a_tombstone_cannot_both_commit_text |
| Second 29 | settled | A profile off is stored when the module is added. | test_a_profile_off_is_stored_when_the_module_is_added |
| Second 30 | settled | A token outside its choices and a non-numeric integer are refused in SQL. | test_a_token_choice_and_an_unbounded_integer_are_checked_in_sql |
| Second 31 | settled | Stored governor settings are consulted only for a network addition. | test_adding_a_module_that_is_not_a_network_ignores_stored_governor_settings |
| Second 32 | settled | A batch that disagrees with itself writes nothing on every intake route. The Host checks every item (account, network, visibility type, registered kind) before it stores any; `advance_intake` checks them all again in its one transaction before the first write; the direct store call is refused too. Proven on the poll route and the webhook route, and the one-transaction test proves a failed write leaves no person or thread. | test_an_inconsistent_batch_is_refused_before_any_write, test_a_mixed_intake_batch_writes_nothing, test_a_mixed_webhook_batch_writes_nothing, test_a_failed_intake_write_leaves_no_person_or_thread |
| Second 33 | settled | Handle history comes from the stored person row, and a tombstoned person records nothing. | test_a_deleted_person_does_not_regain_handle_history |
| Second 34 | settled | The desk reads its own connection's links, counts only linking requests in a window, and clears it on a verified link. | test_a_reviewer_beyond_the_first_page_still_gets_a_card, test_ordinary_text_does_not_use_up_linking_attempts, test_an_attempt_window_resets_and_a_verified_link_clears_it |
| Second 35 | settled | The card is localised and a text decision passes the same check as a button. | test_a_card_is_localised_and_falls_back_to_text_decisions, test_a_text_decision_decides_like_a_button_press |
| Second 36 | settled | Both guides say a pure verifier answers `False` and never raises `NotWired`, and reserve it for an outward stub. | test_the_guides_do_not_instruct_what_the_check_refuses |
| Second 37 | settled | The documented pair runs together, the intake matrix is stated, and the fallback no longer stands for a problem the check can name. | test_every_problem_of_a_broken_module_has_its_own_arabic |
| Second 38 | settled | An outside module's wheel and the KazSocial wheel are installed into a clean environment (no repository on `sys.path`), and `scripts/outside_run.py` starts a disposable Postgres, applies the module's own profile to an empty database, runs the composition example printed in the developer guide, and delivers one reply through the module's simulator. | test_an_outside_module_from_its_wheel_runs_the_runtime_and_replies |
| Second 39 | settled | The decided numbers are packaged with a version, so the check needs no checkout. | test_the_packaged_decisions_match_the_document |
| Second 40 | settled | A table outside public, a view, and an unaccounted relation are named and refused. | test_a_table_in_another_schema_is_refused, test_a_view_is_an_unsupported_relation, test_an_unaccounted_relation_is_named |
| Third 1 | settled | Recovery rebuilds from the claimed decision's own version, looks the effect up by it, settles the run from it, and records an end state for a superseded or inconsistent claim. The permit is bound to that exact record, and the matrix proves a newer version and changed text send nothing. | test_recovery_settles_the_effect_of_the_claimed_version, test_a_matrix_cell_sends_nothing |
| Third 2 | settled | Every route builds one record that refuses a draft not bound to the account, interaction, action and conversation, and the matrix's wrong-draft and wrong-account cells send nothing. A private draft of one account paired with a public interaction of another is refused, with no send and no slot. | test_a_matrix_cell_sends_nothing, test_a_private_draft_of_one_account_is_not_a_public_reply_of_another |
| Third 3 | settled | The governor takes the flow's approval mode and named policy. The waiting send loads its own flow's policy, and only the exact request it names may release it. The matrix proves approved and recovered under another policy, or with no matching approval, send nothing and claim nothing. | test_a_flow_that_requires_approval_is_never_allowed_alone, test_a_flow_that_names_a_policy_is_not_satisfied_by_another, test_a_waiting_send_uses_the_policy_of_its_own_request, test_a_matrix_cell_sends_nothing |
| Third 4 | settled | Visibility, use, method, role and template are resolved once. A module's own private action runs the same route, and the matrix proves every violation sends nothing for it. | test_an_outside_modules_own_action_runs_through_the_flow, test_a_matrix_cell_sends_nothing |
| Third 5 | settled | The whole route for a refused connection, a timeout after sending, a broken response, an oversized response and an unexpected exception: the stored outcome, the slot, and a second attempt that does not send. The same five, plus a reset and a redirect to a refused address, go through the real pinned client to a local server. | test_a_transport_failure_records_an_honest_outcome, test_a_real_transport_failure_records_an_honest_outcome |
| Third 6 | settled | A live effect is not reconciled, and a check that waits on the worker's row lock sees the completion and changes nothing. | test_a_live_delivery_is_not_reconciled_from_under_its_worker |
| Third 7 | settled | Delivery returns claim ownership, release_answer checks the owner and the journal state, and a refused preflight does not release another worker's live answer slot. | test_a_failed_preflight_does_not_release_another_workers_claim |
| Third 8 | settled | Installing rules turns an enabled held option off, the read path excludes it, and a disagreement refuses every read. | test_a_held_option_is_turned_off_and_never_operational |
| Third 9 | settled | EffectService refuses a permit-requiring kind without a bound permit before the journal, and staff kinds still run without one. | test_an_effect_that_needs_a_permit_does_not_run_without_one |
| Third 10 | settled | Every request a send opens names the action being sent, never a hardcoded public reply: the matrix asserts it for every cell that opens one, including a module's own action. | test_a_matrix_cell_sends_nothing |
| Third 11 | settled | An early completion stays pending with a bounded retry that ends in a recorded failure, and the worker drains the cards a crash left unsent at each step under their request-and-link key. | test_a_completion_without_a_waiting_run_stays_pending, test_the_worker_finishes_cards_a_crash_left_unsent |
| Third 12 | settled | Automatic and kept drafts carry the interaction's conversation id, and the automatic private route runs receive-to-send in the matrix with a stored thread different from the author's id. | test_a_matrix_cell_sends_nothing, test_an_allowed_route_sends_once |
| Third 13 | settled | Intake carries the platform's reply-window expiry from the received interaction to the stored thread; the same stored window allows an open send and refuses an expired one. | test_the_host_stores_the_platforms_reply_window |
| Third 14 | settled | Registry construction, the governor and the resolver refuse an action with no single visibility. SQL answers public, private, or unknown, and the governor refuses unknown and a stored answer that does not match the registry. | test_registry_construction_refuses_a_doubled_or_missing_visibility, test_the_governor_refuses_an_action_with_no_visibility, test_an_action_needs_exactly_one_visibility, test_an_unknown_sql_visibility_is_refused, test_sql_visibility_is_public_private_or_unknown |
| Third 15 | settled | A desk refuses a different connection instead of swapping it, and a verified webhook's messages are handled on the connection captured at verification. | test_a_desk_is_bound_to_one_connection |
| Third 16 | settled | The record refuses an interaction deleted on its network, the final gate re-reads it, intake skips one, the matrix's deleted cell sends nothing on every route, and a deletion cancels the stored pending or claimed work for it (status `cancelled`, claim cleared) so the worker cannot draft against it. | test_a_matrix_cell_sends_nothing, test_a_network_deletion_clears_one_copy_and_never_restores_it |
| Third 17 | settled | Intake's writing transaction rechecks the account, its module and its option under the account row's lock, and the card insert rechecks the connection, its module and its option in its own transaction; the profile read takes the profile lock shared, so a removal cannot commit between it and the write; two real connections prove a removal that commits first wins on fetch, webhook and card send, and two prove it cannot slip in after the read. The pending-work drain rechecks the account, its module and its option at the hand, after the claim and before the flow runs: a removal committed in between means the queued work is not handed to a flow (two real connections: the drain is held at its interaction read while the real removal commits). | test_a_removal_during_the_fetch_stores_nothing, test_a_card_is_not_sent_after_the_connection_is_disabled, test_a_removal_that_commits_first_wins_over_the_intake_write, test_a_disabled_connection_that_commits_first_wins_over_the_card_write, test_a_removal_cannot_commit_between_the_profile_read_and_the_intake_write, test_a_removal_after_the_units_account_check_wins_over_the_drain |
| Third 18 | settled | A webhook that fails its signature check does not resume approved work, and no request path runs completion work at all: poll, webhook and the desk's receive only store and wake, and the worker runs completions, cards and pending intake. The worker wakes for each of those stores and walks every organisation from storage at start. | test_a_bad_webhook_does_not_resume_waiting_work, test_a_request_path_only_stores_and_wakes, test_a_pass_serves_every_organisation_once, test_a_due_card_wakes_the_worker_after_a_quiet_period, test_start_walks_every_organisation_from_storage |
| Third 19 | settled | Reconciliation refuses an effect whose kind the account's network does not declare, before any adapter is asked. | test_a_channel_card_is_not_reconciled_through_a_network |
| Third 20 | settled | SQL computes the selected profile's closure; an extra module needs its own profile and that profile's inputs. | test_an_extra_module_without_its_inputs_is_refused |
| Third 21 | settled | A deferred check at the end of the locked transaction refuses a module that is on while one it requires is off. | test_a_deliberate_enable_cannot_skip_its_dependency |
| Third 22 | settled | A collision names the owner and every claimant; the check keeps it for both, and startup refuses it. | test_a_plugin_that_claims_another_modules_action_is_refused |
| Third 23 | settled | Every action a module offers (its option is wired or points into its adapters) needs a binding, and a role fits only the parameters it can address. | test_an_advertised_action_without_a_binding_is_refused, test_only_an_action_declared_for_later_may_lack_a_binding, test_a_private_send_may_address_the_person_or_the_thread, test_a_reply_bound_to_a_person_is_refused, test_a_publish_bound_to_an_external_id_is_refused |
| Third 24 | settled | A wired method that raises is named, a wired return is the port's result, and a card without an external id is refused. | test_a_wired_method_that_raises_is_refused, test_a_wired_method_that_raises_not_wired_is_refused, test_a_wired_card_without_an_external_id_is_refused |
| Third 25 | settled | A wired verifier accepts its own signature, refuses a bad body, a well-formed wrong secret and, when the platform sends a time, a stale clock. No time is allowed only with the page that says so. Telegram is proved. | test_a_module_owned_signed_webhook_passes, test_a_wired_verifier_that_rejects_every_request_is_refused, test_a_built_in_wired_verifier_is_proved, test_a_hex_key_is_not_proved_by_a_secret_that_will_not_decode, test_a_platform_that_sends_no_timestamp_skips_the_stale_case |
| Third 26 | settled | A text copy is cleared unless the catalogue closes it, including message_ref. A unique uuid, integer, date or timestamp inserts. A secret form exempts a column only when every row is forced and Postgres names that constraint. A conditional check, a length limit and a NOT VALID check do not. The starter passes. | test_a_typed_unique_key_inserts_before_the_tombstone, test_the_starter_deletion_passes_on_postgres, test_a_check_does_not_exempt_a_column_it_does_not_force, test_postgres_exempts_only_the_column_a_check_forces, test_a_ref_suffix_is_still_a_content_copy, test_a_conditional_check_does_not_exempt_one_row |
| Third 27 | settled | A tenant move counts as protection only when Postgres names row-level security. Any other constraint is named. A 42501 that is not the policy fails the insert probe. A write policy that ignores the tenant is refused. | test_a_reassignment_refused_by_another_constraint_is_not_row_security, test_a_permission_error_is_not_row_security, test_a_refusal_that_is_not_row_security_fails_the_check, test_a_write_policy_that_ignores_the_tenant_fails_the_check |
| Third 28 | settled | The starter declares its reply as an action kind and a flow action, binds both it and the shared reply action, and its unmodified profile validates; the bound simulated reply delivers. | test_the_profile_runs_one_reply_route |
| Third 29 | settled | The walkthrough resolves the platform account id from the stored account (internal and external ids differ), gives stable event ids, advances the cursor, and runs through Host.poll. | test_the_walkthrough_runs, test_guide_examples_run_and_come_from_the_templates |
| Third 30 | settled | One public `build_runtime` builds the whole runtime from the installed modules and a documented set of dependencies, both guides document it, and the proof builds through it instead of assembling services by hand. | test_both_examples_run_through_the_runtime_beside_the_step_9_paths, test_one_function_builds_the_runtime_and_stop_leaves_nothing_open |
| Third 31 | settled | Both guides say `verify_webhook` is pure: `False` for a request it cannot verify, a real boolean for one it can, and `NotWired` only for an outward stub. | test_the_guides_do_not_instruct_what_the_check_refuses |
| Third 32 | settled | The desk parses one linking code from the text or the command and redeems that, never the whole message. | test_a_link_command_redeems_its_code_not_the_command |
| Third 33 | settled | A subject-scoped flow is refused at creation and update, a stored one is reported when it is skipped, and circuit scope matches the circuit that governs the interaction's use. | test_a_subject_scoped_flow_is_refused_when_it_is_created, test_a_flow_scoped_to_a_circuit_matches_only_that_circuits_use |
| Third 34 | settled | A claim carries a token and a lease; only the holder renews, completes or gives it back, and an expired holder cannot finish over the new one. The runtime renews the lease while the item runs, stops the item when the renewal fails, and a cancelled unit gives its claim back. A failure retries after 1, 2, 4, ... seconds, then stays failed with its last error. The worker retries an idle account from the stored due time, with no new message. | test_an_expired_claim_cannot_finish_over_the_new_holder, test_failed_intake_work_retries_with_increasing_delays_then_stays_failed, test_an_idle_account_retries_without_a_new_message, test_a_lost_claim_stops_the_slow_draft, test_a_cancelled_unit_gives_its_claim_back |
| Third 35 | settled | The whole batch is checked before any write, including that an interaction kind belongs to the account's network or is shared, and people, threads, interactions, work and the cursor are written in one transaction; a failure at the last step leaves none of them. | test_a_mixed_intake_batch_writes_nothing, test_a_failed_intake_write_leaves_no_person_or_thread |
| Third 36 | settled | The locked SQL call returns the rows it left, and add_module reports them. | test_add_module_reports_the_committed_options |
| Third 37 | settled | An unbound outward action is refused, a network needs an action and its network option, a table is not a choice, and a governor approval comes from the registries. Terms need both languages, a date, and an https page. A person confirms the page is the platform's. | test_an_outward_action_needs_a_binding_and_an_approval_does_not, test_a_network_profile_that_enables_no_action_is_refused, test_the_four_profiles_match_their_declared_sets, test_a_table_is_not_a_choice, test_terms_need_an_https_page_and_a_date, test_a_profile_that_uses_a_network_must_turn_its_option_on |
| Third 38 | settled | A table outside public, a view, and an unaccounted relation are named and refused. | test_a_table_in_another_schema_is_refused, test_a_view_is_an_unsupported_relation, test_an_unaccounted_relation_is_named |
| Third 39 | settled | Startup and the check share readiness_problems: the request window, the platform layer from the declaration or the port, and the call shape. | test_a_changed_default_is_a_different_call_shape, test_a_network_at_layer_7_is_refused, test_a_platform_is_its_port_or_its_declaration_not_its_id, test_the_check_refuses_a_request_that_meets_the_stale_mark, test_start_uses_the_problem_code_not_the_english |
| Third 40 | settled | A sentence the check writes carries a code, its Arabic and a remedy. A free sentence stays unclassified: the check does not choose a code by reading the English. An unexpected exception stays a free sentence. | test_a_known_problem_has_arabic_and_a_remedy, test_every_problem_of_a_broken_module_has_its_own_arabic, test_a_problem_the_check_writes_carries_a_code, test_a_bare_sentence_is_not_matched |
| Bluesky 1 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 2 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 3 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 4 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 5 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 6 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 7 | settled | The guide's answer is the starter text, and the test runs it. | test_each_copy_gets_its_own_private_kind_uuid |
| Bluesky 8 | platform-side | Only the platform's pages or admins can answer it. | - |
| Bluesky 9 | platform-side | Only the platform's pages or admins can answer it. | - |
| Bluesky 10 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 11 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 12 | platform-side | Only the platform's pages or admins can answer it. | - |
| Bluesky 13 | platform-side | Only the platform's pages or admins can answer it. | - |
| Bluesky 14 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 15 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 16 | settled | The guide's answer is the starter text, and the test runs it. | test_the_guide_names_every_networkport_parameter_and_outbound_field |
| Bluesky 17 | partly | The guide answers it; no test proves the answer. | - |
| Bluesky 18 | settled | The guide's answer is the starter text, and the test runs it. | test_an_arabic_title_is_required |
| Slack 1 | partly | The guide answers it; no test proves the answer. | - |
| Slack 2 | partly | The guide answers it; no test proves the answer. | - |
| Slack 3 | partly | The guide answers it; no test proves the answer. | - |
| Slack 4 | partly | The guide answers it; no test proves the answer. | - |
| Slack 5 | settled | The guide's answer is the starter text, and the test runs it. | test_each_template_installs_and_checks_clean |
| Slack 6 | partly | The guide answers it; no test proves the answer. | - |
| Slack 7 | settled | The guide's answer is the starter text, and the test runs it. | test_the_guide_names_every_networkport_parameter_and_outbound_field |
| Slack 8 | partly | The guide answers it; no test proves the answer. | - |
| Slack 9 | partly | The guide answers it; no test proves the answer. | - |
| Slack 10 | partly | The guide answers it; no test proves the answer. | - |
| Slack 11 | partly | The guide answers it; no test proves the answer. | - |
| Slack 12 | partly | The guide answers it; no test proves the answer. | - |
| Slack 13 | partly | The guide answers it; no test proves the answer. | - |
| Slack 14 | partly | The guide answers it; no test proves the answer. | - |
| Slack 15 | partly | The guide answers it; no test proves the answer. | - |
| Slack 16 | partly | The guide answers it; no test proves the answer. | - |
| Slack 17 | partly | The guide answers it; no test proves the answer. | - |
| Slack 18 | partly | The guide answers it; no test proves the answer. | - |
| Slack 19 | partly | The guide answers it; no test proves the answer. | - |
| Slack 20 | partly | The guide answers it; no test proves the answer. | - |
| Slack 21 | platform-side | Only the platform's pages or admins can answer it. | - |
| Slack 22 | partly | The guide answers it; no test proves the answer. | - |
| Slack 23 | partly | The guide answers it; no test proves the answer. | - |
| Slack 24 | partly | The guide answers it; no test proves the answer. | - |
| Slack 25 | partly | The guide answers it; no test proves the answer. | - |
| Slack 26 | partly | The guide answers it; no test proves the answer. | - |
| Slack 27 | partly | The guide answers it; no test proves the answer. | - |
| Slack 28 | partly | The guide answers it; no test proves the answer. | - |
| Slack 29 | partly | The guide answers it; no test proves the answer. | - |
| Slack 30 | settled | The guide's answer is the starter text, and the test runs it. | test_each_template_installs_and_checks_clean |
| Slack 31 | partly | The guide answers it; no test proves the answer. | - |
| Slack 32 | partly | The guide answers it; no test proves the answer. | - |
| Slack 33 | partly | The guide answers it; no test proves the answer. | - |
| Slack 34 | partly | The guide answers it; no test proves the answer. | - |
| Slack 35 | settled | The guide's answer is the starter text, and the test runs it. | test_each_template_installs_and_checks_clean |
| Slack 36 | partly | The guide answers it; no test proves the answer. | - |
| Slack 37 | partly | The guide answers it; no test proves the answer. | - |
| Slack 38 | platform-side | Only the platform's pages or admins can answer it. | - |
| Slack 39 | partly | The guide answers it; no test proves the answer. | - |
| Slack 40 | platform-side | Only the platform's pages or admins can answer it. | - |
| Mastodon 1 | settled | Both guides quote the starter fence, and the test runs it. | test_guide_examples_run_and_come_from_the_templates |
| Mastodon 2 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 3 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 4 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 5 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 6 | settled | Both guides quote the starter fence, and the test runs it. | test_guide_examples_run_and_come_from_the_templates |
| Mastodon 7 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 8 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 9 | settled | Both guides quote the starter fence, and the test runs it. | test_guide_examples_run_and_come_from_the_templates |
| Mastodon 10 | settled | Both guides quote the starter fence, and the test runs it. | test_guide_examples_run_and_come_from_the_templates |
| Mastodon 11 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 12 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 13 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 14 | partly | Both guides answer it; no test proves the prose answer. | - |
| Mastodon 15 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 16 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 17 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 18 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 19 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 20 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 21 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 22 | platform-side | Only Mastodon or a server's admins can answer it. | - |
| Mastodon 23 | partly | Both guides answer it; no test proves the prose answer. | - |
| Discord 1 | settled | The guide prints the `Capability` members as a table generated from the code, and says a module declares what it supports in its own `kinds.py`. | test_the_guide_contract_tables_match_the_code |
| Discord 2 | settled | The guide says every `ChannelPort` method is required: an app without a feature refuses it before acting, and none is optional. | test_the_guides_answer_the_channel_questions |
| Discord 3 | settled | The guide names `ApprovalDesk.issue_code` and `PostgresChannelLinks` with the `ChannelLinkStore` methods; a code is spent once. | test_the_guides_answer_the_channel_questions |
| Discord 4 | settled | The card table shows `Button.payload` is the id field: an opaque, signed reference. | test_the_guide_contract_tables_match_the_code |
| Discord 5 | settled | The guide says a card carries no draft id or version; they are on the approval request and in `channel_approval_cards`. | test_the_guide_contract_tables_match_the_code, test_the_guides_answer_the_channel_questions |
| Discord 6 | settled | The guide says `parse_webhook` returns `IncomingMessage`, printed as a table from the code. | test_the_guide_contract_tables_match_the_code |
| Discord 7 | settled | The guide shows the press path: `parse_webhook`, then `ApprovalDesk.receive` writes the decision, the worker resumes, the governor permits, the reply is sent. | test_the_guides_answer_the_channel_questions |
| Discord 8 | settled | The acknowledge table is generated from the code; `callback_ref` comes from the parsed message, `text` is optional, and the return is `None`. | test_the_guide_contract_tables_match_the_code |
| Discord 9 | settled | The guide says the value at the `webhook_secret` reference may be a public key and is not a secret, and that an unproved value is `False`. | test_the_guides_answer_the_channel_questions |
| Discord 10 | partly | The guide says nobody writes cryptography in a module and names `RequestSignerPort`; its Ed25519 and HMAC adapters are stubs until group 5 (request signatures), which waits for the branches. | test_the_guides_answer_the_channel_questions |
| Discord 11 | settled | The connection table is generated from `ChannelConnection`. | test_the_guide_contract_tables_match_the_code |
| Discord 12 | settled | The guide gives the channel token path: `secret_refs["bot_token"]`, `SecretStorePort.resolve`, reveal only into the header. | test_the_guides_answer_the_channel_questions |
| Discord 13 | settled | The guide says `INTAKE` is a network's mode; a channel's webhook goes to `ApprovalDesk.receive`, which calls `verify_webhook` then `parse_webhook`. | test_the_guides_answer_the_channel_questions |
| Discord 14 | settled | The guide says a verification ping is answered in `handshake` with `WebhookReply`, and `parse_webhook` returns `()` for it. | test_the_guides_answer_the_channel_questions |
| Discord 15 | platform-side | Discord states no replay window; only Discord can. | - |
| Discord 16 | platform-side | Discord's rate limits are dynamic; only Discord can state numbers. | - |
| Discord 17 | settled | The guide says the governor-setting rule is for a network profile; a channel profile does not set them and sends under the organisation's settings. | test_the_guides_answer_the_channel_questions |
| Discord 18 | settled | The guide says a staff channel lists its channel id and public actions, and no table option. | test_the_guides_answer_the_channel_questions |
| Discord 19 | settled | The guide shows the real query/write over the database's read and transaction, and says the example fakes query only because it runs no SQL. | test_the_guides_answer_the_channel_questions |
| Discord 20 | settled | The guide names the adapter config's `endpoint` and keeps the loopback default. | test_the_guides_answer_the_channel_questions |
| Discord 21 | settled | The guide says a wired method refusing an argument it cannot act on raises `NotWired`, which the check accepts, not another error. | test_the_guides_answer_the_channel_questions |
| Discord 22 | settled | The guide says a module ships no privacy policy; the organisation publishes its own and the module records the terms and data duties in `TERMS.md`. | test_the_guides_answer_the_channel_questions |
| Discord 23 | partly | The Arabic guide exists beside the English one; nothing depends on the builder reading it. | - |

## Step 11 safety

The governor reads the floors the account's network declares. A missing
id, an unknown id or a duplicate refuses. An empty tuple passes only when
that list is empty. `conversations.floor.private_opt_out` stays an allowed
extra because conversations owns no network. X answers every floor it
declares. A floor the action does not evaluate is allowed, after the
floors that are evaluated, so the first refusal is unchanged.

The approval desk stores `connection.adapter`. The name gate now reads SQL
string literals in Python, and string literals in `.sql` files that are
not a network module's. It found `channel.telegram` in the desk and the
word X in two profile exceptions. Both are gone. The negative control is
the shared word reply.

The network starter's `floors` and `check` refuse every declared floor.
`outward_action` calls `Permit.allows`. A permit that does not cover the
call raises `NotWired` before HTTP. The same block is in both guides
because `tests/test_doc_paths.py` requires the runnable fence to be copied
from a starter.

## Where step 9 finished

Step 8 is complete. Step 9 has its GO, on the simulator only. The first
task is done: `kazsocial.start` builds the registries from the installed
modules, entry points included, then `MigrationRunner.upgrade`, then
`profiles.rules.install`. A broken registry, a changed migration file, a
failed install and a stale install each refuse, and nothing is returned
to serve. The migrator and `DatabasePort` talk to Postgres through
psycopg. The connection string is a vault reference, and no module
starts a child process. The web UI stack is still waiting on the owner.
The open questions in docs/08 are still waiting on X.

The rest of step 9, from docs/08: the first working path is the Personal
profile, X summons and mentions by polling, first on the simulator, then
on a live account; a local model; approvals in Telegram; Postgres. A
module's contract becomes `frozen` only once a working path runs through it.
The Personal path now runs on the simulator. The governor refuses when a
step cannot answer: a missing database, a missing profile setting, a read
error, an unknown circuit mode. Public actions come from
`kazsocial_action_is_public`. The post quota is the floor `x.floor.post_quota`.
Contracts stay unfrozen until the demo command records which ones that path used.

The Company path now runs on the simulator. A public reply waits for a
card on a simulated Telegram API at 127.0.0.1. The member links with a
one-time code. The tally approves the request. The permit is issued only
when `kazsocial_request_permits` is true, and the reply goes out once.

Outbound HTTP goes through `security.http.pinned` (httpx 0.29.0,
BSD-3-Clause). `check_address` decides the address. Ollama allows
loopback, and private addresses only when `allow_private` is set, and
refuses a public address. The Telegram token is in the Bot API path, as
read on 17 Dec 2026, and the client masks it. `python scripts/demo.py`
runs the Personal path, prints each step in English and Arabic, and
removes its container. An empty or missing webhook secret refuses every
update. A connection without one stays disabled and cannot be set active.

**Step 9 is complete on the simulator.** A live run still needs, from
the owner, an X developer app and its keys, the X account and its
automated label, a Telegram bot token, a local Ollama with a named
model, and a Postgres. Open questions 1 to 6 in docs/08 still apply to
that live run.

**Next.** Step 10 part 2, the developer guide. A live account remains
the owner's task.

## Record of step 6, kept for the rules

1. **`flows`** is in `kazsocial.modules.flows` (layer 5). Unwired. One answer per
   interaction is a unique index on `flow_runs`, and it includes status
   `unknown`. Retention of the interaction removes that run. `flow_answers`
   keeps the slot: the account and a keyed digest of the post id, no text.
   An active flow's scope and its id agree, for the person, the circuit and
   the workspace. Deleting one of those archives the flow. Deleting an
   approval policy leaves approval as `policy`. `created_by` is who created
   the flow: deleting the member nulls it and leaves the flow. `network_id`,
   `interaction_kind`, `group_ref`, `subject` and `language` are text, so a
   delete cannot widen them. `flows.tag` needs consent and refuses a sensitive trait.
   `flows.send_private` requires that the person wrote first. Automatic
   approval does not skip the governor. Runs store ids, not message text.
   A reply claims `flow_answers` in the same transaction as the run. Refused
   and failed release the slot. Unknown keeps it. The database rejects a
   reply run with no slot. The run, its interaction and its slot name one
   account. `flows`, `flow_runs` and `flow_answers` are data class `flows`, personal,
   and the Postgres adapter implements `ErasurePort`.
2. **Step 5 is done.** Analytics is `kazsocial.modules.analytics`. Evals is
   `kazsocial.modules.evals`. `analytics.metric.x_quota_used` points at
   `kinds.X_QUOTA_USED` and moves to `x.quota_used` in step 6.
3. **Before that GO, the platform terms read on 16 Dec 2026** are in the
   session report. Short form: WhatsApp Business does not forbid a business
   agent that serves that business's own customers. It has no official Python
   SDK. Meta documents the Cloud API as HTTP and says third-party Python
   wrappers are not endorsed. Instagram and Messenger allow automated replies
   through the official API after the person messages first, with a disclosure
   where the law requires it and a way to reach a person. They also have no
   separate official Python messaging SDK. Do not pick an unofficial one.
4. **Step 6a has a GO.** The flow rules above are in. The X terms were read
   again on 16 Dec 2026 (docs/08, "X's rules as floors"). X is in
   `networks.x`: contract, services, adapters, the two migrations and the
   options. `client_v2` is gone. XDK is the only client and it is not wired.
   `XNetwork` implements `NetworkPort` and is unwired. `x.network`, `x.summon`,
   the floors and `x.quota_used` are registered.
   The run, its interaction and its slot now share one account.
   `XAccountRecord` and `XPostRecord` name their tables. The other `x_*`
   records do not, because the columns still disagree.
   The table plan in docs/08 is final. Accounts are repaired: only
   `x_account_details` references `conv_accounts`, on
   `(tenant_id, id, network)`. `XAccountRecord` matches that table.
   `XPostRecord` matches `x_posts`. `x_mentions` and `x_inbox_items` are gone.
   A mention is `conv_interactions`. The inbox is `conv_inbox_items`.
   `conv_intake_cursors` holds one cursor per account and stream, and the
   cursor moves only with the interactions that read covered.
   `x_drafts.mention_id` points at `conv_interactions`. Direct messages and
   X Chat are `conv_threads`, `conv_interactions` and `conv_publications`.
   `x_chat_state` keeps `encrypted`. Mismatch count 0.
   Deletions are `conv_network_deletions`. Each module clears its own rows
   in its own trigger. The 24-hour job is `conversations.job.deletion_deadline`.
   Rows stay until the account is deleted. `require` uses the registries of
   the modules that are installed and enabled (`kazsocial.modules`). Until
   profiles exist, every installed module is enabled. Shared tools are
   `tool.*` and implement `ToolPort`. **Step 6a is complete. Step 6b needs
   a separate GO.** Foreign keys that were left stay a debt.
   The owner asked that the other networks
   (Instagram, WhatsApp Business, Facebook Messenger and so on) and the staff
   channels (Telegram, Teams, Slack, WhatsApp for staff and so on) be
   **ready**: declare each as a stub module, or a stub adapter of the
   `channels` module, with its manifest, options and `NotWired` classes, so
   that wiring one later changes nothing else.
   Instagram, WhatsApp and Messenger are those stub modules. Channels is
   the staff module. The conformance checks are in `kazsocial.testing`.
   Step 6b is complete.
4. Steps 7 (profiles) and 8 (rewrite docs/06, docs/07 and AGENTS.md for
   modules), as docs/08 says.

National IDs: a place is kept for them in identity (staff sign-in only), and
nothing is built. Leave them so until the owner asks.

## Known debts

### Security-core audit pass (31 Dec 2026 / 1 Jan 2027)

`docs/reviews/2026-12-31-security-core-pass.md` (read-only first pass, starting at
`security/adapters/websocket.py`): **0 critical, high or medium**, 6 low and 2
informational. Per the finish line the lows are recorded here for later work rather
than fixed in the green run:

- WebSocket client has no post-handshake read/idle deadline (latent: it has no
  production caller until a socket-mode gateway is wired) and does not validate
  control-frame sizes/fragmentation exactly per RFC 6455.
- Permit-free effect kinds are selected by broad name prefixes (`channel.`,
  `webhook.`); a future network write misnamed with one would skip permit binding
  (the stop switch and journal still apply).
- Only the in-process rate limiter is wired; the shared/Redis limiter is a stub, so
  limits multiply per process (database account lockout backstops brute force).
- The local master-key file is read without an owner/mode/ACL check.
- The runtime role password appears in `CREATE/ALTER ROLE ... PASSWORD` SQL text
  (possible Postgres statement-log exposure; not injection).
- Info: an X app-id registration oracle through differing webhook responses (all
  deliveries stay HMAC-verified); log redaction masks URL/path token shapes but not
  arbitrary bare secret arguments (no current call site logs one).

The formal **whole** audit (the remaining modules, deployment/Helm/Compose
hardening, dependency CVEs, OAuth/SCIM, the web UI) and the two outside proof
rounds remain the finish gate before a real account.

Found while the networks were built (25 Dec 2026), to do before a real account
is connected:

- **Settled 25 Dec 2026 (web-connect): a platform sign-in is finished only by the
  member and browser session that began it.** The state is stored as a hash in
  `conv_connect_attempts` with the member and session, used once and expired;
  another member or session cannot spend it. Proved by
  `test_a_sign_in_is_finished_only_by_who_began_it_in_that_session`.
- **Staff sign-in counts tries in one process**, checks a new password against the
  default policy and not the organisation's, and cannot yet require a second step.
- **WhatsApp: a person's new number does not carry an earlier stop or block.**
- **A platform's rules about the words of a reply** (disclosure, health,
  impersonation and others) ask for a person each time until moderation can
  answer for them.
- **Which of several Pages is meant** cannot be chosen when Instagram or
  Messenger is connected: exactly one Page must be granted.


Found while the second half was built (25 Dec 2026), left for later work:

- **Exporting a whole organisation** is not built: most modules have no export
  of their own, and an answer cannot be streamed. The button is hidden.
- **Escalation to the next person in an approval chain is built** (25 Dec 2026,
  `docs/progress-escalation.md`, `tests/test_approval_chain.py`): when a step's
  minutes pass, the next role or member is asked once, the first valid decision
  counts once, and time never approves. Still open: the staff form does not edit
  a chain, and the *moderation-rule* escalation path
  (`save_escalation_rule`, `evaluate`, the flow holding a reply) stays unwired;
  its steps are in `docs/progress-x-signin.md`.
- **An opening line that says it is automated** is added after the model writes,
  but a person's later edit can take it out: nothing asks again at the send.
- **X says of few accounts that they are bots** (`org_only` alone). The rest is
  told only by our own signs.
- **The web service** has no limit for slow headers or for the number of
  connections (the proxy must set one), counts its limits per process, and takes
  no address ranges in `web.trusted_proxies`.
- **WhatsApp, Instagram and Messenger can now be connected from the web**
  (25 Dec 2026, `docs/progress-web-connect.md`); their app secrets and the first
  organisation still use operator commands on the server (`first-org` exists,
  `docs/11-first-start.md`). A browser page that creates the first organisation
  is deliberately deferred: the web service holds the narrow database role, not
  the owner password.
- **The first flows name an approval policy for the whole organisation,** so a
  stricter policy added later for one account does not change them.
- **Routes with no handler** are listed in `docs/13-routes-not-built.md`.
- **A rejected or expired request to delete a post** tells nobody; approval
  policies have no history; an agent run does not record its sources.
- **Files in S3 or MinIO** are not built, so Kubernetes with two workers cannot
  share uploaded files. There is a backup script for Docker Compose only.
- **Ramadan quiet hours, campaigns and threads of posts** are not built.

These are left for the steps named; none of them blocks step 5.

Found by the ninth outside review (25 Dec 2026), rated medium, and left for
later work by the owner's rule. What each repair leaves open is in its own
`progress-round9` record, under "Still open".

- **Medium. The guide's clean-up of a new module removes too much:** the channel
  simulator the check asks for, and the registration of private kinds that sits
  in the notes migration of the network starter.
- **Medium. `new_module.py` looks for taken names in the Python that runs it,**
  not in the one it recommends installing into.
- **Medium. The check's stand-ins for the database and the account store differ
  from the ports:** `read_only=`, `max_lag_s=` and `params=` are refused, and
  `save_account` returns the account instead of its id.
- **Medium. The Slack and Discord examples declare working calls as stubs.**
- **Medium. The deletion proof takes a unique index of several columns apart,**
  so it can refuse a correct module.
- **Medium. The Bluesky simulator compares message numbers as words,** so "10"
  after "9" is not read. Only the simulator does this.
- **Medium. The Mastodon example** lacks `ACTION_METHODS` and returns its own
  page instead of `FetchResult`.

Found by the eighth outside review (25 Dec 2026), rated medium or low, and left
for later work by the owner's rule:

- **Medium. An answer made for a delivery can carry a sender's data:** the
  guard passes ids under four characters and words written as JSON escapes.
  Only the platform that sent them gets the answer.
- **Medium. A vault that fails with an unknown error** still counts as "no
  secret" when a request is signed or verified (`signing.py`).
- **Medium. One platform account that two organisations hold** at a shared
  webhook address gets no messages in either until one disconnects it: the
  shared secret cannot say whose they are. The log says so; staff are not told.
- **Medium. `Host.webhook`, called by an operator's own code for one account,**
  gives that account a report that names none. Use the address calls for a URL
  that serves several.
- **Medium. The module check only says "not proved"** about the first poll when a
  module gives it no `message_arrives`, and no shipped example gives one.
- **Medium. The deletion proof can refuse a correct module by chance** when its
  id column is only a few characters wide.
- **Medium. `new_module.py` can miss a prefix** that an installed module owns and
  the checkout's example of the same module does not.
- **Medium. The module check accepts an `answer_delivery` that raises:** the
  delivery is stored, but the platform is asked to send it again each time.
- **Medium. An adapter's own refusal text** can still reach a staff event, and a
  card already sent to staff cannot be recalled.
- **Medium. Looking for messages that are gone but not cleared** reads all of an
  organisation's publications at each worker pass. It needs an index of its own
  before an organisation has very many.
- **Low. Both guides' lists of port methods leave out `answer_delivery`,** and
  their walkthrough puts a message before the first poll, which their own rule
  says is not read.

Found by the eighth outside builder (a YouTube comments module from the guide
alone, 25 Dec 2026), rated medium or low, and left for later work:

- **Medium. A quota that all organisations share cannot be counted** across two
  processes or a restart: a global table is read-only at run time. The platform's
  own refusal, with the time it ends, still makes every reply wait.
- **Medium. The guide does not say when an adapter may record what it
  reported.** The next poll brings the last saved cursor; only that proves it.
- **Medium. An invented `value_type` of a setting** passes the module check and
  fails when the module is added.
- **Medium. A webhook cannot say that consent was withdrawn,** and an account
  that already needs a new sign-in is not asked again. An operator erases it
  with `Host.erase_account`.
- **Medium. A storage limit does not reach** our own posts that answer nothing, a
  module's own tables, or audience memory under a legal hold.
- **Medium. The guide does not say** which kind a comment under one's own post is
  (a public "stop" depends on it), who calls `start_connect`, `finish_connect`
  and `disconnect`, or where an application's own secret is kept.
- **Low.** The check reports a `TypeError` without its message, does not explain
  which made-up post it answers, disconnects the simulator it still sends with,
  and prints a "problem" line above "No problems". The copy script writes
  "Youtube".

Found by the seventh outside review (24 Dec 2026), rated medium or low, and left
for later work by the owner's rule:

- **Medium. `new_module.py` can write a prefix it did not check.** A network
  named `whatsapp` with the prefix `place.` ends with `whatsapp.`: the name is
  replaced after the prefix. Protect what was already replaced, and check the
  finished manifest.
- **Medium. Both guides' `connect_and_receive` example** ignores the id that
  `save_account` returns. For an account that is already stored it then opens
  the webhook under an id that does not exist. Use the returned id.
- **Medium. A failed read of the account uses up one of the eight asks** about
  an unknown outcome (`flow_sql` lease, `host.py`). Staff are still told.
- **Medium. Two local runs of `scripts/run_tests.py` at once** remove each
  other's database containers: the names depend on the part only. GitHub's
  runs are not affected.
- **Medium. The count of collected tests ignores the class name,** so two
  classes in one file with a method of the same name hide a missing one.
- **Low. A button press that the chat app delivers twice is answered twice.**
  The decision counts once.

Found by the seventh outside builder (an Instagram module from the guide alone,
24 Dec 2026), rated medium or low, and left for later work by the same rule:

- **Medium. The shipped Instagram module is a stub that owns `instagram.`,**
  so the guide's "use that module" leads nowhere. An outside module needs
  another prefix.
- **Medium. The guide does not say which adapter methods each role can bind**
  (`send_private does not match role in_reply_to`).
- **Medium. A platform that reports no block:** a refused send cannot record
  one, so the person's other waiting replies stay.
- **Medium. A module cannot ask the drafting model to say that the account is
  automated,** nor learn when that is due. Its floor can only refuse.
- **Medium. One comment gets one flow,** so a public and a private reply are
  not both offered. Not tested.
- **Medium. A reply whose worker died while sending, and which the platform
  says is absent, blocks every later draft for that message.** It is refused,
  never sent twice, but no person can clear it yet
  (`docs/progress-round7-send.md`).
- **Medium. On an account that has a post with no id, a public "stop" meant for
  somebody else's post** also opts its writer out.
- **Medium. Reviewers on a chat connection that was switched off** get no card
  for a request opened meanwhile until the reviewers change. It is logged.
- **Medium. The shared webhook address** does not serve a platform that signs
  the address it posts to, and one organisation whose secret cannot be read
  makes the platform send the whole delivery again until its key is removed.
- **Medium. When the platform says a message is gone and clearing its words
  fails,** the failure is logged and not tried again.
- **Low. A link code shown in a group while the channel is switched off** is not
  spent. It ends within 15 minutes.
- **Low. The guide** points into `examples/`, documents no way to unit test a
  wired send without a permit, and has no full example from start to reply for
  a webhook network.

- **A platform whose webhook challenge word differs for each account** (VK)
  cannot be declared: the words are one value for the module. RSA signatures and
  bearer tokens checked against a key set cannot be declared either.
- **A module cannot join a conversation** through the journal, so on Matrix a
  person accepts each invitation in the platform's app.
- **The image and Compose wire `migrate`, `api`, `worker` and `all`** (one image,
  `python -m kazsocial.config.deployment <role>`; `deploy/compose/docker-compose.yml`
  runs migrate first, then api and worker). The `scheduler` and `dispatcher`
  roles are still not wired and sit behind the `not-wired` Compose profile; the
  worker runs the periodic jobs in a single deployment.
- **A staff text decision** (`approve <id>`) is not answered in the chat app.
- **Templates with parameters**, and a screen or flow that sends a template.
- **A suspended organisation's network webhook** is answered 401, so a deletion
  the platform reports meanwhile is not recorded by that path.
- **An organisation's own opt-out words** have store calls only: no screen, no
  permission and no audit entry.
- **The record gate's column reader** stops at the first comma inside a check
  list, so it does not see columns added to `conv_drafts` after `0011`.
- **An effect whose outcome stays unknown:** its publication can stay pending
  until a person settles the effect.

- **Records not declared yet:** these module tables have no record that
  names them, so the record gate does not check them yet:
  - agent: `agent_runs`, `agent_steps`, `prompts`, `tool_calls`
  - governor: `approval_policies`, `approval_requests`, `approval_decisions`,
    `draft_comments`, `delegations`, `kill_switches`, `engagement_rules`,
    `posting_caps`, `crisis_modes`, `escalations`
  - knowledge: `kb_sync_runs`, `kb_vectors`; memory: `memory_entity_merges`;
    models: `model_routes`, `model_spend_reservations`; moderation:
    `blocklists`, `blocklist_entries`; scheduling: `schedules`,
    `campaign_items`

  Declare each (the first line of its docstring names the table) and
  reconcile it. Treat the contract as the source of truth, unless it is the
  poorer side.
- **Closed lists that should be registries** (docs/08, "Closed lists become
  registries"): `ActionType` is gone. Event types are the registry
  (`events.py` per module, read by `kazsocial.events.catalog`). Feature flags
  gained a `flags` registry kind; `x.community_notes` is the first entry.
  `KEPT_UNTIL` is empty. Permission and role catalogues still live in
  tenancy's `services/`. The X account and X app permission ids are now
  `network_account.*` and `network_app.*`.
- **The draft's agent:** `agent_runs.draft_id` points at `conv_drafts` and
  is set null when the draft is deleted. The persona stays `agent_runs.persona_id`.
- **scheduling and the governor:** settled in the step 5 preparation. Scheduling
  requires the governor. It does not decide blackouts, quiet hours or the stop switch.
- **tools:** settled. Shared tools and core tools are `tool.*`. X-only tools
  are `x.tool.*`. Each shared tool implements `ToolPort`.
- **Legacy channels:** settled. `channel_messages.approval_request_id`
  references `approval_requests`. The card rules are in `channel_approval_cards`.
- **API:** some `conv_*` tables are reached by the retargeted inbox, mention,
  draft and private-conversation routes. The rest stay `_NOT_YET` in
  `kazsocial/api/resources.py`.
- **Carried from step 3:** permission and role catalogues live in tenancy's
  `services/`, not declaration files. People enums have no bilingual-title
  gate. `kazsocial.authz` is gone from `SUPPORT`. docs/06, docs/07 and
  AGENTS.md describe the modules.
- **Waiting on the owner:** the web UI stack. **Waiting on X:** the open
  questions in docs/08 (self-hosted installs, outside models, a public
  company account without consent, reading list members and Space hosts
  live, opening one post by its link, XDK's session).
- **Adapter `Permit.allows` does not prove the decision exists.**
  `Permit.allows` compares the tenant, the action, the network, the account
  and the expiry. It does not read `decision_id`. The X adapter
  (`_require_permit`), the Bluesky example (`_covers`) and the network
  starter's `outward_action` all stop there. `EffectIntent` does not carry
  a permit, and the journal does not look up the decision. A permit object
  whose decision row was never written still passes those checks. The
  check factory relies on that: it has no decision row.
  `GovernorService.permit` is the production check. It loads the decision
  before it constructs the permit. Teaching every adapter to query the
  decision log would make a network adapter depend on the governor's store.
  That dependency is not this repair. The construction gate is what stops
  a module from minting the object.

From the parts joined on 25 Dec 2026 (medium or low):

- Two decisions at the same moment can both pass a posting cap. The check at the
  handoff then holds both.
- A workspace that ever had a connected account can be archived but not deleted.
- Removing an organisation keeps its audit record and an emptied row, because the
  audit log only grows.
- Quiet hours for Ramadan, scheduling and campaigns are not built.

## How the moves were done

So the next agent can repeat them:

1. Move the files with `git mv`: the contract becomes `ports.py`, and
   adapters, services and the migration move too. Give the module a
   `module.toml` (id, layer, requires, prefixes, table prefixes or exact
   table names).
2. Move the area's options into the module's `options.py` with their ids
   unchanged. An option that changes module takes the new module's prefix,
   with every use renamed. Add the area to `_MOVED_AREAS` in
   `kazsocial/options/areas/intelligence.py`, and the module to
   `INTELLIGENCE_MODULES` or `PEOPLE_MODULES` in `tests/conftest.py`.
3. Turn X types into conversations types, in Python and SQL.
4. Declare the records and reconcile them with their tables. Keep comments
   out of `create table` bodies: the column splitter reads them as part of
   the next column. Put notes above the table.
5. Settle every upward import the gates report. Move the type down to the
   lowest module that needs it, or offer a `Protocol`. Never loosen a gate.
6. Run the suite, `scripts\gen_catalog.py --write`, and a per-file
   comparison of collected test counts against the last commit, so a test
   that silently stopped running is caught. Then commit.
7. Apply every migration, in `discover()` order, to a disposable Postgres
   with pgvector (`tests/test_schema_postgres.py`). Set
   `KAZSOCIAL_TEST_PG_CONTAINER` or `KAZSOCIAL_TEST_DATABASE`. The database name
   must contain `test` (the container database is `kazsocial_test`). The test
   skips when neither is set; an agent still runs it before the commit and
   reports the result. The schema must load.

Two things to know about the tools:

- Write files with LF line endings.
- Pass `--basetemp` to pytest, pointing at a scratch folder, when the default
  temporary folder is locked.

## For the merge

### The gate that refuses home-made cryptography (Grok's files)

This is the exact rule for `crypto_problems(modules)` in
`kazsocial/kernel/gates.py`, called from `shared_problems`
(`kazsocial/testing/support.py`) for the module's own files
(`item.startswith(module.package)`) and from the kernel gate test over every
installed module. It returns English lines that start with
`hand-written cryptography`; `kazsocial/testing/check.py` gets one bilingual row
for that prefix, with an English and an Arabic hint.

**Scope.** Every Python file `module_files` returns, except a file under a
directory named `tests` relative to that module (a test may carry a published
vector). A folder named `tests` above the checkout does not exempt the
module. Also except `kazsocial.modules.security.adapters` and what is below it
(the one SDK home for `cryptography`; `SDK_HOMES`).

**The rule.** A module calls a cryptographic primitive; it never implements
one. In scope, each of these is refused:

1. A call to `pow` (plain or `builtins.pow`) with exactly three arguments
   (modular exponentiation).
2. A `BinOp` `Pow` whose base and exponent are both integer constants and
   whose exponent is 64 or more (a field or curve size written as `2 ** n`),
   and a constant `<<` of 64 or more (`(1 << 255) - 19` is the same constant).
3. An integer constant of more than 64 bits (a curve, field or order
   constant). A bytes constant is not refused: a made-up key or test data is
   ordinary bytes.
4. A use of any of `hashlib.sha512`, `hashlib.sha384`, `hashlib.sha3_256`,
   `hashlib.sha3_512`, `hashlib.blake2b`, `hashlib.blake2s`, `hashlib.new`,
   `hashlib.pbkdf2_hmac`, `hashlib.scrypt`, `hmac.digest`, including an
   imported name or an alias (`from hashlib import sha512`,
   `import hashlib as h`, `from hmac import digest`). `hmac.new` whose digest
   is one of those hashes, including the string `"sha512"`, is the same
   refusal. `hmac.new` with SHA-256 stays allowed.
5. A file that has a function or class whose name contains one of
   `sign`, `verify`, `ed25519`, `curve`, `cipher`, `encrypt`, `decrypt`,
   `hmac`, `mac`, `nonce`, and that also has both an `int.from_bytes` call
   and one of `%`, `<<`, `>>`, `&`, `^` (bit or modular arithmetic on a
   key-sized number: a primitive written by hand).

**Allowed everywhere** (not cryptography written by hand): `hashlib.sha256`
(a content digest, a checksum), `hmac.compare_digest` (a constant-time
compare), `hmac.new` with SHA-256 (the standard library's MAC), `secrets`
(randomness for a one-time code), `base64` (an encoding), and `int.to_bytes`
/ `int.from_bytes` for ids. The security module's `adapters/` may use
`cryptography` for everything.

**Negative controls.** Each must be refused by the check it names; each is
one small file added to a sample module in `tests/test_kernel_gates.py`:

| Control | Refused by |
|---|---|
| `def mac(key, body): return hmac.new(key, body, hashlib.sha512).digest()` | 4 |
| `digest = hashlib.new("sha512", message).digest()` | 4 |
| `shared = pow(base, secret, modulus)` | 1 |
| `FIELD = 2 ** 255 - 19` | 2 |
| `FIELD = (1 << 255) - 19` | 2 |
| `import hashlib as h; h.sha512(b"message")` | 4 |
| `from hashlib import sha512` | 4 |
| `from hmac import digest` | 4 |
| `hmac.new(b"key", b"message", "sha512")` | 4 |
| `ORDER = 7237005577332262213973186563042994240857116359379907606001950938285454250989` | 3 |
| a restored `examples/discord/kazsocial_discord_channel/ed25519.py` (it had `verify`, `int.from_bytes` and `%`) | 5 |
| `def verify(public, message, signature): n = int.from_bytes(signature, "little"); return (point * n) % FIELD` | 5 |

**Positive controls.** Each must pass: `hashlib.sha256(text.encode()).hexdigest()`,
`hmac.compare_digest(expected, given)`, `hmac.new(key, body, hashlib.sha256)`,
`hmac.new(key, body, "sha256")`, `secrets.token_hex(16)`,
`base64.b64encode(raw)`, `pow(2, 10)`, `(1 << 10) - 1`,
`int.from_bytes(raw, "big")`, and the security module's own
`adapters/signing.py`.

**Test that the gate itself works.** The negative controls must fail the
check, the positive ones must not, and the gate must be run over the installed
modules with no problem (after this work: no module implements a primitive;
the Discord example's hand-written Ed25519 is gone).

### Channels migrations 0007 and 0008

Another branch already uses the channels migrations `0007` and `0008`, so this
branch numbered its own from `0009` (`0009_connection_fields.sql`,
`0010_connection_adapter.sql`). Until that branch merges, the numbering gate
(`tests/test_kernel_gates.py::test_module_tables_are_owned_secured_and_linked_downwards`)
reports the gap: it wants `0001, 0002 and so on` with no hole. The gap is
chosen over the collision: reusing `0007`/`0008` here would leave two
migrations with one version, which the runner refuses after the merge. The
gate goes green when the other branch's two files land beside these.

### Codex 12: what is not wired

The exact inventory after this pass. An option is wired or a stub (docs/07);
a method still raising `NotWired` is named here as a debt.

**Vault** (`src/kazsocial/modules/security/adapters/`):

| Adapter | Wired | Not wired, and why |
|---|---|---|
| `BuiltinVault` (`secrets.vault.builtin`) | put, resolve, rotate, describe, list_secrets, destroy_version, delete, health | none |
| `LocalMasterKey` (`secrets.kms.local`) | all nine | none. It reads a 32-byte key from `master_key_path` (or `master_key` in a test); the composition does not pass the declared setting yet |
| `AesGcmEnvelopeCipher` (`secrets.envelope.aes_gcm`) | seal, open | encrypt_column, decrypt_column, blind_index, reencrypt. They belong to the options `security.column_encryption` and `security.blind_index`, which stay stubs: no column list and no blind-index key are designed |
| `AesSivCipher` (`security.crypto.aes_siv`) | none | all six. Deterministic encryption is not on the finish line |
| the outside vaults (HashiCorp, AWS, Azure, GCP, Kubernetes, mounted files, environment) | none | every operation. Each is a separate deployment backend; the built-in vault serves the finish line |

**Connection store** (`channels/adapters/store_postgres.py`):

| Adapter | Wired | Not wired, and why |
|---|---|---|
| `PostgresChannelStore` (`channel.store.postgres`) | create_connection, update_connection, delete_connection, get_connection, list_connections, route, record_message | history: `channel_messages` keeps no sender id or chat type, so an `IncomingMessage` cannot be rebuilt. `route` resolves the key's digest through `TenantRoutesPort` (an active organisation only), reads the connection bound to it, and refuses a disabled connection or a channel module or option that is off |
| `PostgresChannelOutbox` (`channel.outbox.postgres`) | none | enqueue, claim_due, mark_sent, mark_failed, mark_unknown, record_receipt, get_item, list_items. The finish line sends cards through the desk's journal, not this outbox |

**Outbox** (`events/adapters/postgres.py`): `PostgresOutbox` has none
wired: append, claim, mark_dispatched, mark_failed, replay, purge. The events
the finish line writes are stored by SQL triggers in `domain_events`; no
dispatcher claims them yet, and publishing is not on the reply path.

**Tenant routes** (`storage/adapters/tenant_routes.py`): every operation is
wired (resolve, add, remove, list_routes, remove_all). `resolve` names only an
active organisation. The channel store adds a webhook key's digest when a
connection is created, replaces it when the key changes, and removes it with
the connection, so the webhook route is tenant-bound end to end.

## Log

- **1 Jan 2027**, branch `fix-rest2` is green: `run_tests.py --together 8` reports
  **5,442 passed, Clean** (the first run found one gate miss in the new helper, fixed in
  `a31c8cf4`, and two OpenSSL-on-PATH skips; the second run had uv, Helm and OpenSSL on PATH).
  Two `first-run-open.md` medium items are fixed test-first (re-ask when a moderation rule is
  added after approval; raise a failed embedding read instead of degrading to words-only), with
  a new port read `outgoing_rules_changed_at`, a governor change check and voted-request
  replacement, two sweep inventory lines and three new tests. The README and stale debt notes
  were reconciled, and the first security-core audit pass (0 critical/high/medium) is
  `docs/reviews/2026-12-31-security-core-pass.md`. The repo became public under MIT and PR #6
  went green on Linux CI (run 53059943079); it waits for the owner's word to merge.
- **25 Dec 2026**, the first version is closed. With Helm 4.3.3 the chart tests pass
  (15 of 15 in `tests/test_round6_deploy.py`), so every test has passed on the owner's
  PC, and `round9` went to `main`. The audit and the proof rounds stay postponed, and no
  real account is connected before them. Next: "Start here".
- **25 Dec 2026**, the fourth full run on the owner's PC: 5,437 of 5,439 passed. Only
  the two Helm chart tests failed, because Helm is not there. Repaired before it: two
  purges at once could deadlock (one lock for the installation now), and three faults
  of the tests and the checker (`docs/progress-later-7.md`). Next: "Start here".
- **25 Dec 2026**, connecting accounts in the browser, the next person for a
  waiting approval, and the failed-read sweep (24 of 24 pass) are joined. Next: a
  second full run, then `docs/first-run-open.md`.
- **25 Dec 2026**, the first full run of `round9`: 5,203 of 5,409 passed. What
  blocked was repaired: a new installation (`pg_trgm`), the first-reply script, the
  demo, X's usage call, and an escalation reason that outlived an erasure
  (conversations 0072). The rest is in `docs/first-run-open.md`. Next: "Start here".
- **25 Dec 2026**, the first usable version is joined on `round9`.
  No test, schema load or container ran. Next: the full run when the owner allows it, the one audit, and the proof rounds.
- **25 Dec 2026**, first usable version. Ten parts joined on `round9` (the table in
  "Where we are"). Nothing was run as a test.
- **25 Dec 2026**, the eighth proof round's repairs: 8 serious findings of an
  outside review, 3 of an outside YouTube builder, and one found at the merge.
- **24 Dec 2026**, the seventh proof round's repairs: 14 serious findings of an
  outside review and 5 of an outside Instagram builder. The medium and low ones
  are written down for later work, by the owner's rule.
- **24 Dec 2026**, the sixth proof round's repairs: 24 findings of an outside
  review, 36 of a deeper one, and what an outside Matrix builder stuck on. Each
  second repair was read by an independent reviewer and corrected. A subject
  policy that says "careful" no longer blocks a reply a person approved.
- **24 Dec 2026**, the project took its name, KazSocial, everywhere: the package,
  the settings, the database names, the examples and the documents.
- **24 Dec 2026**, the full run moved to GitHub Actions: a pull request runs
  every test in eight jobs (`scripts/run_tests.py`), and a push to `main` runs
  the quick checks. The old check had failed on `main` since 17 Dec because it
  installed no database packages; the full runs until now were on one PC.
- **24 Dec 2026**, the gaps the outside modules showed: the receiving and staff
  sets merged, with a limit on how many polls use the database at once. The
  owner chose Kazma's house theme for the admin UI.
- **24 Dec 2026**, round 5 repairs merged: the send, intake and check sets.
  Known limits added: a restriction or `never_reply` set by mistake cannot be
  lifted by anyone; an approval policy edited after its request was opened is
  not read again; quiet hours that hold ended the reply (repaired since).
- **23 Dec 2026**, the gaps of the outside WhatsApp module: `gap-events` and
  `gap-webhook` merged on `combine`; the second's conversations migrations are
  renumbered `0025` to `0028`.
- **23 Dec 2026**, the fourth outside review: `fix-send`, `fix-approval`,
  `fix-worker`, `fix-check` and the row security of `tenant_routes` merged on `combine`. Each
  finding was reproduced first. What each leaves open is in its record.
- **23 Dec 2026**, `line-setup` and `line-rebuild` merged on `combine`. A
  suspended organisation drafts and sends nothing, the runtime's role reads no
  list of addresses, the owner need not be a superuser, a reply LINE refuses
  for its token goes once as a push, and publications are repaired from the
  effect journal. One check changed: an outside network wired as a whole may
  leave a method it never uses not wired, with no stub option for it.
- **23 Dec 2026**, merge of the parallel builders on `combine`. A failed read is
  kept apart from a refusal, a person can settle an unknown send, and the module
  check exits with 3 when Docker is stopped. Next: the LINE findings.
- **23 Dec 2026**, step 15 part B, the review of 7ac0185 to 3ae48c2 (t15b14), parts 1 and 2. Part 1, each with a test that failed first: the master key file is read as exactly its 32 bytes, one trailing newline of a longer file dropped and any whitespace byte inside kept (`test_a_master_key_file_is_read_as_exactly_its_bytes`); a list prefix is literal text, `%` and `_` included (`test_a_list_prefix_is_not_a_pattern`); `resolve` reads `current_version` and refuses a destroyed current version or a deleted reference instead of falling back to an older one (`test_a_destroyed_current_version_is_not_resolved_from_an_older_one`); `rotate` locks and writes in one transaction, and `_active` serialises first uses and rotations with an advisory lock, so two at once give two versions in order, never a raw unique violation (`test_two_rotations_at_once_give_two_versions`, `test_two_first_uses_of_the_master_key_make_one_active_key`; two connections read before either writes); `retire_version` refuses while an undestroyed secret uses the key (`test_a_key_live_secrets_need_is_not_retired`); the connection store keeps every declared field in migration `0009_connection_fields.sql` - the adapter option id, settings, `mention_gated`, `groups_allowed`, `linked_only`, `default_locale` and every named secret reference - and the composition reads a stored connection through the store's own reader (`test_every_declared_connection_field_is_kept`, `test_the_runtime_reads_a_stored_connection_through_the_store_reader`); the connection test is named for what it proves (`test_a_connection_is_saved_read_and_logged`); the composition passes `master_key_path` to the vault it builds and to the adapters (`test_the_declared_master_key_path_builds_the_vault`). Part 2: `create_connection` makes a webhook key (or takes one), stores only its digest in `tenant_routes` and `webhook_path_hash`, returns the raw key once in settings, and `delete_connection` removes the route; `route` resolves the digest to its organisation (an active one only, `PostgresTenantRoutes.resolve`) and reads the connection bound to it, refusing a disabled connection or a channel module or option that is off; `ChannelService.receive_webhook` routes, answers a handshake as the adapter does, then hands the request to its connection's desk, with one refusal for an unknown key, a bad signature and a stale timestamp, and an error, never a success, for a database fault (`test_a_connection_routes_by_its_webhook_digest_and_leaves_with_it`, `test_an_unrouted_webhook_is_refused`, `test_a_failed_route_raises`, `test_a_failed_desk_read_raises`). The Slack example proves it end to end through the composition: a signed press arrives by the route, approves the draft, and one simulated reply is delivered; a replay changes nothing, organisation A's key never reaches B, a wrong secret is refused with the same answer, and a handshake is echoed (`test_a_slack_press_routes_approves_and_replies_once`). The desk's failed reads raise - the connection status, the webhook secret, the reviewer check - and a missing or malformed secret is a named refusal (`test_a_failed_connection_read_is_not_a_closed_channel`, `test_a_failed_secret_read_raises`, `test_a_missing_secret_refuses_by_name`, `test_a_failed_reviewer_read_raises`). Changed test, for a tightening: `test_the_desk_resolves_a_secret_and_does_not_call_reveal_on_the_store` now expects a named refusal for a malformed reference instead of a silent drop; `test_every_declared_connection_field_is_kept` reads settings without the once-returned key. The channels migrations are `0009` and `0010` (the concurrent branch has `0007` and `0008`); the numbering gate is red until they merge. The catalogue is regenerated.

  What both guides should say, English and Arabic (the guides are not edited here):
  - A chat connection's webhook key is shown once, and only its digest is stored; the route is removed with the connection. / مفتاح خطاف الويب لاتصال المحادثة يُعرض مرة واحدة، ولا تُحفظ إلا بصمته؛ ويُزال التوجيه مع الاتصال.
  - A webhook is routed to its organisation before anything else is read. An unknown key, a bad signature and a stale timestamp get the same refusal, and nothing is stored. A database fault is an error, so the chat app sends the message again. / يُوجَّه خطاف الويب إلى جهته قبل قراءة أي شيء آخر. المفتاح المجهول والتوقيع الخاطئ والطابع الزمني القديم تُرفض الرفض نفسه، ولا يُحفظ شيء. وعطل قاعدة البيانات خطأ، فتعيد منصة المحادثة إرسال الرسالة.
  - A handshake is answered as the chat app's adapter answers it. / يُجاب التحقق من العنوان كما يجيبه محول تطبيق المحادثة.
  - A failed read is never a closed channel or a missing secret: the desk raises, and the card is tried again. / القراءة الفاشلة ليست قناة مغلقة ولا سرا غائبا: يرفع المكتب الخطأ، وتُعاد البطاقة.
  - The vault resolves the current version of a secret, never an older one after the current one is destroyed, and a deleted reference does not resolve. / الخزنة تحل الإصدار الحالي للسر، لا إصدارا أقدم بعد تدمير الحالي، والمرجع المحذوف لا يُحل.
  - The local master key file is exactly 32 bytes; one trailing newline of a longer file is ignored, and any other whitespace byte is part of the key. / ملف المفتاح الرئيسي المحلي 32 بايت بالضبط؛ يُتجاهل سطر جديد واحد في نهاية ملف أطول، وأي محرف بياض آخر جزء من المفتاح.
- **22 Dec 2026**, `grok-check` review round, commits `c62cc0a` through the suite
  record. A network with no floors is refused. A record names its table in
  two backticks. The five guide sentences agree. SQL visibility is public,
  private, or unknown. A sentence the check writes carries a code. Second 26
  stays partly: the intake drive belongs to the other builder. Codex 24 is
  debt. The whole suite is 2,501 passed in 1606.34s with
  `KAZSOCIAL_TEST_PG_CONTAINER=kazsocial-grok-test` (the schema loaded). Not pushed.

- **22 Dec 2026**, step 15 part B, the whole suite once at the end: 2,463 tests, all passed, none skipped (`KAZSOCIAL_TEST_PG_CONTAINER=kazsocial-schema-test`, exit 0). The catalogue is 2,700 options, 127 wired. Not pushed.

- **22 Dec 2026**, step 15 part B, Codex 12 (the vault and connection store inventory): `BuiltinVault` stores a secret sealed with AES-256-GCM under a data key that `LocalMasterKey` wraps, and resolves it by reference (`tests/test_vault_postgres.py`: the stored ciphertext is not the value, another master key cannot open it, a rotation keeps the old version readable until it is destroyed, and a deleted secret does not resolve). `PostgresChannelStore` saves, reads, lists, updates, deletes and logs connections (`tests/test_channel_store_postgres.py`). Every operation still unwired in the vault, connection store, outbox and tenant routes is listed with its reason in "Codex 12: what is not wired"; tenant routes have none. The options `secrets.vault.builtin`, `secrets.kms.local`, `secrets.envelope.aes_gcm` and `channel.store.postgres` are now WIRED, and `test_wired_options_are_few_and_real` names them (it failed first without them). The catalogue is regenerated.

- **22 Dec 2026**, step 15 part B, Second 38 (the outside module end to end): `scripts/outside_run.py` runs with only the KazSocial wheel and the Bluesky example's wheel installed, no repository on `sys.path`. It starts a disposable pgvector Postgres, applies every migration, applies `bluesky.profile` to a new organisation, turns on the shared reply approval option, and runs the runtime example printed in `docs/10-developer-guide.md` (read from the guide and executed as printed) with the Bluesky network pointed at its own simulator. The reviewer's press goes through a desk, and the reply is delivered through the simulator (`The simulator received the reply`). `test_an_outside_module_from_its_wheel_runs_the_runtime_and_replies` builds both wheels, installs them into a clean venv and runs the script there. `tests/test_module_template.py`: 40 tests.

- **22 Dec 2026**, step 15 part B, Second 12 (a claim is not an execution): `_claim_approval` set `executed_at` before the send, so a refused or unknown send looked done. New migration `0013_claim_and_execution.sql` adds `claimed_at`: the permit sets it, `executed_at` is set only by `_mark_executed` after a done send. The guard records each once, only on an approved request that still permits, and an execution only after a claim; a claimed request is not superseded by a new draft version; `kazsocial_approval_is_claimed` replaces the claim-side reads in `Governor.permit` and the flow's recovery (`_request_claimed`). Existing rows: the old `executed_at` cannot be told apart from a claim, so it is kept (never re-sent) and copied into `claimed_at` per organisation. The outcome test now checks the stored row (done: claimed and executed; refused and unknown: claimed, not executed) - it failed first - and `test_an_upgrade_keeps_an_old_execution_and_records_it_as_a_claim` upgrades a schema that already has a row. Changed tests, for the split's meaning: `_claimed` and the executed reads in `test_an_approval_of_one_draft_does_not_send_another`, `test_an_opt_out_between_claim_and_recovery_sends_nothing`, `test_a_floor_that_now_refuses_sends_nothing`, `test_a_claimed_approval_with_no_journal_sends_once` read `claimed_at`; the schema script claims before it executes. `tests/test_runtime_repair.py`: 209 tests. `tests/test_schema_postgres.py`: 95 tests.

- **22 Dec 2026**, step 15 part B, Third 17's last part (the drain): queued work whose account, module or option was removed after it was queued could still be handed to a flow, because the unit checked the account once and the drain never checked it again. `Host._hand` now rechecks the account, its module and its option after the claim and before the flow runs (the recheck that was reverted before is back). Its stand-in stores in `tests/test_runtime_worker.py` gained what the real store has (`get_account`, `config["database"]`, `registries`), and their stored interactions carry an `account_id`; no check was weakened. New `test_a_removal_after_the_units_account_check_wins_over_the_drain`: two real connections, the drain held at its interaction read, the real removal commits, and the flow is never run (it failed first: the flow ran). `tests/test_runtime_repair.py`: 209 tests. `tests/test_runtime_worker.py`: 37 tests.

- **22 Dec 2026**, step 15 part B review repair 5 (the profile read inside the writing transaction): `operation_open_in` read `profile_modules` and the option without a lock, so a module removal could commit between that read and the write (the account and connection row locks do not stop it: profile changes take neither). Reproduced with two real connections and the real removal path (`remove_module` → `kazsocial_remove_module`): the intake transaction is held on its cursor row after the profile read, the removal commits, and the interaction is then stored. It failed first on both routes (fetch and webhook). The fix: `kazsocial_profile_read_lock` (new migration `0018_profile_read_lock.sql`) takes the profile advisory lock shared, and `operation_open_in` calls it before it reads; a profile change takes the same lock exclusively (0011), so a removal either commits before the read or waits for the reader's transaction. No deadlock: every profile function touches only profile tables, so no path takes the profile lock and then an account, connection, conversation or channel row; intake (account row, then shared lock) and card send (connection row, then shared lock) keep one order, and the lock lives only inside the database transaction, never across a network call. `tests/test_runtime_repair.py`: 208 tests.

- **22 Dec 2026**, step 15 part B review repair 4 (housekeeping beside the units): `RuntimeWorker.pass_once` awaited `_run_housekeeping` before any unit started, one organisation after another, so one hanging clean-up stopped every organisation from being served (the reviewer saw three organisations, none served; with the 30 s statement timeout that is 30 s per organisation per pass). Housekeeping now starts as its own task beside the units: one run at a time for an organisation, `max(1, units - 1)` runs together (never every place of the database pool), each run under a time limit (`maintenance_timeout_s`, default 30 s, the statement timeout; a timeout is a failure with the same increasing wait), its own increasing wait on failure, and no effect on the organisation's retry or failures. `stop()` cancels every run and waits for it within the stop bound, leaving no task behind. `_discover` now reconciles with storage: an organisation `kazsocial_tenant_ids()` no longer names is forgotten with its queued work, block and housekeeping state (unless its unit still runs). Five tests failed first: a hanging clean-up with three organisations (all three units served, the other two cleaned), no second run on a second pass, stop while it hangs, a timeout then a longer retry, and a gone organisation's state. Changed test: `test_a_slow_unit_does_not_hold_the_next_batch`'s stand-in tenant source now names every organisation that exists, as the real store does. `tests/test_runtime_worker.py`: 37 tests.

- **22 Dec 2026**, step 15 part B, the dispatch check narrowed again after the whole suite found one failure: a wired method that refuses on a branch (the Bluesky example's `reply`, which calls `_not_wired()` when the simulator cannot answer) was refused as a stub. A declared stub is now a straight-line method whose code always ends in `not_wired`; a method with a branch is not one. `tests/test_step11_proof.py` is green again. `tests/test_runtime_repair.py`: 206 tests.

- **22 Dec 2026**, step 15 part B, the dispatch check corrected after the whole suite: the option-status check refused `conversations.reply` (its approval option is declared a stub while the send is wired), so `_prepare_dispatch` now reads the method's own code object for a `not_wired` call instead. The hand-time account recheck in `Host._hand` was reverted: it broke the worker's fake-store tests, and Third 17's drain generation is still missing, so that line is partly again. `tests/test_runtime_repair.py`: 206 tests (the intake race is parametrised over fetch and webhook).

- **22 Dec 2026**, step 15 part B, older finding Second 18: `_prepare_dispatch` proved only that the method existed. It now also refuses an attribute that is not callable, a method that is not async, and an action whose option is declared as a stub (`Status.STUB`), all before the journal, the answer slot or the publication is opened. `test_a_binding_to_an_unusable_method_is_refused_before_any_effect` covers the three (it failed before the fix: the not-callable case was recorded DONE). The line is settled; `tests/test_runtime_repair.py`: 205 tests.

- **22 Dec 2026**, step 15 part B, older finding Second 32: the whole-batch refusal was proved on the poll route and the direct store call, not on the webhook route. `test_a_mixed_webhook_batch_writes_nothing` drives a valid first item and a wrong-account second through `Host.webhook` and finds no person and no interaction stored. The line is settled; `tests/test_runtime_repair.py`: 204 tests.

- **22 Dec 2026**, step 15 part B, older findings Second 4 and Third 17: the recheck is now inside the transaction that writes. `advance_intake` locks the account row (`for share`) and checks its status, its module and its option in the same transaction (`operation_open_in`, moved into profiles' ports so the query stays in the module that owns the tables); `ApprovalDesk._insert_card` checks the connection (`for share`), its module and its option in its own transaction, refusing before the card row with `RefusedBeforeEffect` (the effect is recorded refused, never unknown); and `Host._hand` reads the account again before handing work to a flow. Two real connections prove that a removal which commits first wins on fetch, webhook and card send: the write waits on the removal's lock and then refuses (`test_a_removal_that_commits_first_wins_over_the_intake_write`, `test_a_disabled_connection_that_commits_first_wins_over_the_card_write`; both failed before their fix and pass after). `tests/test_runtime_repair.py`: 203 tests.

- **22 Dec 2026**, step 15 part B review repair 3: `SignatureScheme` accepted declarations that prove nothing (a changed body was accepted with `signed="v0:{timestamp}"`; an old request with a new timestamp was accepted when the timestamp header was not signed). It now refuses at construction, with an English and Arabic `ConfigError`: a template without `{body}`, a declared timestamp or message id header the template does not cover, a template field whose header is not declared, an unknown field, an unclosed brace, an empty signature header or separator, and a shared token that also declares a timestamp, a message id or a template. No real platform needs an exception: Slack, Discord, Telegram and the starter all construct. Both guides say it. `tests/test_signing.py`: 13 tests.

- **22 Dec 2026**, step 15 part B review repair 2: a failing housekeeping stopped the organisation's work (three passes drained 0 units). Housekeeping now runs in the pass for every organisation on its own interval (`runtime.worker.maintenance_s`, declared: default 60 s, 1 to 3600), claimed before the call, with its own increasing wait on failure and a log of the exception type only; it never touches the organisation's retry or failures and runs whatever the unit's state, the stop switch included. `test_a_failing_housekeeping_does_not_hold_back_the_organisations_work` (0 drained before, 3 after) and `test_housekeeping_is_not_held_back_by_the_stop_switch`, plus `test_the_composition_clears_an_expired_private_text`, which starts the real composition against Postgres. Second 16 is settled on it. `tests/test_runtime_worker.py`: 32 tests (the previous commit message says 76: that count was wrong; the file has 32).

- **22 Dec 2026**, step 15 part B review repair 1: `verify_signed_request` refused a timestamp of 400 digits by raising `OverflowError` out of the verifier. `_timestamp_seconds` now refuses a timestamp longer than 20 digits before converting it, and `test_no_header_or_secret_value_raises` holds the contract for every header and the secret (huge, empty, whitespace, NUL, non-ASCII, wrong type) across HMAC, Ed25519 and the shared token. `tests/test_signing.py`: 12 tests. The catalogue is unchanged.

- **22 Dec 2026**, `grok-check` review round, commits `864f20b` through `7c44b8c`.
  The settlement table names a test only where it covers the finding. The
  whole suite is 2,488 tests, all passed, with
  `KAZSOCIAL_TEST_PG_CONTAINER=kazsocial-grok-test` (the schema loaded). The first
  run failed five tests: four still named Bluesky options the profile no
  longer turns on, and the X stub scan treated the check recorder's nested
  class as an adapter. Both are corrected. Not pushed.
- **22 Dec 2026**, step 15 part B, the whole suite once at the end of this pass: 2,445 tests, all passed on the first run (`KAZSOCIAL_TEST_PG_CONTAINER=kazsocial-schema-test`). The catalogue is 2,700 options, 123 wired. Not pushed.

- **22 Dec 2026**, step 15 part B, older findings Third 2 and Codex 3: `test_a_private_draft_of_one_account_is_not_a_public_reply_of_another` pairs a private draft of one account with a public interaction of another on one tenant (refused, nothing sent, no answer slot); the starter's one reply route (Third 28) settles Codex 3. Both Settlement lines are settled. 2,445 tests.

- **22 Dec 2026**, step 15 part B, older findings settled from later evidence, in the guides and the Settlement table: Codex 1 (the supported composition), 11 (the starter's one reply route), 26 (the first matching flow, the platform account id), 27 (the thread and module private rules), 28 (the journal's Reconciliation contract, now in both guides, with `test_the_guides_name_the_journal_reconciliation_contract`), 35 (the build backend before `--no-build-isolation`, the channel wheel, a clean environment); Second 1 (subject flows refused, circuit resolved by use), 2 (the claimed version against a newer one), 3 (the failed-preflight race), 13 (the early completion race), 14 (module private action against the matrix), 15 (the claim token and lease), 17 (effect ownership by kind), 36 (the pure verifier). Each names an existing test that proves the whole finding; none was settled for its age. Tightened test: `test_the_guides_walk_through_intake_and_name_each_private_send_check` now also requires "first matching flow" / «أول تدفق مطابق». 2,444 tests.

- **22 Dec 2026**, step 15 part B, older findings Second 16 and Third 16: the worker's unit now runs the private text cleanup for each organisation (`RuntimeWorker(maintenance=...)`, composed as `PrivateTextService.clear_expired_private_text`; `Runtime.maintenance`), proved through `start()` by `test_start_runs_the_private_text_cleanup` (it timed out before the call was added) and `test_the_worker_runs_the_private_text_cleanup`. A network deletion now cancels stored pending or claimed intake work for the deleted interaction (`conv_intake_work.status = 'cancelled'`, claim cleared, a reason kept; migration `0009_intake_cancelled.sql` and the `IntakeWorkStatus.CANCELLED` member), proved in `test_a_network_deletion_clears_one_copy_and_never_restores_it`. Both Settlement lines are settled.

- **22 Dec 2026**, step 15 part B, group 5 item 5: both guides carry one runnable example per algorithm, the same code in English and Arabic, drawn from the channel starter (`templates/channel/kazsocial_desk_channel/checks.py`, `demo_hmac` and `demo_ed25519`): HMAC-SHA256 with RFC 4231's vector and Ed25519 with RFC 8032's. `tests/test_doc_paths.py` executes each fence and proves it is starter text.

- **22 Dec 2026**, step 15 part B, group 5 item 3: the Slack, Discord and Telegram inbound verification now calls the security module's `verify_signed_request` with each platform's declared `SignatureScheme` (data in `checks.py` / the Telegram adapter, not code). `examples/discord/kazsocial_discord_channel/ed25519.py` is deleted; the Discord test signs with `cryptography` and checks one OpenSSL signature through `verify_ed25519`. Every existing negative test stays; the Discord positive tests now name `now` (a timestamp window is enforced, where the platform states none and the stricter 300 s is chosen). Telegram's shared token is modelled as a shared-token scheme. The examples pass `python -m kazsocial.testing slack.channel` and `discord.channel` with no problems.

- **22 Dec 2026**, step 15 part B, group 5 item 2 (replay): the port says a replay inside the tolerance window is refused by the receiver that stores the effect (the desk decides a card once; the journal claims one request-and-link key once), not by the verifier, and both guides say the same. Proofs: `examples/slack/tests/test_module.py` and `examples/discord/tests/test_module.py`, `test_a_replayed_signed_request_changes_nothing`: the same signed request verifies twice and parses to the same result, then the real `ApprovalDesk._decide` accepts the card once and the second call writes nothing. Not loosened.

- **22 Dec 2026**, step 15 part B, group 5 item 1 (request signatures): `RequestSignerPort`'s HMAC-SHA256 and Ed25519 verification are wired. A platform's differences are data: `SignatureScheme` declares its header names, signed template, signature/secret encodings, prefix, timestamp unit and whether it is a shared token. `verify_signed_request` answers `False` for every failure (missing, repeated or empty header, bad encoding, empty or unresolved secret, wrong length, stale or future timestamp, changed body) and compares in constant time; `sign_request_headers` signs HMAC. The Ed25519 public key is read through the store like any value. `cryptography==51.0.1` (Apache-2.0 OR BSD-3-Clause) is pinned, imported only inside `kazsocial.modules.security.adapters`, and homed there in `SDK_HOMES`. Vectors: RFC 4231 and RFC 8032. Port change: `sign`/`verify` take an optional `scheme` (default `STANDARD_WEBHOOKS`); the port also says a replay inside the window is refused by the receiver that stores the effect, not by the verifier. Options `security.signing.ed25519`, `security.signing.hmac_sha256` and `security.signing.verify` are wired (123 wired). Changed test: `test_wired_options_are_few_and_real` names the two new wired adapters (not loosened). 2,441 tests. Not pushed.

- **22 Dec 2026**, a test that mixed two clocks: `test_failed_intake_work_retries_with_increasing_delays_then_stays_failed` measured a wait set by the database's clock with the host's clock, and failed when Docker's clock ran more than 5 seconds ahead; `test_an_idle_account_retries_without_a_new_message` then served the row it left behind. It now reads the database's clock; its limits are unchanged.
- **22 Dec 2026**, the binding check after the merge: the whole suite had 1 failure of 2,427, `test_every_network_module_matches_the_contract`. The new check refused two correct things: `send_private` bound to `person`, which the guide allows, and actions only declared for later. It is narrowed to the finding; every earlier negative test is unchanged.
- **22 Dec 2026**, merge of `grok-check`: Third 20, 21, 36 (profiles) and Third 22, 23 (the module check). The record of that branch, with its choices and where it goes on (Third 24), is `docs/progress-grok-check.md` until the branch is finished.
- **22 Dec 2026**, step 15 part B, the whole suite. 2,420 tests, all passed (the Postgres schema test ran: `KAZSOCIAL_TEST_PG_CONTAINER` was set). The first full run had two failures. `tests/test_demo.py::test_the_demo_command_prints_the_personal_path` failed once while it started its Docker container, then passed alone and in the last run. `tests/test_platform_catalogues.py::test_wired_options_are_few_and_real` failed because its expected list did not name `governor.store.postgres` and `moderation.store.postgres`, wired by K3 and recorded in this file; the list now names them (the test was not loosened, the expectation was stale). Not pushed.
- **22 Dec 2026**, step 15 part B, group 6: Third 28, Third 29 and the Discord builder's guide items 1 to 14 and 17 to 22, in English and Arabic. The starter declares `place.reply` as a flow action and binds the shared reply action too; its test runs the unmodified profile and a simulated delivery. The intake walkthrough resolves the platform account id, keeps stable event ids, advances the cursor and runs through `Host.poll`. The channel contracts (connection, capabilities, card and button, parsed message, acknowledge) are generated from the code by `scripts/gen_guide_contracts.py`, and `tests/test_guide_contracts.py` fails when a guide is behind. Commit `88942cf`. 2,420 tests. Not pushed.
- **22 Dec 2026**, step 15 part B, K5: the guides' runtime example now starts from an empty database, creates the account, interaction and draft through `save_account`, `advance_intake` and `create_draft`, then `reply_now` asks the governor, a press decides, and one worker pass sends the approved reply. Commit `1b2dadf`. 2,418 tests. Not pushed.
- **22 Dec 2026**, step 15 part B, M1: `PostgresModerationStore.match_blocklists` applies the match kind the table allows (`exact`, `whole_word`) and raises `ConfigError` for any other, so the governor denies instead of silently not applying the list. The table allows no regular-expression kind, so stored text is never run as a pattern. New `tests/test_moderation_blocklists.py` tests each kind in Arabic and English, a kind inside a word in both, an unknown kind, a pattern-looking value matched literally, and the user/domain kinds. Commit `578f6d6`. 2,418 tests. Not pushed.
- **20 Dec 2026**, step 15 part B, K2: `build_runtime` passes the effect service to the `Host`, so `Host.settle` can ask the network and record the answer instead of raising "The effect journal is not configured". Test: `test_one_settle_runs_through_the_composition` (real Postgres, through `build_runtime`: an account, a stored unknown effect and its external post; the settle ends `reconciled_done`). 2,404 tests. Not pushed.
- **20 Dec 2026**, step 15 part B, K1: the flow loop no longer gets the first connection's desk. `kazsocial.composition.DeskDirectory` holds one `ApprovalDesk` per stored chat connection; each call reads `channel_connections` for the organisation of `ctx`, so a connection added or disabled while running takes effect without a restart. `desk_for` narrows to the connection whose workspace is the account's (the first stored connection when none names one) and refuses readably, in English and Arabic, when none serves the request. Every desk gets the flow loop's `_cards_changed` (a new `set_cards_changed` on the directory, and `FlowService` prefers it). A waiting run whose card cannot be opened or sent is ended as refused, not left silent. The proof's Telegram connection row now stores its bot token reference, as production rows do. Test: `test_each_organisation_and_connection_gets_its_own_desk` (three organisations, four connections, real Postgres, through `build_runtime`): each organisation and workspace resolves to its own desk, a connection added while running is found, a disabled one is refused, and an organisation with none is refused. Changed test: `test_the_runtime_binds_one_desk_per_connection` now asserts the flow loop holds the directory and every desk reports a reviewer change, instead of the old single-desk binding. 2,403 tests. Not pushed.
- **20 Dec 2026**, step 15 part B, W12: passes run together instead of meeting at a barrier. `RuntimeWorker._run_passes` keeps a set of pass tasks; while any unit still runs, a unit that did work (`_progress`) or a wake starts the next pass at once, and `pass_once` skips an organisation whose lock is held, so a freed place serves the next ready organisation. The unit bound (`runtime.worker.units`) moved from each pass's own semaphore to one on the worker, so overlapping passes share it; one organisation still runs one unit at a time through its lock, and rotation is unchanged. `stop` starts no new pass, waits for the running ones, and a cancelled run still stops every unit and waits for each claim. Test: `test_a_slow_unit_does_not_hold_the_next_batch` (A's draft is held for ten minutes of the test clock; B's three batches and a new organisation C are served while A still runs); it failed first on the second batch. 2,402 tests. Not pushed.
- **20 Dec 2026**, step 15 part B, group 2: `tests/test_company_path.py` builds its runtime through `build_runtime` too. The registry it configures is a fresh one from the composition, not the shared one, so the test does not change another test's adapters. 2,391 tests. Not pushed.
- **20 Dec 2026**, step 15 part B, group 2 (the composition): `kazsocial.composition` has `RuntimeNeeds`, the documented dependencies, and `build_runtime`, which builds the conversation store, the effect journal, the flow store, the governor, the effect service, the drafting service, the flow loop, the Host, the worker and one `ApprovalDesk` per `ChannelConnection`. The worker discovers organisations through `DatabasePort.tenant_ids`. `Runtime.start` starts the worker and `Runtime.stop` stops it and waits for its unit. The desk takes its `wake` as a constructor argument. Both guides gained "The supported composition" / «التركيبة المدعومة», covering the connection record and its secret references, the decision path to the governor, `add_module` with the organisation's own query and write, and the send endpoint. `tests/test_step11_proof.py` builds its runtime through `build_runtime`. Tests: `test_one_function_builds_the_runtime_and_stop_leaves_nothing_open`, `test_the_runtime_binds_one_desk_per_connection`. 2,391 tests. Not pushed.

- **20 Dec 2026**, step 15 part B, the worker repair after the review of
  473b5a8 and 548fb05 (W1 to W7). `Host.next_work_at` now asks every store
  that keeps due work through its owner: the intake work through
  conversations, and the card retry, the approval completion and the pending
  approval's expiry through the flow loop (`FlowService._next_resume_at`) (new
  `kazsocial_next_approval_completion_at` and `kazsocial_next_approval_expiry`
  functions, and `FlowStorePort.next_card_attempt_at`). `RuntimeWorker`
  walks every organisation from `DatabasePort.tenant_ids` (`kazsocial_tenant_ids`)
  at start and on each pass, so a restart needs no wake and a new organisation
  is picked up without one; gives blocked and stopped work its own retry
  instead of spinning; bounds a unit (`Host.drain` hands on 10 items or 5
  seconds, then yields); isolates one failing organisation with an increasing
  delay; renews a claim while its item runs and cancels the item when the
  renewal fails; and stops with a bounded wait that cancels the unit and gives
  its claim back. Tests: `test_a_due_card_wakes_the_worker_after_a_quiet_period`,
  `test_start_walks_every_organisation_from_storage`,
  `test_blocked_and_stopped_work_does_not_spin_for_an_hour`,
  `test_one_failing_organisation_does_not_stop_the_others`,
  `test_a_due_time_that_fails_is_isolated_and_retried`,
  `test_a_pass_serves_a_second_organisation_before_a_busy_one_drains`,
  `test_one_unit_hands_on_a_bounded_number_then_yields`,
  `test_a_unit_stops_at_its_time_budget`, `test_a_lost_claim_stops_the_slow_draft`,
  `test_a_cancelled_unit_gives_its_claim_back`,
  `test_resume_time_is_the_earliest_of_every_store`,
  `test_next_work_is_the_earliest_of_every_store`,
  `test_stop_cancels_and_gives_back_a_unit_that_does_not_finish`. The stop
  switch test now advances its clock by the stopped retry. 2,389 tests. Not
  pushed.
- **20 Dec 2026**, step 15 part B, group 1 finished: the worker split and
  Third 34. `RuntimeWorker` (`runtime/services/worker.py`) is one worker for
  completion work, card work and pending intake: request paths only store and
  wake (`Host.poll` and `Host.webhook` no longer resume; `ApprovalDesk.receive`
  wakes instead of resuming), a pass runs one unit per organisation in
  rotation so a busy or failing organisation does not starve the rest, `stop`
  finishes the current unit, and `next_due` names the earliest stored retry.
  A closed account's work stays stored and is not claimed again for a minute.
  Third 34: `conv_intake_work` gained a claim token, a lease, attempts, a next
  attempt and the last error; only the token holder renews, finishes or
  releases, and an expired holder loses. A failure retries after 1, 2, 4, ...
  seconds and ends `failed` after the eighth, readable by an administrator.
  Tests: `test_a_pass_serves_every_organisation_once`,
  `test_a_failing_organisation_is_set_aside_and_the_rest_run`,
  `test_a_closed_account_keeps_its_work`, `test_the_stop_switch_keeps_the_unit`,
  `test_next_due_is_the_earliest_stored_retry`,
  `test_stop_finishes_the_unit_and_runs_no_new_one`,
  `test_a_request_path_only_stores_and_wakes`,
  `test_an_expired_claim_cannot_finish_over_the_new_holder` (two connections),
  `test_failed_intake_work_retries_with_increasing_delays_then_stays_failed`,
  `test_an_idle_account_retries_without_a_new_message`. The record gate now
  reads columns and check constraints that a later migration adds
  (`effective_table_bodies`), with `test_a_record_sees_a_column_and_a_check_added_later`.
  2,376 tests. Not pushed.
- **20 Dec 2026**, the whole suite after group 1 found one test still driving the
  approval resume through the desk's receive: `test_the_company_path_approves_in_telegram`.
  It now runs the real worker pass after each press (and before the second
  approver's send), with a `Host` over the runtime registry. The whole suite
  then passed. 2,376 tests. Not pushed.

- **20 Dec 2026**, step 15 part B, two repairs. Pool: `_LoopPool.release`
  wakes its waiters before it expires the connection, and a close that fails
  there is not raised at the caller whose work already succeeded (a
  cancellation still is). Tests:
  `test_a_failed_close_does_not_reach_release_and_wakes_the_waiter` (the old
  order raised the close's error) and `test_a_slow_close_does_not_delay_the_waiter`
  (the waiter timed out while the close waited). Intake: `advance_intake`
  writes people and threads sorted by external id. Tests:
  `test_intake_writes_people_in_one_fixed_order` and
  `test_intake_writes_threads_in_one_fixed_order`, two connections whose
  batches are reversed; a trigger takes a transaction lock per external id and
  holds both at their first row, so the interleaving is forced. Both failed
  first with `DeadlockDetected`. 2,365 tests. Not pushed.

- **20 Dec 2026**, step 15 part B, group 1: the one-transaction intake of
  Third 35. `advance_intake` now takes the batch's people and conversations
  and writes people, threads, interactions, pending work and the cursor in
  one transaction; an interaction keeps the stored id of the person or
  thread it named. The Host builds those records instead of writing them
  one by one. `observe_person` and `upsert_conversation` keep their single
  write, through the same session helpers. Test:
  `test_a_failed_intake_write_leaves_no_person_or_thread` (a text with a NUL
  byte fails the interaction insert; no person, thread or interaction row
  remains). It failed first with person and thread committed. Contract:
  `ConversationStorePort.advance_intake` gained two keyword-only optional
  tuples. 2,361 tests. Not pushed.
- **20 Dec 2026**, the first repair commit of step 15 part B. Pool: `_Held`
  carries its owning adapter and a transaction nests only for that adapter, so
  a transaction on database B inside one on A takes B's own connection and
  role; every due idle connection is expired on acquire and on release, not
  only the last one handed back; a connection that fails
  `set_autocommit` (or is cancelled) after opening is closed. Journal: `begin`,
  `finish`, `refuse`, `reclaim` and `EffectService.perform` refuse to run inside
  the caller's open transaction, because a savepoint there can be rolled back
  after the message left (`in_transaction` on `PostgresDatabase` and on the
  journal port; the slot callback is unchanged). Cards: a delivery refused
  before sending carries `retryable` and becomes a stored fault, so its
  attempts follow 1, 2, 4, ... seconds (twelve in an hour, then 2048); a
  refusal the chat app answered is settled and `mark_cards_sent` records why in
  `card_last_error`; `ApprovalDesk.reviewers_changed` is the one event a link,
  a role grant or a delegation raises, and `approvals.delegation_changed` is
  declared in governor. Tests:
  `test_a_transaction_on_another_database_takes_its_own_connection`,
  `test_every_due_idle_connection_is_closed`,
  `test_a_connection_that_fails_to_configure_is_closed`,
  `test_a_role_change_does_not_reach_the_next_transaction`,
  `test_a_journal_write_inside_an_open_transaction_is_refused`,
  `test_a_send_inside_the_callers_transaction_is_refused`,
  `test_a_refused_card_waits_on_the_stored_delay`,
  `test_a_card_the_chat_app_refused_is_settled_and_reported`,
  `test_a_granted_reviewer_role_asks_the_waiting_request`. All but P4 failed
  first (P4 proves an existing reset). Changed tests: the `_RecordingChannel`
  helper counts attempts, the crash test's `broken_mark` takes `note`, and the
  no-permit journal fake gains `in_transaction`. 2,360 tests. Not pushed.
- **20 Dec 2026**, card defect B: a short outage no longer ends waiting approvals.
  `flow_runs` stores `card_attempts`, `card_next_attempt_at` and
  `card_last_error` (migration `0005_card_retry.sql`). A card fault is recorded
  on the run with an increasing wait (1, 2, 4, ... seconds, capped at an hour)
  and nothing sleeps inside the poll or webhook; the due time is part of the
  query, so one failing run does not delay the others, and a restart keeps the
  schedule. A run ends only when its approval request is rejected, expired,
  cancelled or changed (`_request_closed`), never after a count of faults. A
  fault in recording the fault is logged and the pass continues. Two tests:
  `test_a_passing_card_fault_is_retried_and_a_lasting_one_waits` (the fault is
  stored, a later attempt sends, five faults leave the run waiting, a rejected
  request refuses it) and `test_a_short_outage_does_not_end_waiting_approvals`
  (ten minutes of a dead chat app on a test clock, then up: three waiting
  approvals are each asked once). `test_the_card_retry_delay_grows_to_an_hour`
  pins the schedule. The changed test
  `test_a_passing_card_fault_is_retried_and_a_lasting_one_is_recorded` was
  renamed and rewritten because it asserted the defect (a lasting fault
  recorded `failed` after three retries). All failed first. 2,351 tests. Not
  pushed.
- **20 Dec 2026**, card defect C is open. A member who gains `approval.decide`
  through a role grant or a delegation, with no new link, is not asked again:
  the only event that clears the cards mark is a verified link
  (`ApprovalDesk._link` calls `_cards_changed`, `clear_cards_mark`). The event
  that would do it: a role-grant or delegation write that raises the same
  `channels.cards_changed` mark, which does not exist yet. Recorded as open.

- **20 Dec 2026**, card defect A: a refused card is sent again, once. The
  journal gains `refuse` (a refusal that never reached the network: no finish
  time) and `reclaim` (one atomic update of a refused row with no finish time,
  or a reconciled-absent row, to running with `attempt + 1` and the earlier
  detail kept). `EffectService.perform` records `RefusedBeforeEffect` and
  `DeliveryNotStarted` as such a refusal, and with `retry_refused` claims one
  more attempt; the desk's card delivery sets it. Unknown, running, pending and
  done rows are never reclaimed, and a refusal the network answered has a
  finish time, so it is never retried this way. `test_a_refused_card_is_not_marked_sent_and_is_retried_under_its_key`
  now makes a real adapter call that refuses the connection first and proves
  the second pass sends exactly once; `test_two_workers_retry_one_refused_card_once`
  holds the first worker's send open while the second tries, and one card goes
  out. Both failed first. 2,349 tests. Not pushed.

- **20 Dec 2026**, the order-dependent tests of `tests/test_runtime_repair.py`.
  Two shared states made a cell pass alone and fail in a mixed run: the
  module-scoped database served one tenant (`_RESUME_TENANT`) for every card,
  policy and approval test, and a test that installed an outside module's rules
  left them installed for later tests. `_resume_org` now makes a fresh
  organisation and workspace on every call (the module-level pair the SQL
  helpers read is replaced, and the tenant's slug and the reviewer emails are
  unique per tenant), so one test's waiting runs, request and settings never
  reach the next. A `base_rules` fixture reinstalls the base rules after a
  test that installed an outside module's (`test_recovery_sends_the_modules_own_action_and_never_a_reply`,
  `test_a_held_option_is_turned_off_and_never_operational`). The proof: the file
  runs green forward, green in reverse order, and green in one fixed shuffled
  order (seed 20261220). No test was loosened; helpers and fixtures changed as
  named. 2,348 tests. Not pushed.

- **20 Dec 2026**, the Postgres connection pool, the first commit of this pass.
  `PostgresDatabase` keeps one bounded pool per running event loop instead of
  opening a new TCP connection for every `transaction`, `dispatcher_transaction`
  and `ping` (`src/kazsocial/modules/storage/adapters/postgres.py`). The size,
  wait, idle and lifetime limits are declared settings (`storage.pool.*` in
  `src/kazsocial/modules/storage/settings.py`, each with a minimum and a maximum,
  refused outside them). `pool_stats` is wired and `storage.pool.builtin` is
  wired. Every checkout runs `DISCARD ALL` and a tenant check, and the same
  reset runs before a connection is pooled again; a connection after an error,
  a cancellation or a failed reset is closed, never reused; `dispatcher_transaction`
  always gets a tenant-free connection. A transaction nested in the same task
  runs in a savepoint on the same connection (a differing tenant, isolation or
  mode is refused); one started in a child task takes its own connection and
  waits at most the acquire timeout, which is the clear error it gets instead of
  a deadlock. Twelve tests in `tests/test_postgres_pool.py` against real
  Postgres prove it: two tenants alternate over one connection and see neither
  the other's rows nor its setting, session GUC, advisory lock or temporary
  table, after an error and after a cancellation too; 200 concurrent
  transactions over a pool of 4 use at most 4 connections; a server-side kill of
  every pooled connection is survived; 1,000 transactions open one connection;
  the wait ends in a clear error; nesting; one pool per loop; a loop's end leaves
  nothing open; the setting bounds; no secret in an error. The tests found one
  defect: `DISCARD ALL` deallocates psycopg's cached prepared statements, so a
  pooled connection is opened with `prepare_threshold=None`. The whole suite
  before the change: 1,142 s, 2,336 tests, 2 order-dependent failures in
  `test_runtime_repair.py`. After: 1,058 s, 2,348 tests, 2,347 passed;
  `test_every_file_has_docstring_and_future_import` failed on one long line in
  `storage/options.py`, which is fixed. The two order-dependent failures did not
  repeat in that run; they are still open. Not pushed.

- **20 Dec 2026**, step 15 part B, the full-run fallout of the group 1 commit. One desk now serves one connection, so three tests that reused a desk for a second connection change, keeping their intent: `test_two_connections_keep_their_own_adapter_and_their_own_code` builds one desk per connection; `test_the_desk_resolves_a_secret_and_does_not_call_reveal_on_the_store` builds a second desk instead of swapping the connection; `test_both_examples_run_through_the_runtime_beside_the_step_9_paths` hands the Telegram half its own desk and points the flow at it. `test_a_link_command_redeems_its_code_not_the_command` passes the connection to `_link`, and one long line is wrapped. The governor's circuit resolver is private (`_effective_circuit`), so the service-stub contract test keeps its rule.
- **20 Dec 2026**, step 15 part B, group 1, the part that is done. Third 33 (circuit): a flow's circuit scope matches only the circuit the governor says governs that use. Third 13: the intake record carries the platform's reply-window expiry, the Host stores it on the thread, and an open window sends while an expired one is refused. Third 15: a desk refuses a different connection and handles a verified webhook's messages on the connection it verified. Third 19: reconciliation refuses a card effect through a network adapter before the adapter is asked. Third 35: the whole intake batch is checked first, and a kind of another network is refused. Third 17: the account is read again after an awaited fetch or webhook, and the connection and option are checked before each card send. Third 18: a bad webhook no longer resumes approved work. Each has a test that failed first. Still open in group 1: Third 34 (no independent retry loop for pending webhook work, no claim token), the worker split (completion processing is still called from a poll), and the one-transaction intake.
- **20 Dec 2026**, step 15 part B, the seven repairs before group 1, each with
  a test that failed first. A: the two debug prints are gone, and a gate
  refuses `print`/`breakpoint` outside the one named entry point
  (`kazsocial.testing.check`), with a negative control. B: `start_reply` stores
  the flow's policy in the same transaction as the waiting run, so a crash
  before the request is named no longer makes a valid run look stale; the
  three crash points are re-run for a flow that names a policy. C: a request
  is adopted only when its policy is the flow's named one; another policy, or
  none, is replaced, so staff are not asked to approve what the governor will
  never accept. D: `send_card` reports each eligible reviewer's journal
  outcome; the run is marked only when every card is done or unknown, an
  unknown one is logged and never resent, a refused one is retried under its
  key, and a verified link clears the mark so a later reviewer is asked too.
  E: a card fault is retried with a bounded, increasing delay before the run
  gets an end state; a lasting refusal still ends it at once, the stop switch
  leaves it waiting, and the log carries no text content or secret. F:
  `update` refuses a subject-scoped flow as `create` does, and a stored one
  is logged when it is skipped. G: every test container name is unique per
  run, so two runs on one computer cannot collide; Docker already picks each
  port and the tests read it back.
- **20 Dec 2026**, step 15 part B, group 1 started. Third 32: `/link abcd1234`
  redeems `abcd1234`, from the text or the command, never the whole message.
  Third 33, the subject half: creating a subject-scoped flow is refused until
  an evaluator exists. 2,319 tests. 2,700 options, 117 wired. The schema
  loaded. Next in group 1: Third 13, 15, 17, 18, 19, 34, 35 and the circuit
  half of 33.
- **20 Dec 2026**, step 15 part A, the third builder pass on the reviewed send
  path. The waiting send names its request and uses its own flow's policy;
  only that request releases it, in recovery too. The worker drains unsent
  cards from the waiting run, settles a run from a stored outcome, and ends
  an exhausted completion or a lasting refusal after approval, releasing the
  slot by its owner. Race 11 is proved with two connections. The matrix runs
  eight routes against sixteen violations, asserts each cell's own refusal
  and the slot, run and journal, and keeps the impossible cells in one named
  list. The real transport matrix adds six cases through the pinned client.
  2,317 tests. 2,700 options, 117 wired. The schema loaded. Not pushed.
- **19 Dec 2026**, step 15 part A, the matrix and the transport proof. Six
  reachable routes against sixteen violations through the public entry
  points, the real governor, the real journal and Postgres; impossible
  cells are named with their reason, and one allowed cell per route sends
  exactly once. The transport matrix covers a refused connection, a
  timeout after sending, a broken response, an oversized response and an
  unexpected exception, each with its stored outcome, slot and a second
  attempt that does not send. The matrix found two defects: a second
  delivery that did not claim still inserted a run against a slot it did
  not own, and `_publish_approved` re-decided without requiring the
  approval it was waiting on. Both fixed. The module-action routes are
  impossible today: no installed module binds its own flow action. 2,308
  tests. 2,700 options, 117 wired. The schema loaded. Not pushed. Next:
  race 11, then the Settlement lines the remaining Third findings name.
- **19 Dec 2026**, step 15 part A, repairs 1 to 7 of the second builder
  pass. Each has a test that failed first: the named policy binding
  (`test_a_flow_that_names_a_policy_is_not_satisfied_by_another`), the early
  completion (`test_a_completion_without_a_waiting_run_stays_pending`, two
  connections), the durable cards
  (`test_a_crash_between_the_waiting_run_and_its_cards_is_retried`), recovery
  (`test_recovery_settles_the_effect_of_the_claimed_version`), the journal
  binding (`test_a_permit_binds_every_field_the_intent_carries`), the held
  option as a plain role
  (`test_the_held_option_install_read_and_start_as_an_ordinary_role`), and
  the widened literal gate. The runtime now declares `effects`, and
  `kazsocial_effect_settled` and `kazsocial_tenant_ids` are effects' and
  storage's own functions. 2,200 tests. 2,700 options, 117 wired. The
  schema loaded. Not pushed. Next: the route-by-violation matrix, the
  transport failure matrix and race 11.
- **19 Dec 2026**, step 15 part A, the module gates and release ownership. The
  reviewed commits left three failures: runtime imported `effects`' ports and
  services without declaring the dependency, and flows read `effect_journal`
  directly. `delivery_is_stale` now lives in `effects.ports`, runtime declares
  `effects`, and the journal check is the effects-owned function
  `kazsocial_effect_settled`. `release_answer` requires an owner (the claimed
  effect or the waiting run) and the final gate re-reads the interaction.
  `tests/test_runtime_repair.py` restores the reply option it turns off, so the
  later race test no longer inherits it. 2,193 tests. 2,700 options, 117 wired.
  The schema loaded. Not pushed. Next: the approval policy repair.
- **19 Dec 2026**, step 15 part A, the races for findings 6 and 7, two
  connections each. A running effect is reconciled only after its lease, and
  a check waiting on the worker's row lock sees the completion and changes
  nothing (Third 6, settled). A refused preflight does not release another
  worker's live answer slot (Third 7, partly: the journal-state condition is
  not separately tested). The schema loaded. Next: the route-by-violation
  matrix and race 11.
- **19 Dec 2026**, step 15 part A, the settlement table. One line per finding
  of the third review ("Third 1" to "Third 40"); the table gains an `open`
  state. The lines the third review judged overstated are corrected: 16 of
  the first review and 21 of the second go to `partly`, and First 11 says it
  was judged not settled. A held option is reconciled when rules are
  installed, excluded on read, and a disagreement refuses every read
  (`test_a_held_option_is_turned_off_and_never_operational`). An effect that
  needs a permit cannot reach the journal without one
  (`test_an_effect_that_needs_a_permit_does_not_run_without_one`).
  `tests/test_settlement_table.py` knows the Third family and the `open`
  state. 10 tests added in `tests/test_send_path.py` in this step. The
  catalogue is unchanged (2,700 options). Races 6 and 7 pass with two connections. Next:
  the route-by-violation matrix and race 11.
- **19 Dec 2026**, the deletion proof no longer trusts a module's word. A
  module could list its `body` column in `fixtures.ROWS` and the proof
  dropped it, so a deleted post was never shown cleared. `ROWS` now supplies
  values only. A text column is a content copy unless the Postgres catalogue
  shows an enum type, a single-column foreign key, or a CHECK of literals; a
  copy with a format constraint is proved with the declared value instead of
  the probe word. A malformed `ROWS` (not a dict of dicts, an unknown table
  or column) fails with an English and Arabic message, and an `ImportError`
  inside `fixtures.py` is a failure, not "no fixtures". The row-security
  probe role reads the tables a trigger reads, and the slack example's
  `acknowledge` takes the port's `text=None`. Both guides corrected.
  2,178 tests. 2,700 options, 117 wired. The schema loaded. Not pushed.
- **19 Dec 2026**, step 14, Group 3 of the partly findings, both guides
  together. Codex 10: the starter demo applies the Government profile with
  every argument, quoted in both guides. Codex 11: the starter profile names
  flows, agent, channels and models and turns a local model on. Codex 26 and
  27: both guides walk through intake and list every private-send check.
  Codex 29: capabilities advertises only declared, bound actions. Codex 35:
  the wheel test installs in a clean uv environment with no source checkout,
  and the guide gives one root and the channel commands. Codex 37 and
  Second 37: a broken module's problems each get their own Arabic statement
  and remedy. 2,163 tests. 2,700 options, 117 wired. The schema loaded.
  Next: nothing in the 17; the STUCK items marked partly wait for the next
  outside builder.
- **19 Dec 2026**, step 14, Group 2 of the partly findings. Codex 20: a
  module's optional `fixtures.py` supplies values for constrained columns,
  and a text column it names is not treated as a content copy; a starter
  with a constrained `state` column passes only with it. Codex 31: the port
  check compares parameter defaults, so a required argument where the port
  has one fails. Codex 32: both validators refuse a network profile that
  enables no action, with the same sentence; `add_module` is exempt because
  it restores what a removal turned off. Codex 24 is debt: journal use is the
  runtime's, proved end to end in test_step11_proof. 2,159 tests. 2,700
  options, 117 wired. The schema loaded. Next: Group 3 (Codex 10, 11, 26, 27,
  29, 35, 37 and Second 37).
- **19 Dec 2026**, step 14, Group 1 of the partly findings. Codex 1: the
  entry-point proof asserts a done journal row for the Bluesky reply and the
  Slack card. Codex 8: a test proves the desk's default link store writes
  `channel_links`. Codex 9: `CHANNEL_CAPABILITIES` is a registry kind, the
  channel starter declares its own, and the desk reads the connection
  adapter's module before the central map. Codex 12: `PostgresTenantRoutes`
  is wired (`dispatcher_transaction` for the tenantless lookup), the proof
  resolves a webhook key to its organisation before the Context, and both
  guides document tenant routing. Codex 22: two tests prove the checker's
  post-deletion text probe reports a trigger that accepts the text and a
  kind update that keeps it. Also repaired the Bluesky example's `floors`,
  which returned verdicts after the `NetworkFloor` gate, and its test now
  asserts `NetworkFloor`. 2,156 tests. 2,700 options, 117 wired. The schema
  loaded. Next: Group 2 of the partly findings (Codex 20, 24, 31, 32).
- **19 Dec 2026**, binding repair after `2744d12`: a covering call that never
  returns `Outcome.DONE` is reported, in English and Arabic, as an action that
  does not complete against its own simulator. A stub that raises `NotWired`,
  or a method already reported as broken, is not reported again.
  2,153 tests. The schema loaded. Next: Group 1 of the partly findings
  (Codex 1, 8, 9, 12, 22).
- **19 Dec 2026**, permit refusal check in `kazsocial.testing.binding`: count only
  `EffectResult(Outcome.REFUSED, ...)` as a refusal, drive all five bad permits
  (wrong action, wrong network, wrong account, wrong tenant, expired) via
  `_permit_for_check(..., expired=True)`, name the bad permit in the problem
  text, and skip refusals unless the covering call returned `Outcome.DONE`.
  2,151 tests. The schema loaded. Next: continue step 14 from the previous log entry.
- **19 Dec 2026**, step 14, the check group. The deletion proof tells a
  constraint that refuses only the probe word apart from the tombstone, and
  proves a person tombstone clears no content row and that an insert under an
  active tombstone is refused or cleared. Row security covers delete, and a
  refusal that is not row security is reported. The check runs the SDK and
  permit gates on the module, drives each action with a non-covering permit,
  and reports a record naming a table no module creates. The starter declares
  ACTION_METHODS, constructs no permit, and both guides quote the change.
  A profile now needs a version and a module needs a profile. 2,144 tests.
  2,700 options, 114 wired. The schema loaded. Next: Codex 20 (a constrained
  schema still cannot be populated), the journal requirement of Codex 24, a
  record with no table annotation (Codex 31), a network profile enabling no
  action (Codex 32, must agree with the built-in validator), then Group 2.
- - **19 Dec 2026**, step 14, two defects in the outside-action dispatch.
  Recovery after a claimed approval sends the run's own registered action,
  never a defaulted public reply, and refuses a run whose action is not a
  flow action. A module's own action runs on a private interaction only when
  the module declares it private: `PRIVATE_ACTIONS` is a registry kind read
  from the module's `kinds.py`, the check reports an undeclared or doubly
  declared flow action in both languages, and `_network_action_for` requires
  FLOW_ACTIONS as well as ACTION_KINDS. 2,133 tests. 2,700 options, 114
  wired. The schema loaded. Next: the check group, Second 27 and Codex 4, 6,
  20, 21, 23, 24, 31, 32.
- **18 Dec 2026**, step 14 finding 31. `add_module` consults the
  organisation's stored governor settings only when the addition names a
  network. Adding `i18n` where the circuit and the approval are already
  set is accepted, and writes neither. 2,111 tests. 2,700 options, 114
  wired. The schema loaded. Next: significant finding 32, inbound network
  identity and interaction kinds are validated.
- **18 Dec 2026**, step 14 finding 30. SQL checks a token against its
  declared choices and checks an integer's type when the setting has no
  numeric floor. The rules digest includes the choice list. 2,110 tests.
  2,700 options, 114 wired. The schema loaded. Next: significant finding
  31, unrelated governor settings block adding an independent module.
- **18 Dec 2026**, step 14 finding 29. Adding a module stores the profile's
  explicit offs. The origin is `organisation`, the same origin apply
  records. A later addition does not turn that option on. 2,109 tests.
  2,700 options, 114 wired. The schema loaded. Next: significant finding
  30, setting validation differs between Python and SQL.
- **18 Dec 2026**, step 14 finding 28. A person tombstone does not clear a
  post note that shares its external id. The note write and the content
  tombstone take one lock on the tenant, the account, the subject and the
  external id. 2,108 tests. 2,700 options, 114 wired. The schema loaded.
  Next: significant finding 29, a profile's `options_off` choices disappear
  during addition.
- **18 Dec 2026**, step 14 finding 27. The deletion proof no longer certifies
  a partial clear, another network's account, or a constraint that rejects
  the probe word. An insert that does not clear stays a failure. 2,102
  tests. 2,700 options, 114 wired. The schema loaded. Mastodon still fails
  the check because it does not answer. Next: high finding 28, the deletion
  trigger cannot erase unrelated content or permit concurrent resurrection.
- **18 Dec 2026**, step 14 permit repair. The check permit left
  `governor/ports.py`. Only the governor and `kazsocial.testing.permits`
  construct a `Permit`. A module that imports the factory, or builds a
  permit through a helper, fails. No public function outside the governor
  returns one. `Permit.allows` still does not read the decision. That is a
  known debt. 2,097 tests. 2,700 options, 114 wired. The schema loaded.
  Next: high finding 27, the deletion proof cannot certify an unrelated
  or incomplete deletion.
- **18 Dec 2026**, step 14 finding 26. A wired method on an outside module
  must answer. A webhook verifier that accepts an unsigned body fails.
  A staff module without its simulator fails. 2,094 tests. 2,700 options,
  114 wired. The schema loaded. Next: high finding 27, the deletion proof
  cannot certify an unrelated or incomplete deletion.
- **18 Dec 2026**, step 14 finding 25. The check drives each declared action
  and intake through the runtime, with real port values. A module that
  returns its own result type fails, including one that only does so when
  it does not see the check's old probe. 2,090 tests. 2,700 options,
  114 wired. The schema loaded. Next: high finding 26, a wired method and
  a webhook verifier must actually work, and a staff module needs its
  simulator.
- **18 Dec 2026**, step 14 finding 24. An upgrade from a 0007 removal
  keeps those options off and names them unresolved. It does not store
  them as the organisation's own off. 2,080 tests. 2,700 options, 114 wired.
  The schema loaded. Next: high finding 25, a module cannot pass the check
  without a usable runtime binding.
- **18 Dec 2026**, step 14 finding 23. Concurrent add and remove take one
  tenant lock before they read dependencies. An enabled module cannot
  keep a required module off. 2,079 tests. 2,700 options, 114 wired.
  The schema loaded. Next: high finding 24, an upgrade from the 0007
  removal must not reclassify those options as the organisation's own
  off without surfacing them.
- **18 Dec 2026**, step 14 finding 22. A repeated restoration is idempotent.
  An organisation-off option stays off, and `add_module` returns the
  options the database leaves on. 2,078 tests. 2,700 options, 114 wired.
  The schema loaded. Next: high finding 23, concurrent lifecycle
  operations cannot leave an enabled module whose requirement is off.
- **18 Dec 2026**, step 14 finding 21. An explicit off while a module is
  removed is the organisation's choice. The next addition does not turn
  that option or that module back on. 2,077 tests. 2,700 options, 114
  wired. The schema loaded. Next: high finding 22, restoration must be
  idempotent and report the options the database actually stored.
- **18 Dec 2026**, step 14 finding 20. The database checks an addition and
  a removal against the module catalogue. A missing dependency, a wrong
  input list and another module's option write nothing. 2,076 tests.
  2,700 options, 114 wired. The schema loaded. Next: high finding 21, an
  explicit off choice made during removal cannot be undone.
- **18 Dec 2026**, step 14 finding 19. Another module's profile cannot add
  this module, and a child profile keeps the parent's required input.
  2,075 tests. 2,699 options, 114 wired. The schema loaded. Next: high
  finding 20, SQL must not trust the caller's description of the module
  being added or removed.
- **18 Dec 2026**, step 14 finding 18. A missing action binding is a refusal
  before the journal and the publication. Two overlapping deliveries write
  neither an unknown effect nor a pending publication. 2,074 tests.
  2,699 options, 114 wired. The schema loaded. Next: high finding 19, a
  different module's profile cannot bypass required inputs.
- **18 Dec 2026**, step 14 finding 17. A reconciliation cannot write another
  account's result onto an effect, and it cannot change a finished effect.
  The publication and the run move with an unresolved effect, in one
  transaction. 2,073 tests. 2,699 options, 114 wired. The schema loaded.
  Next: high finding 18, a configuration failure is a refusal, not an
  unknown external outcome.
- **18 Dec 2026**, step 14 finding 16. Private text without consent follows
  the organisation's cap. A setting of 0 stores no text. A read and the
  job clear an expired row. Handling and refusal release it. A model
  failure keeps it for the retry. 2,069 tests. 2,699 options, 114 wired.
  The schema loaded. Next: high finding 17, reconciliation cannot
  overwrite the wrong effect.
- **18 Dec 2026**, step 14 finding 15. A committed cursor stores pending
  work with each interaction. A model failure does not skip the rest, and
  a replay hands the stored id. Two workers claim each row once. 2,063
  tests. 2,699 options, 112 wired. The schema loaded. Next: high finding
  16, temporary private content is cleared from the effective retention.
- **18 Dec 2026**, step 13 leftover. `profiles.load`, `profiles.validate`
  and `profiles.apply` are wired. `running_stub_problems` is empty, and a
  new running stub fails the gate. 2,061 tests. 2,698 options, 112 wired.
  The schema loaded. Next: high finding 15, a committed cursor cannot skip
  unfinished work.
- **18 Dec 2026**, step 14 finding 14. A private send agrees on the account,
  the person and the thread. Intake stores the thread. A closed reply
  window needs this account's approved template. 2,061 tests. The schema
  loaded. Next: high finding 15, a committed cursor cannot skip unfinished
  work.
- **18 Dec 2026**, step 14 send gate. Every send path re-checks the feature,
  the person's opt-out and restriction, and the adapter's floors inside
  `_deliver`, before the journal opens. A claim with no journal row does
  not send after an opt-out, a restriction, or a floor that now refuses,
  including the string `"false"`. The same claim sends once when the
  floors still grant. 2,058 tests. The schema loaded. Next: high finding
  14, a private send's person, account, interaction and thread agree.
- **18 Dec 2026**, step 14 finding 13. An approval writes one completion
  event in the same transaction that leaves pending. The desk and the
  intake loop resume that event. The waiting run is sent once. Rejection
  and expiry refuse the run and do not send. A superseded request does not
  send, and the replacement approval does. Two workers send once. 2,055
  tests. The schema loaded. Next: high finding 14, a private send's
  person, account, interaction and thread agree.
- **18 Dec 2026**, step 14 finding 12. A refused or unknown send after
  approval is not stored as a completed run. The answer slot of a refused
  send is released. An unknown send keeps the slot. The approval is marked
  sent only when the send is done. 2,053 tests. The schema loaded.
  Next: high finding 13, an approval resumes the waiting flow.
- **18 Dec 2026**, step 14 findings 10 and 11. The desk sends a draft only
  to a member who may decide that request. A press on a different link
  does not decide the card, and the issued channel stays. 2,052 tests.
  The schema loaded. Next: high finding 12, a refused or unknown send is
  not recorded as done.
- **18 Dec 2026**, step 14 finding 9. An approval policy is chosen for the
  account and the workspace. A higher-priority policy for another account
  does not apply. A named policy that does not cover the account is refused,
  and two equal policies are a conflict. 2,050 tests. The schema loaded.
  Next: high finding 10, the approval desk discloses a draft only to a
  member who may review that request.
- **18 Dec 2026**, step 14 action options. An option declares the action
  kind it governs. Notes are not read. The gate requires one option per
  kind, in the owning module. 2,049 tests. The schema loaded. Next: high
  finding 9, an approval policy is chosen for the account it belongs to.
- **18 Dec 2026**, step 14 finding 8. A one-time code is consumed by one
  conditional update. The sender and the direct chat are stored together.
  A second redemption cannot replace them. 2,044 tests. The schema loaded.
  Next: an action's option is declared data, and a registry gate requires
  exactly one option for each action kind.
- **18 Dec 2026**, step 14 opener race. Two approval requests for one
  binding cannot both be inserted. The second call returns the stored
  request. 2,043 tests. The schema loaded. Next: critical finding 8, a
  one-time code is consumed once, with the sender and the direct chat,
  in one locked transaction.
- **18 Dec 2026**, step 14 finding 7. An approval card is journaled under
  one request-and-link key. The stop switch is checked first. A timeout
  after the provider accepts does not send a second card. 2,042 tests.
  The schema loaded. Next: critical finding 8, a one-time code is consumed
  once, with the sender and the direct chat, in one locked transaction.
- **18 Dec 2026**, step 14 finding 4. A removed module, a disconnected
  account, a disabled connection and a reply option that is off do not
  run. 2,041 tests. The schema loaded. Next: critical finding 7, an
  approval card goes through the journal and the stop switch.
- **18 Dec 2026**, step 14 stale mark. A request must end before a delivery
  is stale. The pinned client and start both refuse a timeout that meets
  the 60 second mark. 2,036 tests. The schema loaded. Next: critical
  finding 4, a disabled or removed platform must not keep running.
- **18 Dec 2026**, step 14 finding 3. One delivery claims the answer slot
  and the journal before the network call. A stale in-flight row is
  reconciled and not sent. 2,032 tests. The schema loaded. Next: critical
  finding 4, a disabled or removed platform must not keep running.
- **18 Dec 2026**, step 14 finding 2. An approval of draft A does not send
  draft B. The approval is claimed before the network is called. 2,030
  tests. The schema loaded. Next: critical finding 3, one delivery must
  claim the answer slot and the journal before any external call.
- **18 Dec 2026**, step 14 finding 1. A flow runs its own action after
  every stored condition. A private interaction is not published. 2,029
  tests. The schema loaded. Next: critical finding 2, an approval must
  bind the draft it approved.
- **18 Dec 2026**, step 14 finding 5. A floor verdict grants only when
  `allowed is True` on a real `FloorVerdict`. The string `"false"` denies.
  2,025 tests. The schema loaded. Next: critical finding 1, a private or
  draft-only flow must not publish a public reply.
- **18 Dec 2026**, step 14 finding 6. Intake no longer erases an opt-out,
  a group or a restriction. The flow is not run for that person. 2,021 tests.
  The schema loaded. Next: critical finding 5, a malformed floor verdict.
- **18 Dec 2026**, step 14 record. The second outside review is
  `docs/reviews/2026-12-18-codex-second-review.md`, copied unchanged.
  No finding is settled. Next: critical finding 6, intake must not erase
  an opt-out.
- **18 Dec 2026**, step 13 return repair. A module `remove_module` turned
  off can come back, with the options that removal turned off. An option
  the organisation turned off stays off. `add_module` reads
  `kazsocial_tenant_settings_json` and does not take a settings map.
  `profiles.add_module` and `profiles.remove_module` are wired. 2,020 tests.
  2,698 options, 109 wired. The schema loaded. Next: the outside builder.
- **18 Dec 2026**, step 13 commit 1. `add_module` adds a platform to an
  organisation that already has a profile. Earlier choices stay. A second
  add of the same proposal writes nothing. `remove_module` turns the
  module off and keeps its floors. Reset stays the way to start over.
  2,016 tests. 2,698 options. No built-in option moved from stub to wired.
  The schema loaded. Next: the outside builder, using `add_module`.
- **18 Dec 2026**, step 12 commit 4, both guides. One reading for the four
  two-way instructions. `floors` returns `NetworkFloor` and `check` returns
  `FloorVerdict` in the prose. The English and Arabic files were compared
  paragraph by paragraph across the whole file. The settlement table lists
  every Codex finding and every STUCK item. 2,012 tests. 2,696 options.
  No built-in option moved from stub to wired. The schema loaded.
  Next: step 13, a third outside builder and a second outside review.
- **18 Dec 2026**, step 12 commit 3, the developer path. One secret path
  through `SecretStorePort.resolve`. Declared value types, including email,
  checked in Python and in SQL. A network profile sets the circuit and the
  approval. A second profile is refused. An empty profile is refused.
  The guide covers install, migrations, the profile, the check and a wheel.
  2,012 tests. 2,696 options. No built-in option moved from stub to wired.
  The schema loaded. Next: commit 4, both guides.
- **18 Dec 2026**, step 12 commit 2, the starters and `scripts/new_module.py`.
  `floors` returns `NetworkFloor`. The two starters do not share a prefix.
  The copy command refuses a broken name, prefix or title, and does not
  rewrite `place` inside a hyphenated token. 2,003 tests. 2,696 options.
  No built-in option moved from stub to wired. The schema loaded.
  Next: commit 3, the developer path.
- **18 Dec 2026**, step 12 commit 1 repair. The socket guard now refuses
  asyncio on the proactor and selector loops, name lookup before DNS, and
  httpx. Loopback stays open. 2,000 tests. 2,696 options. No built-in
  option moved from stub to wired. The schema loaded. Next: commit 2, the
  starters and `scripts/new_module.py`.
- **18 Dec 2026**, step 12 commit 1, the check. Closed answers for a missing
  feature, a container the check did not create is left alone, sockets off
  127.0.0.1 fail the run, a tombstone cannot take text back, and the channel
  check applies the staff rules. 1,990 tests. 2,696 options. No built-in
  option moved from stub to wired. The schema loaded. Next: commit 2, the
  starters and `scripts/new_module.py`.
- **17 Dec 2026**, step 11 review repairs. The check reaches a send that a
  `None` guard used to hide. `publish` and `send_message` raise before any
  request. `fetch_new`, `reply` and `send_card` are their own wired options,
  aimed at the simulator through `base_url`. A second signed Slack button
  press inside five minutes adds no decision and no execution.
  1,973 tests. 2,696 options. No built-in option moved from stub to wired.
  The schema loaded. Next: step 12.
- **17 Dec 2026**, step 11 complete. Bluesky polls and replies on
  127.0.0.1. Slack verifies the v0 signature and sends the card on
  127.0.0.1. One test installs both entry points and runs both paths
  beside X and Telegram. No core file changed. 1,971 tests. 2,696
  options. No built-in option moved from stub to wired. The schema
  loaded. Next: step 12, the open Codex findings and the STUCK lists.
- **17 Dec 2026**, step 11 repairs. The governor asks the account's own
  network when a registry is given. The link store takes the connection
  as an argument and keeps none in config. One desk serves any chat app
  from that registry. Flow binding imports the module's own package.
  The proof assertion names the runtime path, not all of `src/kazsocial`.
  1,970 tests. 2,696 options. No option moved from stub to wired. The
  schema loaded. `ChannelLinkStore.issue_code` gained a connection id.
  Next: the Bluesky and Slack proof.
- **17 Dec 2026**, step 11 runtime. The module `runtime` builds one adapter
  per installed network and channel. Intake polls or receives a webhook.
  Stream stays unwired. Flows dispatches from `ACTION_METHODS`. Unknown
  stays unknown until `journal_reconciliation`. The desk links through
  `ChannelLinkStore`. `channel.links.postgres` moved from stub to wired.
  One new table option, `channel.table.channel_link_attempts`. 1,966 tests.
  2,696 options. The schema loaded. Next: the Bluesky and Slack proof.
- **17 Dec 2026**, step 11 pure methods. `@pure` marks a method that only
  computes from its inputs. The check calls it with a fixture. An outward
  method raises `NotWired` and does not send first. A wired adapter is
  still checked. The starters do not run a demo at import. 1,963 tests.
  2,695 options. No option moved from stub to wired. Next: the runtime.
- **17 Dec 2026**, step 11 safety. The governor refuses a missing, unknown
  or duplicate floor verdict. The desk stores the connection's adapter id.
  SQL literals in Python and in non-network `.sql` files are scanned for a
  platform name. The network starter denies every floor and checks
  `Permit.allows`. The Codex review is in `docs/reviews/`. 1,962 tests.
  2,695 options. The schema loaded. Next: the pure boundary, then the
  runtime.
- **17 Dec 2026**, step 10 complete. Proof run 2 (`889ea48`, `9e270f3`)
  cut the gap list from 22 items to 18. `floors`, `check`, and
  `capabilities` return their types. The check reads `INTAKE`. The copy
  command issues a new private-kind uuid and the check refuses a collision.
  A monitored address is a tenant setting. A shipped profile turns on the
  module and the public actions that are not held. 1,958 tests. 2,695
  options. The schema loaded. Next: the owner's live run.
- **17 Dec 2026**, step 10 proof run 1, guide. Both guides answer the
  remaining gaps: one object cleared by `external_id`, private-kind uuids,
  a missing header against an empty secret, the effect journal and the
  permit, a missing answer, contract keys on the manifest, one `sdk_homes`
  instruction, polling and websockets, like and follow, `NetworkPort` and
  `OutboundRequest` locked by a test, no invented maximum, floors from the
  platform's own pages, and install with or without pip. The starters
  ignore `*.egg-info/`. 1,955 tests. 2,695 options. The schema loaded.
  Next: the owner's live run, or the next module step.
- **17 Dec 2026**, step 10 proof run 1, bugs. The deletion trigger clears
  on a kind-only update. The check proves that on `kazsocial-module-check`
  and the old function body fails the proof. `scripts/new_module.py`
  replaces every sample name and requires an Arabic title. Profiles are
  declarations in `profiles.py`, checked like the built-in loader. One id
  may sit in several registries; a public action is an action kind, and an
  interaction kind is not. The check prints the steps it finished.
  1,954 tests. 2,695 options. The schema loaded. Next: the guide
  answers for the other gaps in `examples/bluesky/STUCK.md`.
- **17 Dec 2026**, step 10 repair. The check, `scripts/new_module.py`, and
  `scripts/demo.py` write UTF-8 when the console is cp1252. The tests
  force that encoding on the child. The check's database image is
  `pgvector/pgvector:pg18`. The guides say how to install KazSocial from a
  checkout, including a uv environment. 1,947 tests. 2,695 options. The
  schema loaded. Next: the proof.
- **17 Dec 2026**, step 10 part 2. The developer guide in English and
  Arabic. Runnable examples are copied from the starters and executed.
  Catalogue copy in lower modules no longer names a platform.
  `KEPT_UNTIL` is empty. 1,947 tests. 2,695 options. Next: the proof, a
  fresh builder using only the guide.
- **17 Dec 2026**, step 10 part 1. Starters for a network module and a
  staff-channel module, `scripts/new_module.py`, and
  `python -m kazsocial.testing`. A copied package installs and the check
  reports no problems. 1,946 tests. 2,695 options. The schema loaded
  with the suite. Next: the developer guide.
- **17 Dec 2026**, step 9 complete on the simulator. An empty webhook
  secret refuses every update, on Telegram and on every other webhook
  and signature check. A connection without one stays disabled. 1,943
  tests. 2,695 options. The schema loaded. Next: the owner's live run,
  or step 10.
- **17 Dec 2026**, step 9, one HTTP client. Telegram and Ollama call
  `HttpClientPort`. httpx 0.29.0 (BSD-3-Clause) is pinned in
  `kazsocial.modules.security.adapters`. `check_address` allows Ollama's
  private addresses only when `allow_private` is set, and refuses public
  ones. The bot token is in the path, as the Bot API documented on 17 Dec
  2026, and it is masked. 1,942 tests. 2,695 options. The schema loaded.
  Next: an empty webhook secret must refuse.
- **17 Dec 2026**, step 9 complete on the simulator. `python scripts/demo.py`
  runs the Personal path, prints each step in English and Arabic, and
  removes its container. The contracts the path ran through may be frozen;
  a live X account, XDK, and the unwired ports stay unproven. 1,936 tests.
  2,695 options. The schema loaded. Next: the owner's live run, or step 10.
- **17 Dec 2026**, step 9, Company approvals in Telegram. A linked member
  approves a card on a simulated bot. The tally approves the request, the
  permit uses `kazsocial_request_permits`, and the reply is sent once. An
  unlinked user, a member without the right, a forged webhook, an expired
  card, a superseded draft and a single approval of a two-person request
  do not post. The bot token stays in the vault. 1,935 tests. 2,695 options.
  The schema loaded. Next: the one command.
- **17 Dec 2026**, step 9, the governor fails closed. A missing database, a
  missing profile setting, a read error and an unknown circuit mode each
  refuse with their own reason. Public actions come from the registry.
  Allowlist and the Government default are proved with rows. The post quota
  is an X floor. 1,933 tests. 2,695 options. The schema loaded. Next:
  Company approvals in Telegram.
- **17 Dec 2026**, step 9, the Personal path on the simulator. A made-up
  organisation polls a summon and a mention once, drafts through the data
  fence and a loopback model, and publishes with a permit. The negatives
  refuse at the governor or the effect journal. 1,922 tests. 2,695 options.
  The schema loaded. Next: Company approvals in Telegram.
- **17 Dec 2026**, step 9, the database driver. psycopg 3.3.10 (LGPL-3.0-only)
  replaces the psql child. The connection is a vault reference. A failing
  migration rolls back, records nothing and frees the lock. The application
  role sees only its organisation. 1,935 tests. 2,695 options. Next: the
  Personal path on the simulator.
- **17 Dec 2026**, step 9, start. Registries, migrations and the rules run
  in one start, and a stale or failed step refuses to serve. 1,930 tests.
  2,695 options. The schema loaded. Wired: `storage.migrations.postgres`,
  `storage.migrations.runner`, `profiles.rules.install`. Next: the Personal
  path on the simulator.
- **17 Dec 2026**, step 8, the leftovers. Event types are a registry.
  X-only events, the Community Notes flag and the plugin installation
  record live in their modules. Shared names are neutral. `kazsocial.authz`
  is gone from `SUPPORT`. 1,924 tests. 2,695 options. The schema loaded.
  Nothing wired. The doc rewrite is next.
- **17 Dec 2026**, step 8, docs/06 rewritten for the modules. The data
  model table and the event list stay, because the schema and catalogue
  tests read them. 1,924 tests. 2,695 options. The schema loaded.
- **17 Dec 2026**, step 8, docs/07 and AGENTS.md rewritten for the modules.
  `tests/test_doc_paths.py` fails when a path or a `kazsocial` module they
  name is gone. 1,925 tests. 2,695 options. The schema loaded.
- **17 Dec 2026**, step 8 complete. docs/06, docs/07 and AGENTS.md match
  the modules. Next, after its own GO: step 9, `profiles.rules.install`
  after `MigrationRunner.upgrade`. 1,925 tests. 2,695 options.
- **17 Dec 2026**, step 7, truncate is refused. Row triggers do not see
  TRUNCATE, so each rule table and `conv_private_kinds` has a statement
  trigger. The install check also compares the stored digest with the live
  rows, and it is not cached. 1,921 tests. 2,695 options.
- **17 Dec 2026**, step 7, the rules fail closed. One row records the
  install. A missing row or a direct change refuses the write, in English
  and Arabic. An option is not treated as allowed, an action is not treated
  as private, and private text is not given a cap. A stale module list
  refuses apply. The start-up call is the first task of step 9. 1,918 tests.
  2,695 options.
- **17 Dec 2026**, step 7 complete after the second repair. Applying again
  is refused unless the caller resets, and the reset keeps the previous
  choices. A provider declares `local`. Government requires the residency
  region. A public action is not auto-approved while approval is required.
  The one-account claim is removed. 1,916 tests. 2,693 options. Next,
  after a separate GO: step 8.
- **17 Dec 2026**, step 7 repair, the rules hold after install. Floors are
  not rows. A held option, a required module and a setting beyond its floor
  are refused in the database and in the service. The installer fills the
  lock tables from the registries. 1,912 tests. 2,691 options. Next: applying
  again, local models, the residency input, public-action auto-approval,
  and the one-account claim.
- **17 Dec 2026**, step 7 complete. Each profile applies on the test
  database as the set the test lists. An outside module ships a fifth
  profile through `kazsocial.modules`. 1,908 tests. 2,688 options. Next,
  after a separate GO: step 8.
- **17 Dec 2026**, step 7, the four profiles. Personal, Company / Small
  business, Corporate and Government. Floors stay on. The options that
  wait for X stay off. An outside model stays off. Instagram, WhatsApp
  and Messenger stay off. 1,905 tests. 2,688 options. Next: apply each
  profile on the test database.
- **17 Dec 2026**, step 7, what a profile is. The loader and the validator
  are `kazsocial.modules.profiles`. A missing module, an unknown id, a floor
  turned off, a setting beyond its floor, an option waiting on X, an
  outside model and a broken extends chain are each refused, and a refusal
  writes nothing. 1,904 tests. 2,688 options. Next: the four profiles.
- **17 Dec 2026**, step 7, the approval tally. A request is approved only by
  its decisions. A direct update to `approved` or to the count fails.
  `required_approvals` 0 is a policy auto-approval recorded on the request,
  and it does not waive a floor. 1,892 tests. 2,682 options. Next: what a
  profile is.
- **17 Dec 2026**, step 6b complete after the second review. An outside network
  and channel load through `discover` on the test database. The sample
  references `tenants` and `conv_accounts`. Its deletion trigger runs, and
  row security hides the row from another tenant. 1,891 tests. 2,682 options.
  Next: step 7, the profiles.
- **17 Dec 2026**, step 6b repair, Instagram actions. Publish, reply and delete
  go through `NetworkPort` with typed extras. Hide, the publishing limit and
  insights are `InstagramPort`. A module-level stub must be async. 1,890 tests.
  2,682 options. The outside database sample remains.
- **17 Dec 2026**, step 6b repair, a second deletion. Setting only `kind` to
  `deleted` clears every module's copy, including a person tombstone. The
  conformance check refuses a trigger that listens for `lifted_at` alone.
  1,888 tests. 2,681 options. Instagram actions and the outside database
  sample remain.
- **17 Dec 2026**, step 6b repair, approvals. A lender must hold the role.
  A changed subject supersedes the request. Every decision takes that rule,
  and a decision does not change. `Governor.permit` checks
  `kazsocial_request_permits`. 1,887 tests. 2,681 options. Lifting, Instagram
  actions and the outside database sample remain.
- **17 Dec 2026**, step 6b complete after the review repairs. An outside module
  passes `kazsocial.testing` through the `kazsocial.modules` entry-point path.
  Each claimed check has a negative. `moderation` names `external_user_id`.
  1,886 tests. 2,681 options. Next: step 7, the profiles.
- **17 Dec 2026**, step 6b repair, floors. Instagram can publish. The missing
  feed on Messenger and WhatsApp is a capability. The WhatsApp Business
  Messaging Policy was opened. 1,884 tests. 2,681 options.
- **17 Dec 2026**, step 6b repair, lifts and the reply window. Deleted content
  stays deleted. A lift is not in the future. A private send is true or false,
  and an unknown window refuses. `none` and `timed` are different. A template
  must match its account and network. 1,882 tests. 2,661 options.
- **17 Dec 2026**, step 6b repair, approval cards. An expired card, a scoped
  role, an inactive member, a mismatched draft, a closed or expired request,
  a rewritten or deleted decision, and a second link of the same member are
  refused. A card of any subject writes `approval_decisions` in the same
  statement. 1,881 tests. 2,661 options. Lift, floors and conformance remain.
- **17 Dec 2026**, step 6b complete. `kazsocial.testing.network` and
  `kazsocial.testing.channel` check a module. Removing one network leaves the
  rest loading. Removing channels also removes networks.x, which requires
  it. The step 6b X names in tools and security are neutral words.
  1,880 tests. 2,661 options. Next: step 7, the profiles.
- **17 Dec 2026**, step 6b, three networks. Instagram, WhatsApp and
  Messenger are modules beside `networks.x`. A reply window and an approved
  message template are shared. 1,873 tests. 2,661 options. Nothing is wired.
  Next: the conformance proof.
- **17 Dec 2026**, step 6b, channels. Staff chat is `kazsocial.modules.channels`.
  Telegram, Discord, Slack, Teams, WhatsApp for staff, email and web push
  each have a folder. They are not nested modules: a module cannot lie
  inside a module. An approval card is accepted once, by the linked member
  who may approve, for the draft version shown. Next: Instagram, WhatsApp
  and Messenger.
- **17 Dec 2026**, step 6b, a deletion can be lifted. `conv_network_deletions`
  stays. `lifted_at` is set when the network makes a person or content
  available again. Deleted content cannot be lifted. A deleted person can,
  when the account is reactivated. Old text stays empty. Text from after
  the lift may be stored. Consent recorded before the lift does not
  authorise private text or an account watch. Clearing `lifted_at` hides
  it again. Next: the channels module.
- **17 Dec 2026**, step 6a complete. `require` uses the registries of the
  installed and enabled modules, including a `kazsocial.modules` entry point.
  The four shared tools are `tool.read`, `tool.person`, `tool.draft_reply`
  and `tool.search_posts`. Each implements `ToolPort`. A draft from a link
  returns `DraftId`. 1,848 tests. 2,625 options. Step 6b still needs its own GO.
- **17 Dec 2026**, step 6a, deletions without upward calls. The tombstone
  is `conv_network_deletions`. conversations, memory, flows and networks.x
  each trigger on it. No function in conversations names another module.
  The 24-hour job reads that table for every network. A person deletion
  clears text, memory, watches, the handle and the name, and keeps the
  external id. A new gate checks that SQL stays inside `requires`.
  1,847 tests. 2,625 options. Step 6a is not complete: registries still
  see only the built-in modules. Next: installed registries and the shared tools.
- **17 Dec 2026**, step 6a complete. A network deletion is one event with
  no content. The 24-hour job is `x.workflow.compliance.deadline`.
  1,844 tests. 2,624 options. Step 6b still needs its own GO.
- **17 Dec 2026**, step 6a, tools and action kinds. `tool.x.*` moved.
  `ActionType` is `ACTION_KINDS`. The check is `registry.require`.
  Shared closed lists no longer use an X word. 1,842 tests. 2,622 options.
  Next: the deletion event.
- **17 Dec 2026**, step 6a, private-text and watch repair. Release clears
  private rows only. A thread with interactions cannot change visibility.
  A digest change stops an account watch at commit, so key rotation in one
  transaction keeps it. Fold drops format characters, including U+200C.
  1,832 tests. 2,624 options. Next: the tools and `ActionType`.
- **17 Dec 2026**, step 6a, the remaining `x_` tables. `x_list_members` and
  `x_follow_snapshots` are gone. An account watch is active only with
  `account_watch` consent. A query that names another person is refused.
  `x_user_metrics` holds only the connected account. Every `x_` record
  matches its table. Mismatch count 0. 1,827 tests. 2,624 options.
  Nothing else is wired. Next: the tools, the foreign keys, `ActionType`,
  then the deletion event. Step 6b still needs its own GO.
- **17 Dec 2026**, step 6a, private-text repair. The expiry cap counts from
  the earlier of `received_at` and `now()`, and `received_at` cannot be in
  the future. A private kind requires private visibility. A withdrawal
  clears every text that cites it. A handled reply releases one interaction
  unless consent is valid. 1,816 tests. Nothing else is wired. Next: the
  remaining `x_` tables.
- **17 Dec 2026**, step 6a, direct messages and X Chat. The four tables are
  gone. A conversation is `conv_threads`. Inbound text is an interaction
  under consent or a 30-day expiry. Outbound text is the organisation's
  draft. `x_chat_state` keeps `encrypted`. Mismatch count 22. Nothing wired.
  Next: the remaining `x_` tables, the tools, the foreign keys and
  `ActionType`, then the deletion event.
- **17 Dec 2026**, step 6a, signatures of the moved methods. A stub's
  signature is the product. Agent drafts take a brief and return draft ids
  or versions. A reply or a quote that sends names the draft and returns
  `EffectResult`. Submit returns the approval request id. 1,788 tests.
  Nothing wired. Next: direct messages and X Chat.
- **17 Dec 2026**, step 6a, drafts and publications. `x_drafts`,
  `x_draft_versions` and `x_publications` are the `conv_` tables. Reply and
  quote targets that are not interactions are keys of `XDraftExtra`.
  `agent_runs.draft_id` is set null when the draft is deleted. Threads,
  media and polls point at the conversations tables and their records match.
  Mismatch count 26. 1,787 tests. Nothing wired. Next: messages.
- **17 Dec 2026**, step 6a, repair of posts and the inbox. The inbox service
  and the `inbox` and `mentions` resources are in conversations. A reply
  that sends, and a quote that sends, are `flows.reply_now` and
  `flows.quote_now`. `x_posts` is unique per account and goes with that
  account. 1,786 tests. 2,624 options. Nothing wired. Next: drafts.
- **17 Dec 2026**, step 6a, posts, mentions and the inbox. `conv_intake_cursors`
  is one row per account and stream. The cursor moves only with the
  interactions that read covered. `x_mentions` and `x_inbox_items` are gone.
  `x_posts` keeps a quote or a thread post, without the author index.
  `XPostRecord` matches it. `save_post` is the only writer, and a stored
  quote that arrives as an interaction loses its `x_posts` row.
  `x_drafts.mention_id` points at `conv_interactions`. Mismatch count 33.
  1,782 tests. 2,610 options. Nothing wired. Next: drafts.
- **17 Dec 2026**, step 6a, account repair. `x_account_details.network` is only
  `x.network` and must be the account's network. Every other `x_account_id`
  points at `x_account_details`. The label is `unknown` until checked, and
  `x.floor.automated_label` passes only on `present`. `XAccountRecord`
  matches the table. Mismatch count 36, down from 37. 1,780 tests.
  Nothing wired. Next: posts, mentions and the inbox.
- **16 Dec 2026**, step 6a, accounts. `x_accounts` is replaced by
  `x_account_details`, keyed by `conv_accounts`. Handle, name, workspace,
  shared status and `connected_at` are not stored twice. `profile_image_url`
  is gone. Token failure, suspension and a lock are `x_status`. Every
  `x_account_id` points at `conv_accounts`. Option `x.account.table.accounts`
  now anchors `table:x_account_details`. 1,776 tests. Nothing wired.
  Next: posts, mentions and the inbox.
- **16 Dec 2026**, step 6a, the plan corrected again. No `x_posts.draft_id`.
  Reply and quote post ids that are not interactions stay in
  `conv_draft_versions.extras`. Private text needs valid consent or an
  expiry, and a conversations job clears the expiry. Consent must be
  granted, not withdrawn, for that purpose and that person. Withdrawing it
  clears the text and stops the watch. `x_follow_snapshots` is removed.
  Live reads of list members and Space hosts, and one post by its link, stay
  declared and off in every profile. 1,775 tests. Catalogue unchanged.
  Nothing wired. Next: merge accounts.
- **16 Dec 2026**, step 6a, the plan corrected. Point F as accepted: an
  account watch needs the person and a consent record, and it never replies
  on its own. Competitor and list watches go. Follower rows keep only the
  connected account's total. Likes keep only the account's own. List members
  and Space hosts are not stored. Private text needs `consent_records`, and
  outbound messages are publications. `x.floor.no_sensitive_event` is
  registered. 1,775 tests. Catalogue unchanged. Nothing wired. Next: merge
  accounts.
- **16 Dec 2026**, step 6a, one account. A reply run, its interaction and its
  slot name one account. Postgres rejects a foreign slot, a foreign
  interaction and an account change under a run. Retention still removes the
  run and keeps the slot. Forgetting the slot still removes the run. Release
  of a refused run still keeps the run. 1,775 tests. Catalogue unchanged.
  Nothing wired. Next: correct the X table plan before the merge.
- **16 Dec 2026**, step 6a, the table plan. docs/08 lists all 37 `x_` tables:
  keep, replace or remove, with the reason. Point F removes follower
  lists and list members, and limits monitors, matches, likes and user
  metrics. The merge has not started. 1,774 tests. Catalogue unchanged.
- **16 Dec 2026**, step 6a, answer-slot repairs. Forgetting a slot deletes its
  reply run, in either order. `answer_id` is unique and a reply names an
  interaction. Release refuses a done or unknown run and keeps a refused run.
  Floor ids cover every outward X rule, including follows, lists and the
  automated label. The option-prefix check names `x.network` and `x.quota_used`.
  Next: the table-by-table plan is written. The merge has not started.
- **16 Dec 2026**, step 6a, the network. `XNetwork` implements `NetworkPort`
  and is unwired. `x.network`, `x.summon`, the five floors and `x.quota_used`
  are registered. A permit names `x.network`, not a bare `x`. 1,772 tests.
  Next: one copy of the shared tables.
- **16 Dec 2026**, step 6a, the answer slot. A reply claims `flow_answers` in
  the same transaction as the run. Refused and failed release it. Unknown
  keeps it. The database rejects a reply with no slot. After the interaction
  is deleted, the same post cannot be answered again. Nothing wired.
  Next: `NetworkPort` for X.
- **16 Dec 2026**, step 6a, the move. X is `kazsocial.modules.networks.x`.
  `client_v2` is removed. XDK is the only client, behind `XApiPort`, unwired.
  1,769 tests. 2,619 options. The `x_*` records are not reconciled yet.
  Next: one copy of accounts, people, interactions, drafts, publications
  and the inbox.
- **16 Dec 2026**, step 6a, the terms. Read the Developer Guidelines, the
  restricted use cases, the Developer Policy and the Developer Agreement on
  docs.x.com. The agreement still says 27 April 2026. Likes stay
  user-initiated, posts are not shown in an iframe, a location stays with its
  post, and sign-in never takes an X password. Nothing wired. Next: move X.
- **16 Dec 2026**, step 6a, before the move. An active policy flow keeps
  approval `policy` and requires a policy. An active flow's scope and its id
  agree. Deleting a workspace stops the flow. `flow_answers` survives
  retention of the interaction. The time window has an IANA time zone. The
  schema test refuses a database whose name does not contain `test`.
  1,771 tests. Nothing wired. Next: read the current X terms, then move X.
- **16 Dec 2026**, repair C. `agent_runs.trigger` and `analytics_rollups.metric` are
  open. A trigger is checked against the flow-trigger registry. Shared metric
  ids are `analytics.likes` and the same ids in `METRICS`. `x.quota_used` can
  be stored without an analytics change. Nothing wired. Repair stops here.
- **16 Dec 2026**, repair B. Deleting a person, circuit or approval policy archives the
  flow instead of opening it to anyone. Forgetting the person still deletes
  the row. Only a reply takes the one-answer slot, and that run keeps its
  action id after the flow is deleted. A policy flow requires a policy.
  A flow has a time-of-day condition. Nothing wired.
- **16 Dec 2026**, repair A. The migrations apply on Postgres with pgvector.
  A gate refuses a legacy reference to a table of layer 3 or above. The X
  draft keys to personas and agent_runs are a step 6 debt. Nothing wired.
- **16 Dec 2026**, evals. Moved into `kazsocial.modules.evals`. Step 5 is complete.
  Nothing is wired. Stopped. Next, only after a separate GO: step 6.
- **16 Dec 2026**, analytics. Moved into `kazsocial.modules.analytics`. Account ids
  are connected accounts. Shared metrics are registered. `x_quota_used` waits
  for step 6. Records for the four tables are declared. Nothing wired. Next: evals.
- **16 Dec 2026**, flows. New module `kazsocial.modules.flows`: contract, tables,
  registries, stub loop. One answer per interaction is a unique index.
  `RunTrigger` is now registered trigger ids. The agent does not import flows.
  Nothing wired. Next: move analytics.
- **16 Dec 2026**, step 5 preparation. Moved `ExportFormat` into memory, added the
  `METRICS` registry, and made scheduling require the governor. Recorded the
  dotted network-id format and that `NetworkPort` is implemented in a network
  module's `adapters/`. Nothing wired. Next: the `flows` module.
- **11 Dec 2026**, steps 1 to 4. Step 1 built the kernel and gates. Step 2
  built `conversations`. Step 3 built layers 1 and 2. Step 4 built layer 4,
  including `governor`'s decision contract. Stopped at the end of layer 4,
  as the owner asked. Next: step 5 (`flows`, `analytics`, `evals`).
