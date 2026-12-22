# Send records: what is stored after a send stays true

Branch `send-records`, from 5cbd22d. 2026-12-22. One record for five faults a
reviewer showed with real Postgres. All five reproduced; each has a test in
`tests/test_send_records.py`.

## Built

| Commit | What |
| --- | --- |
| 335c145 | `executed_at` asks for a done, published effect of the request's own draft, version and digest, not whether it still permits. A fault while recording is logged, never a failed send. |
| 1412288 | The worker asks `reconcile` about stale running, pending and unknown sends. A run is not ended against an unsettled journal row. |
| 7712fbf | A reconciliation records the execution in its own transaction; each pass records any done send left unrecorded. |
| f13a554 | A recovered send that the approval no longer permits is refused, with the reason. |
| d67fb68 | `reply_now` and `send_private` are refused while a waiting run holds the interaction. |
| (this one) | Every crash point, and two workers at once. |

New migrations: conversations 0010, effects 0006 and 0007, events 0006,
flows 0006 (table `flow_reconciliations`, in the table register, the catalogue
and the list of tables with no API), governor 0014 and 0015.

## Choices

- Each send is asked about eight times; the wait is 30 s, doubling to an hour;
  each call has 30 s. Constants in `runtime/services/host.py`.
- The first answer "cannot tell" already moves the run to `unknown`. Asking
  goes on. A later answer moves it to done or refused. Staff are told when the
  eighth answer is still "cannot tell".
- Staff are told through outbox events: `flows.run_unknown` and
  `flows.run_refused`, with `reason_en` and `reason_ar`. No card is sent, and
  no screen reads these events yet.
- Only sends of flows are asked about (they hold an answer slot). Channel
  cards are not.
- An execution needs a draft. A request with no draft is never marked executed.

## Not done, known debts

- An automatic send with no approval writes its run after the send. A worker
  that dies between leaves the journal and the publication right, and no run
  row. The effect is still reconciled.
- `Host.settle` still has no route or command for a person. After the eighth
  answer a person can look, but cannot record what they found
  (`effects.resolve_by_person` is a stub).
- Every real adapter's `reconcile` raises `NotWired`, so on a real platform a
  lost send ends with a person after eight tries.
- `docs/09-progress.md` and `docs/05-options-catalog.md` are not edited.

## Where the next agent picks up

1. Show the two events to staff.
2. Wire `effects.resolve_by_person`.
3. Store the automatic send's run before the send.
