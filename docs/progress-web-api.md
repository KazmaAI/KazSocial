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
`conversations`, `x_records`, `x_auth` (with `xdk_client`), `kill_switch`,
`host`, `trusted_proxies`. Then `serve(Application(deps))`.

`SmtpMail` config: `host`, `port`, `security`, `sender`, `link_base`,
`username`, `password_ref` (a platform-organisation secret), `secrets`, `users`.
`TenantService` needs the owner-connection tenant store and is not served.

## Open

- **Approvals over the web: not built.** Only the chat desk's cards decide, and
  no service lists, reads, edits or decides a request for a signed-in member.
  Editing a draft is private to `DeskDirectory`. Their routes answer 501.
- **X webhook check (CRC):** `Host.receive_webhook` does not pass the headers to
  the challenge, which `docs/progress-x-signin.md` says X's adapter needs.
- **Disconnecting an X account: not built** (`XAccountService` is stubs).
- `KillSwitchPort.engage` and `release` check nothing themselves and write no
  audit line; the route's permission is the only check. Listing is not wired.
- Reading members, invitations, chat connections, accounts and drafts goes to
  the stores: there is no service for it.
- No route lists organisations to switch to after sign-in, beyond the sign-in
  answer. No `PATCH` is built, so `If-Match` has no resource yet.
- The link pages (`/reset-password`, `/accept-invitation`) do not exist.
- Work after an answer (the forgot mail) is lost if the process stops at once.
- Cursors are the stores' own, unsigned.
- `NotificationService.mark_read` refuses with `PolicyRefused` where the people
  gate expects `NotWired` (seen with the gate's helper; not changed here).
