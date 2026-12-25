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

## Privacy, the first version

Built: the Postgres store (consent, holds, retention, requests, receipts), the
consent, request, hold and retention services, the words that give and withdraw
consent (`privacy/words.py`), `conversations.erasure.subjects`, the jobs
`privacy.retention` and `memory.converge`, and a blind index in the envelope
cipher, derived from the master key. Migrations: conversations `0054`, privacy
`0006`, memory `0005`. `converge` no longer applies a deletion the network
lifted after it was recorded. Nothing has run.

A subject of the audience is `<network>:<their id on it>`.

Still to do by the composition:

- `privacy.store.postgres` config: `database`, `digest`
  (`ConversationSubjects.digest`), `audit` when there is one.
- `conversations.erasure.subjects` config: `database`, `cipher`.
- `memory.store.postgres` config: `database`, `cipher`, `people`.
- `secrets.envelope.aes_gcm` needs the master key for the blind index.
- Parts for the jobs: `privacy_retention` (RetentionService), `memory_forget`
  (ForgetService).
- `DataSubjectService` erasers: memory's store, `ConversationSubjects`,
  knowledge and flows.
- Call `ConsentService.answer` for each incoming private message, with the ids
  of the sent question and the reply, and `read_request` for a request about
  their data. Send `words.question()` through the normal send path.

Open:

- Knowledge's and flows' erasers are stubs; moderation and drafts have none.
  A request says it did not reach a stub.
- A person gets their digest when consent is asked about them. A second
  connected account's row has none until the next time.
- Changing the master key changes every digest: all consents stop counting.
- The audit log is a stub, so no audit entry is written yet.
- A request's answer time is 30 days, not read from the law profile.
- A deletion request by a member needs `dsr.manage`; what a member may read of
  holds, rules and consents is for the API to decide.
- `tests/test_profiles.py`: the government profile has no stub left, so its
  table of unwired options is empty.
