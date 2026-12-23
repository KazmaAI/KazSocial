# Round 4: the worker (findings 11 and 12)

## What was wrong

- **11.** An organisation ran one unit at a time, and each unit resumed the
  organisation's completed approvals before it drained one account. A platform
  that did not answer, in either step, held every other account of the
  organisation for up to the item deadline (300 s). A resume that failed also
  set the whole organisation aside.
- **12.** The worker chose its next pass by awaiting each organisation's due
  time in turn, with no limit, and waited for running units with no clock. One
  stalled read kept another organisation's retry from starting.

## What holds now

- One organisation still runs one unit at a time while its units move. A unit
  that has run for 1 s gets another beside it: within about 1 s for work that
  woke the worker, within 5 s for work another process stored. One
  organisation has at most `units - 1` units (at least two).
- An account is never in two units. Completed approvals are resumed by one task
  at a time for an organisation, with the item deadline, and intake waits at
  most 1 s for it.
- A failing account, a failing resume and a narrow stop switch (account,
  workspace, kind of action) each wait alone. A tenant-wide switch, a
  suspension and a store that could not be read still hold the organisation,
  and so does a resume that ends that way: nothing is taken in or sent on a
  missing answer. A read that only hangs does not hold intake.
- Each organisation's due time is read at the end of its own unit, outside the
  unit places. Choosing the next pass reads nothing. A clock of its own serves
  what falls due while another unit hangs, and looks at storage in full every
  idle check.
- The reads the worker makes (organisations, suspended, due accounts, account
  open, due time) have a 30 s limit.
- A block or a wait that ended is dropped, so it does not cause a pass every
  second.

One test changed: `test_a_timed_out_housekeeping_is_a_failure_and_retries_later`
now takes the run's task from inside the run. A 10 ms limit can end before the
pass returns. Its assertions are the same.

## Looked at, and left as it is

- `Host.drain` handles one account's items in turn, so it holds only that
  account.
- `Host.reconcile_due` asks about its sends at once, each with its own limit,
  one run for an organisation (`tests/test_reconcile_beside.py`).

## Not done

- Inside one resume, the flows module handles approvals and cards in turn. A
  hanging send of one platform's approved reply still delays the organisation's
  other approved replies, up to the item deadline. The fix is in
  `flows`, not in `runtime`.
- With `runtime.worker.units = 1`, one hanging unit holds the only place until
  its deadline. An organisation with `units - 1` hanging accounts makes its
  other accounts wait, and `units` or more stalled organisations fill every
  place, in both cases until a deadline ends.
- Asking about unsettled sends and housekeeping share their places across
  organisations. Enough hanging organisations to fill them delay the others
  until the run's limit (60 s and 30 s).

## Checked

- The read-fault sweep failed once, in
  `automatic-private-reply-part5of8`: a reply left after the first injected
  fault on the keep's profile lock. It did not reproduce: the same code passed
  that part five more times, and all 24 parts passed. The unchanged worker was
  run on that part once, and passed. The cause is not known. A first round that
  did not send, with the computer loaded, would fail the test this way.
