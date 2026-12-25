# X's official SDK behind XApiPort

Branch `x-client`. Nothing here was run as a suite: no pytest (except
collection of `tests/test_x_client_network.py`), no database, no Docker, and
no call to X. The client was traced by reading against XDK 0.19.0. The new
network behaviour was traced by hand. `round9` was already the tip of this
branch. The SQL in `reconcile` was read against the conversation migrations.

## What was built

`XdkApiClient` runs these methods. The class option `x.api.client.xdk` stays
a stub, and every other method still raises `NotWired`:

`call`, `create_post`, `reply_to_post`, `delete_post`, `get_post`, `get_posts`,
`mentions`, `dm_events`, `send_dm`, `get_user`, `get_user_by_username`, `me`,
`usage`.

`xdk==0.19.0` is the optional dependency group `x`, not a hard dependency.
The three install lines in `.github/workflows/ci.yml` install `.[test,x]`.
Tests that need the SDK skip when it is not installed.
`tests/test_x_adapters.py` records which methods run.

`XdkApiClient.xdk_client` is the factory sign-in waits for. `_open_xdk_client`
is the one place an `xdk.Client` is made, and `_invoke` calls that method.
SDK calls run on the adapter's own pool of four threads. `close()` shuts it.

`get_post`, `get_posts`, `mentions`, `me`, `get_user` and
`get_user_by_username` pass fields. With none supplied, a post asks for its
author, conversation and references, and a user asks for the columns of
`XUser`. A set that names fields is sent as given. Direct-message events ask
for the sender, the time and the text.

A write that never left raises `DeliveryNotStarted` with the reason that
stopped it.

`x.network.fetch_new` is wired. It reads mentions and direct messages.
`publish`, `reply`, `send_private` and `delete` go through `XApiPort`.
A post or a reply uses `XQuotaPort` when that port works. `reconcile` reads
our own posts and says only what that read can prove. `text_length` is
`weighted_length`, and `max_text_length` is 280 in those units. A longer
Premium post is allowed by X and is not used here: the page names no number,
and no user field returns the account's limit.

## What holds

- One `xdk.Client` per call, `max_retries=0`, timeout 20 seconds, `trust_env`
  off, `max_redirects` 0. The access token is read from the secret store for
  that call and cleared when the call returns. It is not stored on the adapter.
- The SDK's session is mounted with a transport that does not send. It turns
  the prepared request into `OutboundRequest` and hands it to the pinned HTTP
  client. The HTTP coroutine is scheduled with the caller's context copied
  before the thread starts, so the call guard sees the write.
- The SDK call waits on the adapter's pool, not the loop's default executor.
  The pinned client's name lookup uses the default executor, so the two no
  longer wait on each other. `close()` shuts the pool, and so does collection.
- A cancelled write is not reported as not sent. The thread is allowed to
  finish; a proof that nothing left becomes `CancelledError`.
- Before a request leaves, its method and path are checked against
  `operations.json`. Sign-in does not set that check: `delivers_nothing` is
  for a token or a revoke.
- The session response hook reads the status and the `x-rate-limit-*` headers.
  `call` keeps them on `XApiResponse`.
- Reads: the value, `None` when X has no such post or user, `CredentialsRefused`
  on 401, `RefusedBeforeEffect` with `forbidden`, `rate_limited` (reset time
  from `x-rate-limit-reset`, else `retry-after`), or `unavailable`.
- Writes: `EffectResult` `DONE` with the id X gave (for a delete, the id X
  confirmed with `deleted: true`), `REFUSED` for a 4xx that shows nothing was
  made, `UNKNOWN` for a timeout or break after the request left, a redirect,
  a 5xx, or a 2xx with no id. 401 raises `CredentialsRefused` from any call.
  A request that never left keeps the transport's own message.
- `fetch_new` keeps one cursor for mentions and direct messages. A later page
  that times out does not drop the page already read. Our own posts and
  messages are left out. The kinds are `conversations.mention`,
  `conversations.public_reply`, `conversations.summon` and
  `conversations.private_message`.
- A post or a reply reserves a slot, confirms it when X returns an id,
  releases it when nothing was sent, and does not release an unknown outcome.
  A direct message takes no slot. A delete notes the post deleted.
- A permit that does not cover the send returns refused. It does not raise.
- `reconcile` answers done only when one of our posts is proved to be the
  send. A missing post stays unknown.
- The class option `x.network` was already wired. `disconnect`,
  `conversation`, `lookup_person` and `deletions` now run. See the section
  below.

## Choices

- Consent withdrawn is not raised. XDK 0.19.0's schemas, generated from X's
  OpenAPI, have no problem type that says the owner withdrew consent. A 401 is
  only a refused sign-in. `user-suspended` and `user-deactivated` are not that.
