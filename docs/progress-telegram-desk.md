# Telegram as a staff channel (branch `telegram-desk`)

25 Dec 2026. **No test was run.** Only `pytest --collect-only`, `py_compile`,
one import and `gen_catalog.py --check`. Everything below was checked by
reading.

## Built

Every method of `ChannelPort` in
[the adapter](../src/kazsocial/modules/channels/telegram/adapters/telegram.py).
Tests: `tests/test_telegram_desk.py`. `tests/test_empty_to_reply.py` expected
`connect` to be `NotWired`; it now expects a connection that works.

## What holds

- The webhook secret is compared in constant time, before parsing.
- The bot token is checked to be path-safe, and no error or log carries it. A
  fault raised by the HTTP client itself is replaced, since it may name the URL.
- A button carries only a reference (1 to 64 of `A-Za-z0-9_.:-`). A URL button
  is refused.
- No `parse_mode` is ever set, so no text is read as markup. `HTML` and
  `MARKDOWN` messages are refused.
- Text is split at 4096 UTF-16 units. The buttons go on the last message, and
  the sent id is all the ids joined by commas. Replacing or deleting a card
  treats every one of them, so no part keeps removed words.
- Arabic lines start with a right-to-left mark.
- A send is made once. When a later part fails, the whole send is unknown.
- An update delivered twice acts once: the desk's stores decide a card once and
  spend a link code once. `update_id` itself is not stored.

## Telegram's pages, read 25 Dec 2026

| Page | Rule | What it means here |
|---|---|---|
| https://core.telegram.org/bots/api (Bot API 10.5, 22 Nov 2026) | `secret_token` is 1-256 of `A-Za-z0-9_-`, sent in a header | `connect` checks it |
| same | message text 1-4096 characters; `callback_data` 1-64 bytes; callback answer 0-200 | split, reference rule, cut |
| same | caption 0-1024; upload 50 MB; `getFile` 20 MB | `send_file`, `download_file` |
| same | commands: 1-32 of `a-z0-9_`, description 1-256, at most 100 | `register_commands` |
| same | a topic name is 1-128; a message can be deleted for 48 hours | `start_thread`; a later delete is refused |
| https://core.telegram.org/bots/faq | about 1 message a second in a chat, 20 a minute in a group; files 20 MB down, 50 MB up | 429 is a refusal; no rate is invented |
| https://telegram.org/tos/bot-developers §4 | a privacy policy the user can reach; keep only needed data | the organisation publishes it, by BotFather |
| same §4.2 | delete user data when asked or no longer needed | erasing and card clean-up in the core |
| same §4.3 | no scraping; no datasets or AI training from Telegram data | chat text is not kept or trained on |
| same §4.4 | encrypt data at rest, key kept apart | a duty of the install |
| same §4.5 | keep the token secret | vault only, masked |
| same §5.2 | no unsolicited messages; do not get around rate limits | cards go only to a member who linked first |

## Still open

- The desk has approve and reject only. **Editing a draft from a chat** needs
  the desk (`channels/services`), which this task did not touch.
- `start_receiving` is refused: no long polling, since nothing takes polled
  updates. `delivery_status` always says unknown: the Bot API cannot tell.
- `send_file` needs `objects` (an `ObjectStorePort`) in the adapter's
  configuration. `build_runtime` does not give one, so it refuses today.
- Voice notes and files are not parsed into `IncomingMessage`.
- A long card sent in part (a later part refused or lost) is recorded as
  unknown with no id, so the parts that arrived cannot be cleared by the
  product. A person deletes them in Telegram.
- `ChannelService.connect` is still a stub, so nothing calls `connect` yet.
- No call was made to Telegram.

## The operator's brief (points 1 to 12)

Not run: no test, no container, no database and no platform. `tests/test_operator.py`
collects only. The gate functions that only read the source were called and found nothing;
`stub_problems` and the database gates were not.

### What was built

- `notify.events`: an event whose notice fails five times is set aside, logged by id and type.
  A late event with a lower number is found: the bookmark keeps a floor and the numbers seen,
  and the floor passes a number only once it is an hour old.
