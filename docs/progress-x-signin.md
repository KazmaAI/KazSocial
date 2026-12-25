# x-signin: signing in with X

Nothing here has been run: no tests, no database, no call to X. The tests in
`tests/test_x_signin.py` collect (28) and `tests/test_x_activity.py` (22); their
databases are stand-ins, so the SQL
was checked by reading it against the migrations. `round9` is merged in.

## Built

- `x.auth.oauth2_pkce` (wired): authorize, callback, exchange, refresh, revoke,
  the request header and the identity check. The OAuth 1.0a and app-only methods
  of that class raise `NotWired`.
- `x.auth.app_bearer` (wired): fetch, keep, invalidate and the request header.
- `x.account.records.postgres` (wired): every method of `XAccountRecordsPort`.
  The sign-in adapters write the `x_*` tables only through it.
- `x.api.webhooks.account_activity` (wired): the CRC answer, the signature
  check, parsing, `receive_delivery`, registering, listing, checking and
  deleting a webhook, and listing, creating and deleting X Activity
  subscriptions. Account Activity subscriptions, replay and changing a
  subscription are stubs, one option each.
- Capability options now wired: `x.auth.callback`, `x.auth.revoke`,
  `x.api.webhooks.crc`, `x.api.webhooks.signature`.
- `tests/test_platform_catalogues.py`: the four adapters are added to the list
  of wired ones.

## Receiving (X Activity)

- `receive_delivery(app_id, headers, body)` refuses what X did not sign, closes
  revoked accounts, and returns intake items: `conversations.mention`,
  `conversations.public_reply`, `conversations.private_message` (answered to the
  sender) and `x.post_deleted` (`EVENT_EFFECTS` in the adapter: deletes).
- Counted once: items carry the post's or message's own id, which intake stores
  once, and repeats in one delivery are dropped. `save_activity_event` keeps one
  row per account, kind and thing.
- Revoked access (decision 14): tokens revoked, subscription rows removed,
  `require_sign_in(..., withdrawn=True)`, then disconnected. Only an account of
  the app that signed; a revocation older than the sign-in is ignored.
- Subscriptions: only `post.mention.create`, `post.reply.create`, `post.delete`
  and `dm.received`, only for the account's own user id, to a registered
  webhook. Quotes, likes, follows and sent messages are not subscribed.
- `x.api.records.postgres` (wired): webhook subscriptions and activity events.
  Stream rules, usage and compliance jobs are stubs. A stored event holds ids
  only, never words, so what was said cannot be rebuilt from it: the delivery
  is handed to intake in the request that brought it.
- Migrations: `networks/x/0005_x_activity` (mode, subscription id, one row per
  subscription) and `conversations/0053_user_route` (a disconnected account
  loses its `<network>:<external_id>` route).

## Why these options are wired

The task wires three of its methods. `tests/test_x_adapters.py` refuses any body
but `self._not_wired()` in an adapter whose class option is a stub, so the class
option had to be wired, as `x.network` is, with a stub option for each method
that is not.

## X's SDK

- The sign-in address: `OAuth2PKCEAuth.set_pkce_parameters` and
  `get_authorization_url`.
- The code exchange and the refresh: the SDK's `exchange_code` and
  `refresh_token`, unchanged, run through `types.FunctionType` with only the name
  `requests` in their globals replaced for that call. The replacement posts over
  an `xdk.Client`'s own session, with a timeout and no redirects. No global is
  patched and nothing is kept between calls. The SDK's error text holds X's
  answer, so only the status is kept. A test pins 0.19.0 and fails when either
  function stops calling `requests.post` exactly once.
- `GET /2/users/me`: `xdk.Client(...).users.get_me`.
- **The SDK has none** for two calls, each one POST over the same client's
  session: revoke (`/2/oauth2/revoke`) and the app-only bearer token
  (`/oauth2/token`, `/oauth2/invalidate_token`).

## The transport seam, for composition and `client_xdk`

`config["xdk_client"](ctx, *, access_token="", delivers_nothing=False)` returns a
new `xdk.Client` with `max_retries=0`, a timeout and KazSocial's pinned
transport mounted on its session. It is called on the event loop; the client is
used for one call in a worker thread (`asyncio.to_thread`, so the call guard's
context goes with it) and its session is then closed. The transport raises
`DeliveryNotStarted`, `DeliveryUnknown` or `RefusedBeforeEffect` as the pinned
client does. `delivers_nothing` is true for token and revoke requests. No
factory with this shape is written yet: `x-client` owns it.

## What holds

- State: 256 random bits, stored as a SHA-256 digest, ten minutes, claimed once
  under the row's lock. A tenant route (`network_auth_state`) names its
  organisation while it is pending.