- Content gone is raised only from `reply_to_post`, and only when the body
  carries `https://api.x.com/2/problems/resource-not-found`. That is the
  documented answer that the post being answered does not exist. A bare 400
  is a refusal. The same type on a read is "not found" (`None`), not
  `ContentGone`. The network releases the quota slot and lets that error out.
- The token reference comes from `config["accounts"].current_token` when that
  is present, otherwise from `x_tokens` (`oauth2_access` or `oauth1_access`,
  `revoked_at` null) or, for app auth, `x_apps.bearer_token_ref_id` through
  `x_account_details`. The value is `SecretStorePort.resolve`. There is no
  refresh token on the SDK client, so the SDK cannot refresh.
- `usage` uses that same access token. The catalogue marks `getUsage` as
  app-only; a 403 comes back as unavailable.
- `call` returns `XApiResponse` for an answer X gave, and raises
  `CredentialsRefused` on 401. Typed writes return `EffectResult`.
- `NetworkPort.text_length` counts UTF-16 code units unless a platform
  overrides it. X overrides it with `weighted_length` and sets
  `max_text_length` to 280. `extras` still carries `weighted_maximum` 280
  and `url_weight` 23. Create Post says a Premium account may go past 280
  and does not say how far. No user field returns that number, so every
  connected account keeps 280. No plan is mapped to a length.
- A direct message is not a post, so it does not take a post slot.
- A ledger that still raises `NotWired` is skipped. The round-9 ledger does
  not: `reserve`, `confirm`, `release` and `record_external` use its
  signatures. `record_external` is given the draft text and `REPLY` or `POST`.
  A duplicate raises `RefusedBeforeEffect` before the send, and nothing is
  released. A `NotRecorded` confirm keeps the done result and does not release.
- Direct messages have no `since_id`. The cursor keeps the newest event id.
- Reconciliation of a send with no id reads `getUsersPosts` through `call`.
  The sent text comes from `kazsocial_draft_of_effect` in
  `0070_sent_version.sql`, joined on the version the effect key names.
  `0064_draft_of_effect.sql` is the earlier three-argument function.
  `network.py` does not name a `conv_` table. A key with no version
  proves nothing and does not fall back to the draft's current text.

## What composition must pass

The runtime builder is the only one that may change `composition.py`. It
does not do these today:

- `XdkApiClient` is built with `http`, `secrets`, and `accounts`
  (`current_token`) or a database that can read `x_tokens` and `x_apps`.
- `x.auth.oauth2_pkce` and `x.auth.app_bearer` receive
  `xdk_client=client.xdk_client`.
- `x.network` receives `api=client`.
- `x.network` receives `quota` (`PostgresXQuotaLedger`): `reserve`,
  `confirm`, `release`, `mark_post_deleted` and `record_external`.
- `XdkApiClient` receives `rate_limit` (`HeaderRateLimiter`) and
  `accounts.get_account`, so each call can name the app. `before_call` runs
  before the request leaves. `observe` is given the status and the
  `x-rate-limit-*` headers after, including when the call failed. A refusal
  from `before_call` does not send.
- `x.network` receives `signin` (`XAccountService.start_connection` and
  `complete_connection`) and `app_id`. These are not `runtime_needs`: that
  map only accepts `store`, `journal`, `flows` and `objects`, and adding a
  key makes composition refuse to build.
- `x.network` receives `activity` (`activity_subscriptions` and
  `delete_activity_subscriptions`) and `auth` (`oauth2_revoke`).
- `ApprovalDesk` and `ApprovalService` receive `length(ctx, draft_id, text)`
  which loads the draft's account and calls `network.text_length`.
  `_limit` keeps returning `capabilities.max_text_length`.
- `DraftingService` receives `length(ctx, account_id, text)` as
  `network.text_length` and `limit(ctx, account_id)` as
  `capabilities.max_text_length`. `modules/flows` was not edited.
  `FlowService.draft_thread` is still `NotWired`.
- Shutdown calls `client.close()`.
- Sign-in still runs the SDK on `asyncio.to_thread`. That is the default
  executor, and the transport's name lookup uses it too. `oauth2_pkce.py`
  was not changed.

## Still open

- Every `XApiPort` method outside `_XDK_RUNNING` is still `NotWired`, so
  `x.api.client.xdk` stays a stub. `user_posts` and `search_recent` are
  among them. The network's exchange uses `call` (`searchPostsRecent`).
- `x.api.compliance.batch` stays a stub. `deletions` re-reads stored posts.
- `x.api.rate_limit.shared` stays a stub. The local limiter is called when
  `config["rate_limit"]` is set.
