# Round 9, the inlet

Findings 1, 2, 10 and 11 of the review of `36ef485`. Branch `r9-inlet`. New
tests: `tests/test_round9_inlet.py`, committed before the repair. **Nothing was
run** (no tests on this PC and no GitHub minutes): all four findings are
confirmed by reading only, and the tests were traced by hand.

## 1. A suspended organisation dropped out of the count

**Was wrong.** A key that did not open was skipped, so the only other account
that verified took a message that might be the skipped organisation's.

**Holds now** (`runtime/services/webhooks.py`). `receive_shared` remembers that
a key did not open (`shut`): organisation suspended, address closed or unknown,
no account on it, a network that takes no webhook, or a body that only that
network reads as a challenge. An unnamed report other than a deletion or a block
is then given to nobody: counted as dropped, logged without key or organisation,
answered 200. Named reports go as before. A key that raises is still `lost`
(503).

| Way a holder could leave the count | Now |
|---|---|
| Suspended, closed, no accounts, guard off | `shut`: nothing unnamed is given out |
| Unreadable secret, or not checked in time | as unreadable: 503 |
| Disconnected account on the address | still counted, as before |
| Account whose secret did not sign | not counted: the signature says it is another application's |
| Account of another network | counted; an address serves one network |

## 2. An unnamed request to stop was discarded

**Was wrong.** A dropped or held unnamed message never reached `_withdrawals`.

**Holds now.** Such a message goes to `proof.said` of every account that
verified (`_say`), with no handle or name. No word is stored. A new person is
stored as the platform's id with `never_reply`. The same is done while a secret
is unreadable or late, and for a named message held back for that reason. There
the edit time is removed, because applying the edit would withdraw the words the
retry is meant to store. A storing that waits no longer delays it: withdrawals
now run before the messages of an organisation are taken.

A single verified account takes the message, and its own path honours the stop.

## 10. One organisation's wait held up the rest

**Holds now.** Addresses are verified side by side, then organisations stored
side by side. Each has its own limit: 10 seconds to read an address, 10 to check
its accounts' signatures, 20 to store. An account not checked in time counts as
unread, so only the names it holds wait with it. A storing that is cut off is
503; each account's messages are one transaction, and every withdrawal can be
repeated. The GET challenge is bounded the same way.

An address whose *reading* does not end is still `lost`: what it holds is not
known, so named messages wait too, as round 8 chose.

## 11. One clearing could starve the rest

**Holds now.** `composition._Clearings` gives each job 30 seconds, and
`Host.apply_content_limits` gives each network 30 seconds, one after another.
The worker's limit on a whole run is raised to cover them all, so it does not
cut off the later ones.

## Still open

- **A suspended organisation hears nothing.** A request to stop that reaches the
  shared address while it is suspended, named or not, is not recorded for it,
  and the answer is 200. Its waiting replies can leave after it is active again.
- **A named message for an account two organisations hold, one of them
  suspended,** goes to the open one. It holds that account connected, and the
  brief kept named messages moving.
- **A secret changed on the platform and not yet in one vault** looks like
  another application's, so that account is not counted.
- **Inside `erase_due`** (`store_sql.py`, the other builder's file) accounts are
  still erased one after another with no limit each: one that always waits is
  cut off with the job and keeps the later accounts waiting. It needs a limit per
  account there, or a rotated start.
- A network's own clearing takes the same rows first on each run, so one locked
  row can hold back that network (not the others).