- `objects.local`: every method, one folder per organisation, names from a digest of the key.
- The model policy is read from the organisation's options and residency region. With no profile,
  or residency enforced and no region, only local models are asked.
- `config/deployment.py`: `check`, `migrate`, `first-org`, `set-password`, `add-secret`,
  `add-model`, `add-bot`, `add-account`, `worker`, `api`, `all`, and the console script
  `kazsocial-deployment`. No secret is taken as an argument.
- Privacy (points 10 and 12): consent, data requests, retention and forgetting are composed over
  seven erasers; the start refuses when a wired eraser is left out. Before the agent sees a private
  message its consent answer and data request are read (`Host.before_agent`). Web approvals wake
  the worker; the stop switch is its service; X accounts only with a client factory.
- Composed: the web API, knowledge with PDF and Word, the content checks, the organisation's
  voice and the audit with a daily chain check, X's parts, and X's app deliveries on the
  `hooks/x/{key}` route (`Deps.app_events`, `Host.take_delivered`).
- The challenge's headers reach `accept_challenge` through `kernel.webhooks.challenge_headers()`.
- `add-account` turns the platform's module on, connects the account and opens its webhook
  address. No profile turns a messaging platform on.
- `requirements.lock` compiled with the `x`, `serve` and `documents` extras. `tzdata` is now a
  dependency everywhere, so that the lock holds it.
- Compose (an `operator` service and a configuration folder), the Windows files, the Dockerfile's
  note, and `docs/11-first-start.md` with its Arabic twin.

Tests changed because behaviour changed: `test_round6_deploy.py` no longer expects `api`, `worker`
and `all` to refuse; `test_platform_catalogues.py` lists `objects.local`; the fake models answer
the content checks, and `_Rules` answers the three new questions.

### Still open

- Point 13 is not built: the rule-writing services (approval policy, timing, engagement,
  escalation, crisis), their notices to members, and their reads in `test_could_not_tell.py`.
  The governor already gets `publish=` and the flows `triage=` (point 8).
- Of `progress-x-signin.md`'s "composition" lines, `TenantService` for the API, `SettingsService`
  and `AccountConnectService` are not built.
- A message handed over twice (a run that failed and is tried again) records its consent answer
  and its data request again. A request is not yet matched with an earlier open one.
- The consent question is added to the reply to a person's first private message, not sent as a
  message of its own: one message has one reply. A reply that would pass 1000 characters goes
  without it, and then the person is not asked.
- A yes or no counts only when a sent reply to that person carried the question, looked for in the
  account's last 100 messages of that kind.
- `scripts` outside the tests: the structure rules (`work/rules.py`) still name lines in channels,
  governor, identity, jobs, conversations and tenancy. None is in this task's files.
- X stays off: no `xdk_client` factory is in the tree.
- No web page serves `/reset-password` or `/connected`; the operator pastes the link or address.
- No malware scanner in the file means no upload. The link and bot checks are stubs, so they ask
  a person.
- The behaviour and audit services are composed on `Runtime`; the web API does not serve them.
- `scheduler` and `dispatcher` are not wired; compose keeps them in the profile `not-wired`.
- `deploy/helm` and `deploy/systemd` were not changed for the configuration file.
- The image was not built, and the entry points need the package installed anew.

## operator-2 (25 December 2026)

Built: the rule services composed and their notices (approval asked, escalation, crisis);
SettingsService, AccountConnectService and TenantService for the API; `purge-organisation` and
`restore-forgets`; the consent question found by person and recorded once per message; the agent,
X, inbox, logs, health, watch and numbers composed; the operator's commands in
`composition/commands.py`; link checks composed; `add-model` and the web share
`ModelAdminService`; a connected account gets a flow whose private replies wait for a person;
the first-start guide, systemd and helm read the settings file; `tests/test_whole_path.py`.

No test was run, no database was loaded and no platform was called.

Open:

- `governor.tool_policies.postgres` is a stub, so the agent is offered no tool and marks every
  draft: each reply waits for a person. The read and the profile's three rows are needed.