- The Postgres token lookup was checked against `0001_x_accounts.sql` and was
  not executed. The reconcile SQL was checked against the conversation
  migrations and was not executed.
- Media on `OutgoingContent` is not uploaded. A send is the text.
- `user_posts` on the client is still `NotWired`.
- The stand-in tests were not run on this PC.
- The web draft answer does not state a length. Nothing there was changed.

## Finishing the network

- `0064_draft_of_effect.sql` adds `kazsocial_draft_of_effect`. It follows
  `0063_has_attachment.sql`, not `0057`. `0070_sent_version.sql` replaces
  the function with a fourth argument, the version that was sent. It does
  not read `current_version`.
- A missing `created_at` on a post or a direct message is the time of the
  reading. It is not `connected_at`, and the item is not dropped as old.
- `disconnect` saves the account disconnected, then deletes activity
  subscriptions and revokes the token. An unknown answer from X is raised
  after the local save. The local save does not wait for X.
- `start_connect` and `finish_connect` call the sign-in service. The
  simulator path runs only when the API object carries `_sim`.
- `conversation` is at most 100 posts, oldest first.
  `lookup_person` returns what X says and infers no bot.
- `deletions` asks for stored `x_posts` ids in batches of 100. Only an error
  whose type contains `resource-not-found` on a status-200 read is a
  deletion. A failed read adds none.
- Batch compliance was read on docs.x.com on 25 December 2026. It is an
  asynchronous app-bearer job (create, upload, wait, download). The plan
  keeps that job on `x.api.compliance.batch`, which is still a stub, so
  `deletions` does not start one.
- The approval desk and the governor use `length` when composition passes
  it, and UTF-16 otherwise. A platform that sets nothing is unchanged.
- The limiter is asked inside `_invoke`, before `_call_sdk`, and told the
  headers in a `finally`. No limiter in config leaves the old path.

## X's counting page, read on 25 December 2026

https://docs.x.com/fundamentals/counting-characters : 280 weighted
characters, NFC, every URL counts 23, emoji sequences count 2, and the
weights are the twitter-text config it links. That config (v3) gives weight
1 to U+0000–U+10FF and to U+2000–U+200D, U+2010–U+201F and U+2032–U+2037.
Everything else weighs 2.

## A connected account's post limit, read on 25 December 2026

https://docs.x.com/x-api/posts/create-or-edit-post : "At most 280 characters
unless the account has X Premium." The page does not say how many.
https://docs.x.com/fundamentals/counting-characters states only 280.
User fields on get-users include `subscription_type` (`None`, `Basic`,
`Premium`, `PremiumPlus`) and no character-limit field. Media duration
follows Premium; that is not the post length. A long post is read back in
`note_tweet`, which does not say what this account may send. `capabilities`
therefore keeps `max_text_length` 280.

## Intake, proof and a new post

- A post or a direct message with media keys is `has_attachment`. It is
  `unreadable` only when stripping `http` and `www` links leaves no words.
  The interaction then stores empty text. A caption is kept.
- `automated` is `user.get("org_only") is True`. Mentions, direct messages
  and user reads ask for `org_only`. Parody, a verified mark and follower
  counts are not a bot. `lookup_person` still sets `suspected_bot` false.
- An unknown send is proved from the version in the effect key
  (`action:target[:draft]:version[:eRevision]`). `0070` joins that version.
  No publication column was added. `modules/flows` already writes the key
  and was not edited.
- `conversations.publish` is `publish` with role `new`, and
  `conversations.delete` is `delete` with role `external`. Only a new post
  with no interaction passes the engaged-first floor without an engagement.
  A mention of someone who did not write to us is refused on publish and
  on reply.
  `flows.post` still refuses a draft with no interaction. That file was
  not changed.
- The guide lists a port default when the port marks it `@contract`.
  `text_length` is marked. The generated tables did not change. `--check`
  matched, so `--write` was not run.
- The new tests were traced by importing each function. Pytest was not run.
  The schema was not loaded.

## What a reply or a quote answers

`answered` reads `getPostsById` once, with `referenced_posts` and `author_id`
expanded and `text` and `note_post` asked for. A reply contributes the
replied-to post, then a quote contributes the quoted post. `note_post.text`
is the words when X sends it. `ours` is true when that post's author is this
account. A repost is neither. Nothing is written.

A closed account, a failed read, or a post that is not a reply or a quote
gives nothing and does not stop the draft. The posts in a successful
response are `quota.record_read` on `getPostsById`. Mentions, the
conversation read and reconcile do not call `record_read`.

`asks_disclosure` stays unset. X's floor is the account's automated label,
not a sentence in each reply.
