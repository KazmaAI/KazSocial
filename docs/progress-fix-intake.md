# Branch fix-intake: intake and worker faults

From `5cbd22d`, not pushed. The tests are
[tests/test_intake_worker_faults.py](../tests/test_intake_worker_faults.py)
(39). No migration, no new table, no option changed.

## Settled

1. A profile that cannot be read raises. `operation_open` answered False, the
   host released the private text and marked the work done.
2. A webhook that could not be stored raises. Both guides say so.
3. One queued task per organisation. After its place a unit checks stop and
   the retry time again. Due times are read by the pass that finishes last,
   and not while stopping.
4. A failing `tenants()` read keeps the known organisations, backs off 5 to
   300 s, logs the type only, and leaves no unretrieved exception.
5. One item, and one pass of completion work, have a deadline of 300 s
   (`Host(item_deadline_s=...)`, at most 3600). A cut-off send stays `running`
   in the journal under the same key and is not sent again. Proven with a fake
   journal and with the real flows, governor and journal.
6. Due accounts join the back of the organisation's queue at every unit, and a
   unit that did not run goes to the back, once.
7. NUL is removed from every received string in `store_sql`, the one place all
   routes write. An unstorable item is recorded without its text, its work
   `failed` with `unreadable_item`.

Found while testing:

- A stop cancelled each unit twice (`gather` raises at its first cancelled
  child), which left a claim held until its lease ended.
- The drain took `conversations.person.unreadable` for a lasting refusal and
  released the text. The claim now goes back with a retry.

A test that changed: `test_a_failed_intake_write_leaves_no_person_or_thread`
forced its failed write with a NUL byte. It uses a temporary trigger now; the
assertions are the same.

## Callers of `operation_open` and `account_open`

| Caller | On a read error now |
|---|---|
| `Host._operational` from `poll` | raises; the cursor stays |
| `Host._operational` from `webhook` | raises; the route answers 503 |
| `Host.account_open` from `Host._hand` | raises; the drain gives the claim back with a retry |
| `Host.account_open` from `RuntimeWorker._run_unit` | raises; the organisation backs off |
| `ApprovalDesk._open` (channels) | raises: `receive` is not accepted; a card is not sent and is retried |
| `Governor.check_feature` | raises; no decision and no permit, so nothing is sent |
| `FlowService._outward_open` | catches it and refuses the send (see Open) |

`operation_open_in` already raised.

## Broad excepts in runtime, profiles, conversations and channels

| Where | Decision |
|---|---|
| `profiles.operation_open` | removed |
| `Host.drain`, `except Exception` | kept: the claim goes back with a retry |
| `Host.drain`, `except PolicyRefused` | changed for the unreadable person only |
| `Host._renew` | kept: a renewal that cannot be told is a lost claim, so the item stops |
| `RuntimeWorker._guarded`, `_serve`, `_earliest_due`, `_run` | kept: they back off and log the type |
| `RuntimeWorker._housekeep` | kept: its own back-off |
| `ApprovalDesk._open`, the connection status read | **not fixed**, see Open |
| `ApprovalDesk._require_clear` | kept: it fails closed as a stop switch |
| `ApprovalDesk._may_review` | **not fixed**, see Open |

`conversations` has no broad except.

## Open, in files this branch may not touch

The first three are from reading the code, not reproduced.

- `channels/services/desk.py`, `_open`: a failed read of the connection's
  status returns False, so `receive` drops a staff webhook with success.
  `_webhook_secret` does the same for a `ConfigError` from the vault.
- `channels/services/desk.py`, `_may_review`: a failed read skips a reviewer
  as if not eligible.
- `governor/services/decide.py`: a step that cannot read (the account, an
  option) answers deny, and `flows` takes a deny for a lasting refusal: it
  records a refused run and releases the inbound text. The same erasure as
  item 1, on another path. `flows._outward_open` and `_final_gate` also turn a
  read error into a refused send.

## Limits

- A hand that swallows its cancellation is still waited for: its claim is never
  given back while it runs.
- An unregistered kind, a visibility that is not the port's type, and another
  account or network still refuse the whole batch (Second 32). An adapter that
  keeps reporting one holds its account.
- An unreadable item's text is dropped, so an opt-out inside it is not read.
- A retried item drafts again before the journal refuses a second send.
- An item that fails eight times stays `failed`; nothing lists those yet.
- While one pass waits on a long unit, another organisation's timed retry waits
  for the next wake or progress (as before this branch).
