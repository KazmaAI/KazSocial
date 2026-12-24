# Gaps: receiving (branch gaps-p)

Base: 2e30a29. Tests: `tests/test_gaps_receive.py`.

## Built

- **P1, polling runs by itself.** `runtime.services.poller.Poller`, started and
  stopped by the worker. `conv_poll_schedule` (migration 0035) holds each
  account's next time, claim and failure count, by the database's clock.
  `RuntimeNeeds.poll_s` (`runtime.poll.interval_s`, default 60, floor 10) and
  `poll_deadline_s` (60). An adapter may declare a longer `POLL_INTERVAL_S`.
- **P2, a deleted person.** `EventEffect.DELETES_PERSON`, migration 0034.
- **P3, opting out in public.** A public message addressed to the account.

## Choices

- Receiving ignores the stop switch, as `Host.poll` did.
- A suspended organisation is not polled and is looked at again after a minute.
  A module that is off is claimed and `Host.poll` returns without fetching.
- Only the running loop polls; `pass_once` does not.
- A claim cancelled by `stop()` is given back with the normal interval, so the
  platform is not asked again at once.
- A report of a deleted person is compared with the platform's own times. It is
  not clamped to the database's clock.
- An opted-out person who is deleted keeps their row and network id, with no
  name. That id is what the opt-out is held by.
- A person who returns after a deletion is recognised by a newer message only.

## Limits

- The keyed digest of a person (`PeopleService.subject_digest`) is not wired:
  intake sets no `subject_key_hash`, so an opt-out survives through the kept row.
- The X module's compliance service is a stub; nothing in it reports a deleted
  person yet. An adapter must declare the kind.
- At most 20 accounts of one organisation are claimed at once; the rest follow
  on the next look.
- A new account is first polled within the worker's idle check.

## A test that changed

`test_gap_events.py::test_what_is_not_an_opt_out_records_none`: its public case
was a mention saying "stop", which P3 now takes as an opt-out. The case is now a
public reply that is not addressed to the account.
