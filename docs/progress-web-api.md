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

## The staff screens (third round)

Nothing run: compile, import, collect-only (`tests/test_web_api_3.py`, 9), the two
generators and `rules.py`. No socket, no database.

Routes with a handler now (all under `/v1`):

- Me: `GET`/`PATCH me`, `DELETE me/totp` (password and code), `me/sessions` (list, end one,
  end the others), `me/preferences`, `me/notification-preferences`, `me/permissions`,
  `me/api-keys`. Three new options: `identity.account.view`, `identity.account.totp.remove`,
  `identity.sessions.revoke_others`.
- Knowledge: `knowledge/collections`, `documents` (add file or page, versions, reindex,
  search), `approved-answers`.
- Memory: `memory/facts` (read, history, correct, forget), `episodes`,
  `forget-ledger/forget`.
- Privacy: `requests` (receive, verify, fulfil), `consents`, `legal-holds`,
  `retention-policies` (`{id}` is the data class), `deletion-receipts`.
- Voice and record: `personas`, `stances`, `audit-log` (list, verify, export).
- Models: `models/providers` (read, test), `routes`, `budgets`, `usage`.
- Checks: `moderation/policies`, `blocklists`, `blocklists/{id}/entries` (add).
- Rules: `approval-policies`, `circuits`, `quiet-hours`, `blackout-periods`,
  `posting-caps` and `engagement-rules` (`{id}` is the account), `escalations`
  (unfinished, assign, resolve), `crisis-modes/{id}` (`{id}` is the workspace).
- Organisation: `tenant` (profile, deletion, ownership), `workspaces`, `roles`,
  `members/{id}/roles`, `settings`, `workspaces/{id}/settings`, `api-keys`.

How they hold:

- Services that check rights on `ctx` get only those the member holds (`asks`).
- A change that could lose another's needs `If-Match` with the tag the `GET` gave.
- An upload is read only for a known, allowed sender, is scanned, and is kept only
  when a version holds it. An imported page refused by the service stays in the
  object store (the ingest service writes it before its own scan).
- After a web decision or edit `Deps.wake(ctx)` is called, if given.

Stays 501, no working service: model provider, route and budget writes (so no key
is taken), document delete, escalation rules, subject policies, delegations, flows
(no route), role change and delete, role permissions write, workspace change and
clone, org units, service accounts, settings import and export, tenant export and
branding, `x-accounts/{id}/refresh-token` (the callback finishes only X connect),
`blocklists` entry list and removal, a text test of the checks (no route), brand
voices, styles and occasions (no route), memory entities. The new routes x-signin
adds are left alone.

Composition must also give `Deps`: `session_service` (`SessionService(..., members=)`),
`wake`, `knowledge_store`, `collections`, `ingest`, `search`, `answers`, `objects`,
`memory_store`, `writer`, `forget`, `privacy_store`, `subjects`, `consent`, `holds`,
`retention`, `behaviour_store`, `behaviour`, `stances`, `audit`, `model_store`,
`gateway`, `moderation_store`, `moderation_policies`, `blocklists`,
`approval_policies`, `governor`, `policy_store`, `timing`, `engagement`,
`escalations`, `crisis`, `tenants`, `tenant_store`, `org`, `org_store`, `settings`
(`SettingsService` with `changer` and `notices`), `access`, `role_store`,
`machine_access`. A missing one answers 501.

Seen in joined code, not changed: `MachineAccessService.list_api_keys` and
`change_api_key` run without a wired option; `rules.py` lists
`identity/services/access.py` importing a tenancy service.

## The desk, the screens' gaps and the bounds (fourth round)

Nothing run: compile, import, collect-only (`tests/test_web_api_4.py`), the two generators, `rules.py`.

Routes with a handler now:

- Desk: `inbox` (filters `state`, `mine`, `private`, `account_id`, `label`), item read, assign,
  state, snooze, close, labels; `mentions/{id}`, dismiss, reply, reply-now;
  `dm-conversations`; `drafts` (list, make, edit, delete, versions, submit, check).
- Numbers: `analytics`, `health/ready`, `health/checks`, `alerts`; `me/organisations`.
- Accounts: `network-accounts`, `networks/{id}/accounts/*`, `x-apps` (read), X refresh;
  the X callback answers a page.
- Set up: `setup`, `settings/definitions`, `settings/export` and `import`, `permissions`,
  `workspaces/{id}/contents`, `PATCH` of a workspace, a role and an API key.
- Administration: model providers, routes and budgets, document delete, brand voices,
  subject policies, block-list words, `channel-links`, `moderation/try`,
  `privacy/consents/lookup` (`GET privacy/consents` is gone: it put a person in the address).

How they hold: a write to the inbox, a provider, route, budget, role, workspace or subject
names the version read in `If-Match`. A draft is read only through `DraftService`; without the
right it is "not stored" (404). A body that is slow gets 408, a read that is slow 503, a query
over 8 KB 413. A write is never cut off.

Composition (telegram-desk) does not give these `Deps` yet, so their routes answer 501:
`"flows": runtime.flow`, `"alerts": PostgresAlerts(base)`,
`"draft_moderation": runtime.moderation["outgoing"]`, `"subject_policies":
SubjectPolicyService(runtime.policy_store, runtime.models)`, `"x_records":
runtime.x.get("records")`. `threads` and `drafts` are taken from `inbox` as handed over.

Stays 501, no working service: resending an invitation, changing a member, join requests,
refusing a privacy request, x-apps writes, private network events (`POST`), deleting a
moderation policy or a block list, and a second-step rule for the organisation (the setting
does not exist, so nothing enforces it). No reading gives the field names a correction takes.


## Fifth round (web-api-5): networks from their modules, and four missing actions

- `GET /v1/networks` answers what each network module declares (`NetworkPort.CONNECT`), and the
  networks screen is drawn from it and names no platform. X declares nothing: its own page connects it.
- Send an invitation again (the old link stops), change a member's name or kind, refuse a privacy
  request with its reason. Join requests stay 501: nothing can verify a domain yet.
- The Web Risk key: not built. No service in round9 stores it.
- An organisation can ask a second step of every member. A session without one can only set up the
  app; that holds for open sessions from the next request. API keys are not affected.
- A new organisation starts held (governor migration 0039): the stop is engaged by the audit line
  that creating it writes, and Start on the first-use page releases it. Organisations made before
  are not held. `scripts/first_reply.py` and the tests that send now start theirs first.
- A word list and a check policy can be removed.
- Not run on this PC: any test, and migration 0039 on a database.

## Sixth round

- Web Risk key: GET, POST and DELETE `moderation/web-risk`, and the commands `set-web-risk-key`
  and `web-risk-off`. The screen is web-pages' work.
- The second step is read and changed at `security/mfa-policy`.
- The first hold of a new organisation leaves the staff's own chat open, so setup can connect it.
- Routes with no handler: `docs/13-routes-not-built.md`, kept by `scripts/route_gaps.py`.
- Server: an IPv6 /64 counts as one caller; a proxy not in `web.trusted_proxies` is said in the log.

Still open on the server:
- uvicorn has no time limit for slow request headers and no connection cap here: the TLS proxy
  must have both.
- Rate limits are counted per process, so two API replicas (the Helm chart's default) allow twice
  as many. The account lock is in the database and is not affected.
- A limiter full of live addresses (50,000 keys) refuses new ones.
- Each API process runs its own alert watch; their repeats rely on the alert's dedupe key.
- `trusted_proxies` takes single addresses, not ranges, which is hard behind a proxy whose address
  changes (Kubernetes).
- Not run on this PC: any test, any database, the server itself.