- Only the member who began can finish; another member's try does not spend the
  state. A system actor can neither begin nor finish.
- Verifier and tokens are only in the secret store. A closed or expired attempt
  loses its verifier and its route.
- Refresh: an in-process lock; across processes the refresh token's row is taken
  out of `x_tokens`, under an advisory lock, before it is sent. It goes back only
  when nothing was spent. Lost, unreadable, the same token returned, or out for
  more than five minutes: sign in again. It is not sent twice.
- A refusal of the app (401, 403) keeps the token. A 400 `invalid_client` is now
  read as a refused token, because only the status is kept.
- The CRC is answered only when the question's own signature, over
  `crc_token=<token>&nonce=<nonce>`, is good.
- One X user routes to one organisation (`network_user_id`, `x.network:<id>`).
  A second one's sign-in is refused.
- Tokens are given out only for addresses under `https://api.x.com/`.

## The web routes must

- Callback: require the member's own signed-in session; name the organisation
  with `attempt_tenant(state)`; check the session belongs to it and may connect
  accounts; build `ctx` with that session's member, never from the address or
  the stored attempt; send no `code` or `state` to logs or referrers.
- CRC: pass the GET's headers and `nonce` to
  `answer_crc(app_id, crc_token, headers=..., nonce=...)`; answer 400 when
  refused. These two keywords are the adapter's: the port does not name them, so
  a caller through `XWebhookPort` alone is refused.

## Choices in the records

- `get_app` answers only an active app. `list_apps` answers all of the
  organisation's own; no shared app is stored here.
- `save_app` refuses what `x_apps` has no column for: a shared app, an unknown
  plan, `x_app_ref`, a webhook.
- `save_token` makes the account's tokens of that kind exactly the record.
- Workspace and shared status are read from the conversation store, one read per
  account. `set_account_status` writes `conv_accounts.status`, as the port says;
  its `detail` has no column.

## Open

- Composition must give these adapters `database`, `secrets`, `records`,
  `store`, `routes` and `xdk_client`; the webhooks adapter also `integration`
  and `auth` (`x.auth.app_bearer`).
- The runtime has no route for X's webhook. It must answer the CRC GET with
  `answer_crc`, hand the POST to `receive_delivery`, and take each item into
  the account whose `external_id` it names, answering non-2xx when that fails.
  The host's own `receive_webhook` path needs `x.network`'s `verify_webhook`,
  `accept_challenge`, `receive`, `EVENT_EFFECTS` and a `webhook` intake mode.
- `pyproject.toml` is not changed here: `x-client` adds the `x` group
  (`xdk==0.19.0`). Without xdk the tests that need it skip.
- Nothing schedules `expire_auth_attempts`.
- Disconnecting does not unsubscribe at X: the caller of disconnect must call
  `delete_activity_subscriptions` before the account or app is removed.
- `post.delete` reports the account's own posts only. Others' deletions need
  X's batch compliance.
- A process that dies with a refresh out leaves the spent token's secret in the
  vault with no row naming it.
- Not verified: that the app's bearer token may create and list subscriptions of
  private events; how `oauth.revoke` is delivered (it is not a type one can
  subscribe); whether deleting a webhook drops its subscriptions; how often X
  sends a delivery again.
- The X Activity event types are those on the page as read; an unlisted
  one becomes `other`.

## X's pages, read on 25 December 2026

- https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code :
  authorize at `x.com/i/oauth2/authorize`, token at `api.x.com/2/oauth2/token`,
  S256, state up to 500 characters, code valid 30 seconds, access token two
  hours, refresh token only with `offline.access`, confidential clients use
  Basic, public ones send `client_id`.
- https://docs.x.com/fundamentals/authentication/oauth-2-0/user-access-token :
  revoke at `api.x.com/2/oauth2/revoke` with `token`. It does not describe
  refresh token rotation; the task's rule (replaced at each use) is applied.
- https://docs.x.com/fundamentals/authentication/oauth-2-0/application-only :
  `api.x.com/oauth2/token` with `client_credentials` and Basic keys;
  `oauth2/invalidate_token` with `access_token`.
- https://docs.x.com/x-api/webhooks/quickstart and
  https://docs.x.com/x-api/webhooks/introduction : `crc_token` is 48 URL-safe
  characters; answer `{"response_token": "sha256=..."}`; OAuth 2.0 client
  secret recommended, consumer secret for legacy; headers
  `X-Twitter-Webhooks-Signature-OAuth2` and `X-Twitter-Webhooks-Signature` over
  the raw body. The two pages differ on how often the CRC repeats.
- https://docs.x.com/x-api/account-activity/introduction : the delivery keys and
  `for_user_id`; revoke under `user_event`.
