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
our own posts and says only what that read can prove. `max_text_length` is
`None`; the weighted count is `weighted_length`.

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
  `conversation`, `lookup_person` and `deletions` still raise `NotWired`.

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
- `NetworkCapabilities.max_text_length` stays `None`. The desk compares that
  int as UTF-16 units. X's count is not that: an address counts 23 and some
  characters count 2. The port needs a counter, the same shape as
  `weighted_length`, not a number. `extras` carries `weighted_maximum` 280
  and `url_weight` 23. Premium's 25,000 is not guessed.
- A direct message is not a post, so it does not take a post slot.
- A ledger that still raises `NotWired` is skipped. No slot is held.
  `PostgresXQuotaLedger` is that stub.
- Direct messages have no `since_id`. The cursor keeps the newest event id.
- Reconciliation of a send with no id reads `getUsersPosts` through `call`,
  and the draft text from `conv_publications`, `conv_drafts.current_version`
  and `conv_draft_versions`. The reply target is `conv_drafts.in_reply_to_id`
  joined to `conv_interactions.external_id`.

## What composition must pass

The runtime builder is the only one that may change `composition.py`. It
does not do these today:

- `XdkApiClient` is built with `http`, `secrets`, and `accounts`
  (`current_token`) or a database that can read `x_tokens` and `x_apps`.
- `x.auth.oauth2_pkce` and `x.auth.app_bearer` receive
  `xdk_client=client.xdk_client`.
- `x.network` receives `api=client`.
- `x.network` receives `quota` once `reserve`, `confirm`, `release`,
  `mark_post_deleted` and `record_external` work.
- Shutdown calls `client.close()`.
- Sign-in still runs the SDK on `asyncio.to_thread`. That is the default
  executor, and the transport's name lookup uses it too. `oauth2_pkce.py`
  was not changed.

## Still open

- Every other `XApiPort` method is still `NotWired`, so the option stays a stub.
- `quota_ledger.py` and `rate_limit.py` were not changed. The ledger is a stub.
- The Postgres token lookup was checked against `0001_x_accounts.sql` and was
  not executed. The reconcile SQL was checked against the conversation
  migrations and was not executed.
- Media on `OutgoingContent` is not uploaded. A send is the text.
- `user_posts` on the client is still `NotWired`.
- A draft edited after the send no longer matches, and reconcile stays unknown.
- `disconnect`, `conversation`, `lookup_person` and `deletions` are not built.
- The stand-in tests were not run on this PC.

## X's counting page, read on 25 December 2026

https://docs.x.com/fundamentals/counting-characters : 280 weighted
characters, NFC, every URL counts 23, emoji sequences count 2, and the
weights are the twitter-text config it links. That config (v3) gives weight
1 to U+0000–U+10FF and to U+2000–U+200D, U+2010–U+201F and U+2032–U+2037.
Everything else weighs 2.
