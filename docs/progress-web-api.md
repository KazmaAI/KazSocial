# The web application (branch staff-accounts)

Not run: tests are forbidden on this PC, no socket was opened and no SQL loaded.
`tests/test_web_api.py` (6) and `tests/test_mail.py` (3) collect only.

## Built

- `kazsocial.api.http.Application`: ASGI, standard library. Problems in the
  caller's language, request id, security headers, rate limit headers,
  `Idempotency-Key` on every member `POST`, `ETag` and `If-None-Match`, a body
  limit counted from the stream, 501 with the option id for what is not built.
- `kazsocial.api.handlers`: sign-in steps, forgot and reset, invitations,
  organisation switch, my account, sessions, notifications, chat links, members,
  chat connections, X connect, callback and account reading, draft reading,
  stop and release, both webhook routes.
- `GET /v1/x-accounts/callback` added to the route table.
- `SmtpMail` (`identity.mail.smtp`), Postgres idempotency keys and service, and
  `kazsocial.adapters.server_uvicorn.serve` (group `serve`: uvicorn 0.58.0,
  BSD-3-Clause, https://pypi.org/pypi/uvicorn/json, read 2026-12-25).
- Fixed from the sign-in work: `totp.py` imported outside its module.

## How a caller is known

- A `__Host-` session cookie, or a bearer key. The organisation comes from it.
- Cross-site forms: `Origin` must be this site's on every changing cookie
  request, another `Origin` is refused on public ones, and a body must be
  `application/json`.
- A key acts as its owner within its scopes. Keys without an owner are refused,
  and no key reaches `/v1/me` or the signed-in-person routes.
- A route's permission must be held for the whole organisation.

## Composition must give `Deps`

`public_origin`, `limiter` (one `InProcessRateLimiter`), `sessions`
(`PostgresSessionStore`), `members` (`PostgresMemberStore`), `may` (the
`_member_may` of composition), `idempotency`
(`IdempotencyService(PostgresIdempotencyStore)`), `sign_in`, `accounts`,
`member_service` (both mail-using services get one `SmtpMail`), `machine`,
`channel_service`, `channel_store`, `channel_links`, `secrets`, `notifications`,
`conversations`, `x_accounts`, `x_auth` (with `xdk_client`), `approvals`,
`kill_switch`, `host`, `trusted_proxies`. Then `serve(Application(deps))`.

The services' own parts:

- `approvals`: `ApprovalService(store, roles, engine, {}, database=database,
  drafts=conversations_store, revise=desks._revise, limit=desks._limit)`.
  Without `revise` an edit answers 501.
- `x_accounts`: `XAccountService(auth, api, records, capabilities, secrets,
  outbox, alerts, webhooks=webhooks, conversations=conversations_store)`.
- `kill_switch`: `KillSwitchService(PostgresKillSwitch(config), database)`.
- After a web approval, wake the worker for the organisation as a chat message
  does; without that the send starts at its next pass.

`SmtpMail` config: `host`, `port`, `security`, `sender`, `link_base`,
`username`, `password_ref` (a platform-organisation secret), `secrets`, `users`.
`TenantService` needs the owner-connection tenant store and is not served.

## Approvals, accounts and the stop switch (second round)

- One rule for chat and web (governor 0034): `kazsocial_approval_refusal`,
  `kazsocial_may_edit_request`. The desk asks the same two.
- The audit line of a decision and of a member's edit is written by the
  database, so both surfaces have it. The desk wrote none before.
- `ApprovalService.queue`, `read`, `decide` (approve, reject) and `revise`.
  A decision needs `If-Match` with the draft's current version; the database
  also compares it with the version the request asks about.
- A card decided or changed elsewhere is replaced once by the desk's card
  clean-up pass (channels 0016, `closed_shown_at`). A chat decision shows on the
  web because the web reads the database.
- `XAccountService`: start, complete, disconnect, list, get. Disconnect closes
  the account before asking X and again after. An unconfirmed revocation is
  `unknown`; the tokens stay so a person can ask again.
- `KillSwitchService`: engage, release, status, each with its own right check.
  A stop survives a failed audit line; a release does not happen without it.
- Reads of members, invitations, connections and drafts check the right in
  `api/reads.py`.
- A refused chat connection destroys the secrets given for it.
- `test_could_not_tell.py`: the card pass is one new read in two tables.
- Fixed: `x-accounts/connect` read `start.url`; the field is `authorize_url`.

## Open

- **Edit and approve in one step, request changes:** 501. A new version closes
  the request, so approving it needs the new request the flow loop opens.
- **Editing a draft that no request waits for:** refused.
- **Move to another workspace, default account:** still stubs. No port moves an
  account and no column keeps a default.
- **Removing the X subscription:** the webhooks adapter is a stub, so
  disconnect reports `not_removed`. The route is removed, so no event of that
  user is taken.
- The stop switch row keeps no `engaged_by`; the audit line does. History,
  check and the chat command of `KillSwitchService` are stubs.
- The approval table keeps no risk; `ApprovalService` reports it as high and the
  web does not show it.
- **X webhook check (CRC):** `Host.receive_webhook` does not pass the headers to
  the challenge, which `docs/progress-x-signin.md` says X's adapter needs.
- No route lists organisations to switch to after sign-in.
- The link pages (`/reset-password`, `/accept-invitation`) do not exist.
- Work after an answer (the forgot mail) is lost if the process stops at once.
- Cursors are the stores' own, unsigned.
