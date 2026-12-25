# X post ledger — progress (branch x-ledger)

Date: 2026-12-25. Branch: x-ledger. One adapter class:
`PostgresXQuotaLedger` in
`src/kazsocial/modules/networks/x/adapters/quota_ledger.py` (option
`x.api.quota.ledger_postgres`). No tests run on this PC (owner's rule); they
run in January.

## Decision: fields of XQuotaEntry / XQuotaReservation / XDuplicateMatch

No. `x_quota_ledger` (migration 0001) holds one row per window with a count
(kind in rate_limit, post_cap, read_cap, app_cap; endpoint; window_start;
window_end; used; reserved; ...). It has no column for text_hash, post,
publication_id, released, deleted_at, reserved_at or expires_at, and its kind
check cannot hold a publication kind. So the port's per-post needs
(reserve, confirm, release, duplicates, deleted posts still counting) cannot go
in `x_quota_ledger` and must not change it.

They go in one new migration, `0004_x_quota_entries.sql` (0001-0003 exist),
with three tables, each exactly as the other x tables:
`tenant_id uuid not null references tenants (id)`, `created_at`,
`updated_at` (defaults `now()`), the touch trigger
`kazsocial_touch_updated_at()`, forced row level security and the one-line
tenant policy:

- `x_quota_entries` — one row per post: reserved / confirmed / released, with
  kind, text_hash (sha256 of folded text, never the text itself), post,
  publication_id, reserved_at, confirmed_at, released_at, deleted_at. Rows
  with state `released` do not count; deleted_at does not stop counting.
- `x_quota_reads` — operation_id and units per account, for record_read /
  reads_since.
- `x_quota_policies` — one row per account: posts_per_24h, posts_per_month,
  reads_per_month, near_limit_ratio, reservation_ttl (set_quota_policy;
  defaults when absent).

Migration also registers nothing else; the tables are added to
`db/registry.py`, `api/resources.py`, `tests/text_columns.toml`, the table
options in `x/options.py` and the data model in `docs/06-architecture.md`.

## Ledger rules (in the adapter)

- reserve: one transaction; `pg_advisory_xact_lock(hashtext(tenant:account))`
  per account first; sweep expired reservations (reserved_at + ttl <= at);
  count state <> 'released' in each policy window (24h and 30 days from `at`);
  QuotaExceeded when a window is at its cap; then the duplicate check on the
  folded-text digest in the 30-day duplicate window; only then insert a
  `reserved` row (created_at = `at`, expires_at = at + ttl).
- confirm: repeatable with the same post (and publication_id); another post id
  is an error; a released reservation cannot be confirmed.
- release: repeatable; a confirmed reservation is never released.
- record_external: inserts a confirmed row (no-op when a non-released row with
  the same post already exists).
- mark_post_deleted: sets deleted_at, returns whether a row was marked; the
  post still counts.
- count_since: counts state <> 'released' with created_at >= since (deleted
  included), optional kinds filter.
- find_duplicate: same folded-text digest in the last `window`, state <>
  'released', newest first.
- quota_status: 24h used/limit/resets_at/near_limit, monthly posts and reads.
- quota_history: newest-first cursor page over `x_quota_entries`.
- record_read / reads_since: `x_quota_reads`.
- A failed read raises; nothing is ever treated as "quota is free".
- Times: `at` from the caller where the port has one, else the database's
  `now()`.

## Wiring

The option is a stub today. When every method above works, set
`status=Status.WIRED` on `x.api.quota.ledger_postgres` in `x/options.py` and run
`scripts/gen_catalog.py --write` (then --check). `tests/test_x_adapters.py`
already lists the adapter id in EXPECTED, so no change there is needed (its
wired set is computed from the option statuses).

## Open

- Concurrency test for reserve (two reservations at once for the last place)
  is written by hand in tests/test_x_ledger.py but cannot run here.
- Schema can only be verified against a real Postgres in January; the migration
  follows the 0001/0002/0003 pattern so the gates (tenant_id, RLS forced,
  tenant policy, tenant-leading index, documented tables, register matches
  migrations) should hold by reading.
