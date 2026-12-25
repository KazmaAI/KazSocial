# Audience memory in Postgres (branch memory-core)

Nothing here has run against a database, and no test has run. The new test file
collects (31 tests). Both generators pass `--check`.

## Built

- `memory.store.postgres`: every port of the store, including the erasure port
  (`adapters/store_*.py`, called from `adapters/postgres.py`).
- The two sensitive-trait guards, and the services for extraction, attribution,
  writing, recall, summaries, forgetting, export, quality, retention, entities
  and notes.
- Migrations: conversations `0052_memory_reads.sql`, privacy
  `0005_consent_in_force.sql`, memory `0004_consent_and_locks.sql`.
- The memory module now requires `security` (the cipher port).

## What holds

- A write takes the tenant's shared advisory lock, then checks the person,
  consent, restriction, deleted content and the forget ledger in that
  transaction. An erasure takes the lock alone.
- Consent: `audience_memory`; private words also need `store_private_text` and
  no opt-out. Withdrawal erases at commit, by a deferred trigger.
- Words said before the last withdrawal are not filed again.
- Every read is scoped to the tenant, the person and consent.
- A sensitive trait is refused or cut before storing.
- No memory text is logged.

## Choices

- A forget of a person is permanent: new consent does not bring them back.
- Rows under a legal hold are restricted and the ledger entry stays pending.
  A network deletion does not wait for a hold.
- A person is never matched by name. Entity resolution is exact match only.

## Still stubs

- `memory.audience.see`: consent cannot be checked in the transaction that
  stores the person, which belongs to conversations.
- `memory.audience.list` and `.handles`: conversations' methods are stubs.
- `memory.entities.merge_review`: the store does it; the service has no option
  of its own for deciding.
- `memory.export.file`: not every format can be written.
- `memory.store.in_memory`, `memory.graph.apache_age`: untouched.

## Still open

- Run the migrations and the tests.
- Forgetting by words needs the cipher wired. Retention, holds and receipts
  need the privacy store wired; without it no receipt is written.
- `memory.forgotten` is not raised: there is no events port.
- `converge` re-applies network deletions, also one the network later lifted.
- A summary is refused when the app clock and the database clock differ enough
  to change what it counted.
- The migration numbers may collide with another branch's.
- The contract test's floor of 250 stubs has little room left: 47 memory
  methods stopped being stubs.