- https://docs.x.com/x-api/activity/introduction and
  https://docs.x.com/x-api/activity/create-x-activity-subscription : the event
  types, who must have authorized, and the subscription calls.
- https://docs.x.com/x-api/account-activity/migrate/aaa-to-xaa-migration and
  https://docs.x.com/x-api/activity/event-payloads : the X Activity envelope
  (`data.event_type`, `data.filter.user_id`) and the event types.

## What an organisation uses to run itself (2026-12-25)

Built by reading; nothing was run but compile, import, collect-only and the two generators.

- Workspaces: create, archive, restore, list, contents before deletion, delete by typed name.
  Delete reads the foreign keys to `workspaces`: a key that refuses, or a row holding a secret
  reference, blocks it; rows a key would set to null are deleted, so none turns organisation-wide.
- Access: check, require, effective permissions, explain (English and Arabic), custom role, grant,
  revoke. Members only; the database judges, so a taken-back right counts at once.
- Settings: organisation and workspace, one per call, through `profiles.settings.change`.
  Preferences: own language and time zone; muted notices through the channels store (handed in).
- Organisation: profile, suspend, resume, transfer ownership, deletion after 30 days, cancel, purge.
  A purge is refused while not due, under any legal hold, or while suspended.
- Accounts: `conversations/services/accounts.py`; WhatsApp gained `connect_with_keys`, `renew_token`.
- API keys: list, create, change, rotate, revoke, each with an end date.

Migrations: tenancy 0014, privacy 0005, identity 0003, profiles 0023.

Open:
- A purge keeps the audit log (append-only) and the emptied `tenants` row it names.
- The organisation works as before while a deletion waits (a frozen one could not sign in to cancel).
- Object stores are all stubs: a purge is refused when `media_objects` has rows and none is given.
- A workspace that ever had a connected account cannot be deleted: its account row refuses it.
- An account change is audited before and after, not in the adapter's own transaction.
- The WhatsApp app secret is not checked with Meta; `GET <id>/phone_numbers` is from memory of
  Graph API and no page was read for it.
- A sign-in renewal leaves the old vault secret of messenger and instagram in place.
- A workspace's setting is held to the profile's floors, not to the organisation's stored value.
  Nothing reads workspace settings yet.
- Nothing builds these services at start: composition and runtime are other parts.

## Rules repair (25 December)

Nothing was run: no test, no database. Read, compiled and collected only.

- A queued send about a draft (`channel_outbox`) and a notice naming its request
  lose their words with the draft (`channels/0019_queued_words`). A waiting send
  ends; one being made is emptied when it settles; what reached the chat is
  recorded as a card, so it is cleared and replaced like one. A hold on
  `chat_messages` keeps the words, as for a card.
- Rows of other modules are read through SQL functions (`storage/0010`,
  `tenancy/0016`, `conversations/0058`). Privacy's trigger on `tenants` keeps a
  held organisation from a purge.
- `list_accounts` and `list_workspaces` show a member what they may see. The
  install's own work sees all. A key or a service account is refused.
- Connecting a Messenger or Instagram account again destroys the replaced token
  once the new one is stored. A commit that fails or is unknown keeps both.
- `JOB_TIME_LIMIT_S` names the job's default time limit. The request-window
  rule, as `work/rules.py` calls it, read it as a request's time limit; the gate
  in the tests does not read that file.

## Still open

- A send whose outcome stays unknown may have reached the chat. There is no
  message id, so nothing can clear it there.
- A send or notice that names no approval request cannot be traced to a person.
  `send_card_to_member` and `send_card_to_chat` now require the request; nothing
  in the code calls them yet. A digest line shows the event type, not the title,
  for a notice that names a request.
- An account change and its last audit line are two transactions: the adapter's
  save cannot take the line. A cut between them leaves the change made with only
  the "started" line, which names the member, the time and the workspace (and,
  for renewal and disconnecting, the account).
- These routes have no handler yet: `GET network-accounts`,
  `POST networks/{network_id}/accounts/start|finish|keys`,
  `POST network-accounts/{account_id}/renew|disconnect`,
  `GET workspaces/{workspace_id}/contents`, `PATCH api-keys/{id}`,
  `PATCH me/api-keys/{id}`. Suspending and resuming an organisation already have
  the operator's routes.
