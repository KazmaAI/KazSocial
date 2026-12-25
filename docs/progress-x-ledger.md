# X post ledger and rate limiter — progress (branch x-ledger)

Date: 2026-12-25. Branch: x-ledger, with round9 merged. No test ran on this PC
(owner's rule): the tests are traced by hand and only collected. The schema was
not loaded into any database.

## Built

| Option | Class | Tests |
| --- | --- | --- |
| `x.api.quota.ledger_postgres` (wired) | `PostgresXQuotaLedger`, x migration `0004_x_quota_entries.sql` | `tests/test_x_ledger.py` |
| `x.api.rate_limit.local` (wired) | `HeaderRateLimiter` | `tests/test_x_rate_limit.py` |

`x.api.rate_limit.shared` stays a stub. `tests/test_platform_catalogues.py`
lists the two new wired adapters.

## Why the ledger has its own tables

`x_quota_ledger` (migration 0001) holds one row per window with a count. It has
no place for a text digest, a post id, a release or a deletion, so the ledger
keeps one row per post in `x_quota_entries`, read counts in `x_quota_reads` and
local caps in `x_quota_policies`. Each is tied to the account with
`on delete cascade`.

## Ledger rules

- A row counts against the caps while confirmed, or reserved and not past
  `expires_at`. An overdue row is not rewritten: it still counts as a duplicate
  and may be confirmed late.
- `reserve` refuses repeated words for every kind but a reply, and not for empty
  text. The match may be with any earlier row, a reply too.
- One post is one row: a unique index, and the account's lock. `confirm` of a
  post already found on X replaces that row and keeps its deletion mark.
- `confirm` may repeat without a publication id (the stored one stays) and may
  bring it later. Other ids raise `NotRecorded`, never a refusal: the post may
  be out.

## Rate limiter rules

- A limit is kept per organisation, app, operation and, for a user's call, per
  account. The app's 24-hour limit is per app and operation.
- A go from `before_call` takes one call until `observe` answers, or for five
  minutes.
- After a reset the last named size is assumed, less what is on its way. After a
  restart nothing is known and calls go.
- A 429 empties the window until X's reset, or 15 minutes without one.
- The policy set with `set_rate_limit_policy` lives in the process.

## Open

- Nothing calls either adapter yet. The publishing service is a stub, and
  `network.py` still reads `x_quota_ledger` for the post cap.
- A post found on X while its reservation is still open counts twice until the
  reservation is confirmed or overdue.
- After a restart, or before the first answer, several calls at once may all go
  and X may answer some with 429.
- An app shared by several organisations: each sees its own app-wide limit only.
- The duplicate window of `reserve` is fixed at 30 days; it does not read the
  posting policy.
- In January: run both test files and `tests/test_schema_postgres.py`.
