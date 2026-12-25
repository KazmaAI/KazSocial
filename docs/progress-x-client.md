# X's official SDK behind XApiPort

Branch `x-client`. Nothing here was run as a test: no pytest (except collection),
no database, no Docker, and no call to X. The client was traced by reading
against XDK 0.19.0 and the migrations.

## What was built

`XdkApiClient` now runs these methods. The class option `x.api.client.xdk`
stays a stub, and every other method still raises `NotWired`:

`call`, `create_post`, `reply_to_post`, `delete_post`, `get_post`, `get_posts`,
`mentions`, `dm_events`, `send_dm`, `get_user`, `get_user_by_username`, `me`,
`usage`.

`xdk==0.19.0` is the optional dependency group `x`, not a hard dependency.
The three install lines in `.github/workflows/ci.yml` install `.[test,x]`.
Tests that need the SDK skip when it is not installed.
`tests/test_x_adapters.py` records which methods run.

## What holds

- One `xdk.Client` per call, `max_retries=0`, timeout 20 seconds, `trust_env`
  off, `max_redirects` 0. The access token is read from the secret store for
  that call and cleared when the call returns. It is not stored on the adapter.
- The SDK's session is mounted with a transport that does not send. It turns
  the prepared request into `OutboundRequest` and hands it to the pinned HTTP
  client. The SDK call runs in a worker thread. The HTTP coroutine is scheduled
  with the caller's context copied before the thread starts, so the call guard
  sees the write.
- A cancelled write is not reported as not sent. The thread is allowed to
  finish; a proof that nothing left becomes `CancelledError`.
- Before a request leaves, its method and path are checked against
  `operations.json`.
- The session response hook reads the status and the `x-rate-limit-*` headers.
  `call` keeps them on `XApiResponse`.
- Reads: the value, `None` when X has no such post or user, `CredentialsRefused`
  on 401, `RefusedBeforeEffect` with `forbidden`, `rate_limited` (reset time
  from `x-rate-limit-reset`, else `retry-after`), or `unavailable`.
- Writes: `EffectResult` `DONE` with the id X gave (for a delete, the id X
  confirmed with `deleted: true`), `REFUSED` for a 4xx that shows nothing was
  made, `UNKNOWN` for a timeout or break after the request left, a redirect,
  a 5xx, or a 2xx with no id. 401 raises `CredentialsRefused` from any call.

## Choices

- Consent withdrawn is not raised. XDK 0.19.0's schemas, generated from X's
  OpenAPI, have no problem type that says the owner withdrew consent. A 401 is
  only a refused sign-in. `user-suspended` and `user-deactivated` are not that.
- Content gone is raised only from `reply_to_post`, and only when the body
  carries `https://api.x.com/2/problems/resource-not-found`. That is the
  documented answer that the post being answered does not exist. A bare 400
  is a refusal. The same type on a read is "not found" (`None`), not
  `ContentGone`.
- The token reference comes from `config["accounts"].current_token` when that
  is present, otherwise from `x_tokens` (`oauth2_access` or `oauth1_access`,
  `revoked_at` null) or, for app auth, `x_apps.bearer_token_ref_id` through
  `x_account_details`. The value is `SecretStorePort.resolve`. There is no
  refresh token on the SDK client, so the SDK cannot refresh.
- `usage` uses that same access token. The catalogue marks `getUsage` as
  app-only; a 403 comes back as unavailable.
- `call` returns `XApiResponse` for an answer X gave, and raises
  `CredentialsRefused` on 401. Typed writes return `EffectResult`.

## Still open

- Every other `XApiPort` method is still `NotWired`, so the option stays a stub.
- `network.py`, `quota_ledger.py` and `rate_limit.py` were not changed.
- The Postgres token lookup was checked against `0001_x_accounts.sql` and was
  not executed.
- The stand-in tests were not run on this PC.