- `networks.x` still reads four tables of conversations (another task's).


## Guide repair (25 Dec)

No test was run. Followed the developer guide for a platform that is not in the
repository (a Lemmy sketch, outside the repository, imported and removed).

Added to both guides: connecting without a sign-in page (`connect_with_keys`,
`renew_token`, `AccountConnectService`), module jobs (`jobs.py`), `NotRecorded`,
`challenge_headers`, the `objects` loan. `08-modules.md` says what Telegram is
now. Tests of the lent reads and the held purge; one long line.

Open:

- Not written: `text_length` on `NetworkPort` and a list of a module's own tables
  in the erasure list. Neither was in x-client's or knowledge-core's copy.
- `build_runtime` does not build `AccountConnectService`, and the routes
  `networks/{network_id}/accounts/*` and `network-accounts/*` have no handler.
- Job `conversations.inbox.return` does nothing: composition gives no
  `inbox_upkeep` part (also listed in progress-knowledge-core.md).
- A job gets no adapter, secrets or HTTP client, so a stranger cannot poll for
  deletions from one without a change to the core.

## Strangers 5 (25 Dec)

No test was run; nothing but imports, `rules.py` and `--collect-only`. Built:
job `runtime.deletions`, confined jobs for modules that are not built in, RSA,
ECDSA P-256 and signed-token proofs (`tests/test_strangers.py`). Points 5 and
6, later the same day: the starter tables got their times and the touch trigger;
the guide was brought to the web routes, the content checks, `send_message`, a
card's expiry and a deletion's fields; `fixture_signature` and
`fixture_public_key` let a module sign its own fixture; docs/08-modules.md says
the move is made. Two sketched platforms (polled, deletions only when asked;
Ed25519 with threads) pass the check's read-only part with no problem.

Still open:

- Threads in a staff chat: the core keeps `thread_ref` and never answers inside
  the thread (`reply_in_thread` is `NotWired`).
- Escalation rules cannot be written (`NotWired`), and a signed token for a
  staff channel is not read (no key set is fetched).
- The guide was compared by symbol and by the statements about what is wired,
  not proved sentence by sentence; docs/08-modules.md got its status lines, not
  a rewrite of 2,500 lines of record.

Composition (`composition.py`) must:

1. After `host` is built: `if jobs is not None: jobs.parts["host"] = host`.
2. In `_jobs`: `discover(needs.modules, job_lender(registry, needs.registries,
   http, secrets))`, from `runtime.services.jobs`.
3. Build `AccountConnectService(runtime.registry, runtime.store, address)`, where
   `address(ctx, account_id)` is `address_of(needs.network_webhook_url,
   await host.open_webhook(ctx, account_id))` (`kernel.webhooks.address_of`):
   `open_webhook` returns the key only.
4. Then delete the two "`build_runtime` does not yet" sentences in both guides.

Routes (`api/`) pass to that service:

| Route | Call | Answer |
|---|---|---|
| `GET network-accounts` | `list_accounts(ctx, workspace_id or None)` | accounts |
| `POST networks/{network_id}/accounts/start` | `start(ctx, network_id, workspace_id, redirect_uri)` | `authorization_url`, `state`, `expires_at` |
| `POST networks/{network_id}/accounts/finish` | `finish(ctx, network_id, workspace_id, state, code)` | `account`, `webhook_address` |
| `POST networks/{network_id}/accounts/keys` | `connect_with_keys(ctx, network_id, workspace_id, keys)` | the same, and `verify_word` |
| `POST network-accounts/{account_id}/renew` | `renew(ctx, account_id, token=..., redirect_uri=...)` | a start answer, or nothing |
| `POST network-accounts/{account_id}/disconnect` | `disconnect(ctx, account_id)` | nothing |

`keys` is a mapping of text. It holds `external_id` and what the network asks;
the service adds `verify_token`. `webhook_address` and `verify_word` are shown
once: keep them out of logs.

## Escalation rules: what is missing (25 Dec, not built)

`escalation_rules` names one role or member and `respond_within_minutes`;
`escalations` holds what was raised. Larger than a few hours, in this order:

1. A migration for the chain: ordered steps (role or member, minutes before the
   next), and on an escalation the step it is at and when that step is due.
2. `save_escalation_rule` with a version and rights (`NotWired` today), as
   `save_subject_policy` does, and its service and API.
3. `EscalationService.evaluate`: the moderation checks of
   `escalation_triggers` and subject rules mapped to `EscalationTrigger`.
4. The flow loop raises the escalation and holds the reply when `hold_reply`.
5. A job that moves an unacknowledged one to its next step, and
   `overdue`.
6. A notification to the people of the step, on each move.

Today nothing raises an escalation by itself.

## A group-chat and a video platform, from the guide (25 Dec)

On paper against the guide, no module built. Not answered by the core:

- (Built the same day: `open_stream`, held by the worker under a claim,
  migration channels 0020. Nothing of it has run. Staff chat: the cursor is
  saved after the messages are acted on, not in one transaction.)
- A comment's draft is not given the video or post it hangs under.
