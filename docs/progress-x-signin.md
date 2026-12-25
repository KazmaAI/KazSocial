# x-signin: signing in with X

Nothing here has been run: no tests, no database, no call to X. The tests in
`tests/test_x_signin.py` collect (18); their database is a stand-in, so the SQL
was checked by reading it against the migrations.

## Built

- `x.auth.oauth2_pkce` (wired): authorize, callback, exchange, refresh, revoke,
  the request header and the identity check. The OAuth 1.0a and app-only methods
  of that class raise `NotWired`.
- `x.auth.app_bearer` (wired): fetch, keep, invalidate and the request header.
- `x.api.webhooks.account_activity` (wired for receiving): the CRC answer, the
  signature check and the parsing of Account Activity and X Activity deliveries.
  Its 14 other methods are declared one by one as stubs.
- Capability options now wired: `x.auth.callback`, `x.auth.revoke`,
  `x.api.webhooks.crc`, `x.api.webhooks.signature`.
- `tests/test_platform_catalogues.py`: the three adapters are added to the list
  of wired ones.

## Why the webhooks option is wired

The task wires three of its methods. `tests/test_x_adapters.py` refuses any body
but `self._not_wired()` in an adapter whose class option is a stub, so the class
option had to be wired, as `x.network` is, with a stub option for each method
that is not. To keep the option a stub instead, the test would have to change.

## What holds

- State: 256 random bits, stored as a SHA-256 digest, ten minutes, claimed by
  one update. A tenant route (`network_auth_state`) names its organisation.
- Verifier and tokens are only in the secret store.
- Refresh: an in-process lock, and across processes one update that marks the
  refresh token row `in_flight`. An answer that is lost or cannot be read, or a
  mark older than five minutes, sets the account to sign in again. The request
  is not sent twice.
- Signing in again: pass `account_id` to `oauth2_authorize` (an added keyword,
  the port is unchanged). Another X account is then refused.
- Tokens are given out only for addresses under `https://api.x.com/`.

## XDK and the transport

Every call leaves through `config["http"]`, an `HttpClientPort` (the pinned
client). XDK 0.19.0 is not used here: `xdk/oauth2_auth.py` calls `requests.post`
directly, so there is no session to mount the pinned transport on, it sets no
timeout and its error carries X's answer body. It has no app-only token call.
This departs from "every X call goes through XDK": the owner decides.

How it joins `client_xdk`: the client asks `XAuthPort.authorization_header` for
each request's header. Nothing here imports it. The one call that could move to
XDK is `GET /2/users/me` (`OAuth2PkceAuth._me`), which runs before the account
exists, so `XApiPort.call` (keyed by account) cannot make it yet.

## Open

- Composition must give these adapters `database`, `secrets`, `http`, `store`
  (conversations' accounts) and `routes` (tenant routes). It does not give
  `routes` or `store` to them today.
- Nothing adds the webhook's route. `register_webhook` must call
  `routes.add(ctx, "network_webhook", app_route_key(app_id))`.
- `PostgresXAccountRecords` is still a stub, so these adapters write `x_apps`,
  `x_account_details`, `x_tokens` and `x_auth_attempts` themselves.
- Expired attempts keep their route and verifier until
  `expire_auth_attempts` is built.
- The callback route must tie the browser to the member who started, or a link
  sent to someone else connects their account to the sender's organisation.
- The CRC route must call `verify_signature` with
  `crc_token=<token>&nonce=<nonce>` as the body before `answer_crc`, and answer
  400 when refused.
- X says Account Activity ends on 31 March 2027. X Activity is parsed already;
  its subscription methods are stubs.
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
- https://docs.x.com/x-api/account-activity/migrate/aaa-to-xaa-migration and
  https://docs.x.com/x-api/activity/event-payloads : the X Activity envelope
  (`data.event_type`, `data.filter.user_id`) and the event types.
