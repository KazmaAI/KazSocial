# later-7

Four repairs from the full run. No gate, test or list was loosened.

## What was built

- A module's declared address is read into a name, then returned. The check no longer reads that return as an uncoded sentence.
- `tests/test_diagnostics.py`: 5 passed.
- Purges take one installation-wide transaction lock, `hashtextextended('kazsocial.purge', 0)`, before `kazsocial_access_lock`, `kazsocial_locked_tenant` and every table lock. `kazsocial_begin_purge` does not take it. Two purges were deadlocking because `array_agg` of triggers has no order and `ALTER TABLE ... DISABLE TRIGGER` takes `ShareRowExclusiveLock` until commit.
- Without that lock, `test_a_purge_waits_for_the_installation_lock_and_locks_no_table` failed: the purge finished and did not wait. With it, the purge waits and holds no public table. `test_two_purges_at_once`: 15 of 15 passed.
- `departure.ask` sends one statement, `kazsocial_send_stopped`. The resume loop's `look` calls `advance_approvals` (whose last read is `kazsocial_claim_approval_closures`) on another task when the question outlasts one second, and the note was hearing every task. The note now counts the asking task and a task it starts. A second statement on that path still fails the assertion. A statement from a task already running does not. Those three tests passed.

## What holds

- The structure rules checked 26 and named none of the address change.

## Still open

- Tests that install into the shared environment still share it.