- Language detectors are stubs, so a message whose language is not named marks the draft.
- `tests/test_could_not_tell.py` may not list the agent's new reads.
- `account_connect`, `inbox`, `metrics`, `model_admin` and `knowledge_admin` have no web routes.
- `add-account` does not connect X; it is connected through the web API.

## operator-7 (25 December 2026)

Built: parts that are off say why in both languages; a setting of the wrong kind is named; a
start on a missing, older or newer database is refused; SIGTERM waits for the send in hand;
agent-core's tool policy store, memory consent and language detector are composed.

The six cases of `tests/test_whole_path.py` were read through approval, sending, the stop switch,
erasure and the unknown outcome; no fault was found there. Intake and the publication's own
statements rest on the older tests. No test was run.

Then composed: the draft service's flows, the web's remaining parts, the lent parts and host for
outside modules' jobs, the full webhook address, and the link check's database. No test was added.

Then:
- One webhook address for every platform, `/v1/hooks/networks/{key}`; `hooks/x/{key}` is gone, so an
  address registered at a platform before this must be registered again.
- Each log line's organisation and trace are bound where work starts (`kernel.context.bind_log`): web
  requests, webhooks, the worker's organisations, polls and periodic jobs.
- Tests for the composed connections (written, not run).
- The composition is split: `needs`, `lending`, `switches`, `privacy`, `database_role`, `desks`, `parts`;
  `Runtime` and `build_runtime` stay in `__init__`.

Point 4, read through: a stopped platform logs "A poll of account ... failed" with the error's type and
waits longer each time, keeping the cursor; a send that did not leave is refused with its reason and one
with no answer is unknown and asked about later, never sent again. Two workers share the work by leases
on polls and jobs and one claim per effect. After a restart, the leases lapse and a send left running is
reconciled, not repeated. Drafting never leaves an agent run waiting, so a restart loses no message: its claim lapses and it is
drafted again. No fault was found by reading.


## X connected and the operator's guide (25 December 2026)

Built: X's client, limiter, sign-in, activity and revoke are composed; approvals and drafts count words
in each network's units; `add-x-app` records X's app (`x.account.app.own` is wired); sign-in asks for
the rights to reply; `add-account --network x` makes the signed-in account's first rules; each webhook
delivery has its own trace; `upgrade.sh` starts only the worker and the web service; the first-start
guides run to backup, update and trouble. Tests were written and not run. Nothing was installed.

Open: the web has no page or route to make a flow; a reply a member writes needs a second member to
approve it; no approval can open without a chat-app desk; an agent run cut off by a restart stays
"running" in the run records; a message that stops the process each time is tried without end.

## Six breaks on the way to the first reply (25 December 2026)

Built, each with its tests first. No test was run.

- Connecting an account, from the command, the web or X's sign-in, makes the flows
  that wait for a person, once (`composition/first_flows.py`). A flow is for a
  network and a kind of message, so it names a policy for every account of it.
- An approval opens without a chat app. The web queue holds it; a chat desk adds cards.
- Where one member alone may approve, they approve their own words on the web, after a
  second confirmation over the exact words (governor `0043_own_words.sql`; audit action
  `approval.approve_own_words`). No profile floor forbids this. A policy with a second
  approver still refuses it.
- A message whose holder ended the process three times goes to a person (conversations
  `0071_cut_off.sql`). A run left open ten minutes is closed: `failed`, error `interrupted`.
- The X app can be registered on the accounts page (`POST /v1/x-apps`).
- The first-start guide says to press Start.

What holds:

- A policy added later for one account or workspace does not change a first flow: the
  flow names the organisation-wide policy it found when the account connected.
- Instagram comments get no first flow; the command made none either.
- Self-approval is offered on the web only, not on a chat card.
- `tests/test_runtime_composition.py` now expects the fourth clearing.

Still open:

- By web alone only X can be connected. Turning on the Instagram, Messenger or WhatsApp
  module and storing their install secrets have no web page or route.
- The first organisation is made by command (`first-org`).
