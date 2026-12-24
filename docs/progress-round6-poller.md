# Round 6: the poller (findings 15, 16, 17, 18, 21)

Branch `r6-poller`. Tests: `tests/test_round6_poller.py`.

## What was wrong, and what holds now

**15. The limit of 64 polls was not enforced.** The poller looked at the count
before it awaited a claim of up to 20 accounts, and claims run at once. Now a
claim reserves its places before it awaits anything and passes that number to
the claim query. The free places are split between the organisations waiting,
the one that has waited longest goes first, and with more than one organisation
none runs more than 48 polls.

**16. An adapter's own database work was outside the poller's share.** Every
transaction a poll starts now takes one of the poller's turns at the point
where a connection leaves the pool (`storage.ports.connections_limited` and
`connection_gate`, entered by `PostgresDatabase`). The module author writes
nothing. A context that already holds a turn, and a child task of it, takes no
second one, so nothing waits for itself. Queuing for it is not a failure of
the account.

**17. A lost final write let the platform be asked too soon.** The claim now
sets `next_poll_at` a whole interval away before anything is asked.
`finish_poll` sets the real time. A poll that got no turn at the database, or
was stopped before it got one, is set to run again soon.

**18. One bad `POLL_INTERVAL_S` stopped all polling.** It must be a number from
0 to 86400 (or be absent). The module check refuses it (`poll_interval`), the
start refuses it (`PollIntervalError`), and at run time only that network is
left out.

**21. The Bluesky example kept a copy of erased words.** Migration
`0003_no_text_copy.sql` drops `bluesky_notes.body`, the trigger that guarded
it and the lock only those two used. The note still says which post was ours;
the deletion trigger sets `cleared_at`.

## Contracts that changed

- `POLL_INTERVAL_S`: the range above. A string such as `"900"` is now refused.
- A `DatabasePort` adapter enters `connection_gate()` around each connection it
  takes from its pool.
- `Host.claim_polls` and the store's `claim_due_polls` take each network's
  interval and a limit.

## Choices

- The worker that dies between a claim and the request also waits the whole
  interval. A separate "about to ask" write would shorten that; it was not
  needed.

## Still open

- A rate limit's `not_before` is lost with a failed final write: the account
  then waits its interval, not the longer time the platform named.
- A transaction an adapter runs in a task it made outside the poll, or on its
  own database connection, is not counted.
- A Bluesky install that already holds notes loses their text when 0003 runs,
  which is the intent.
