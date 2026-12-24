# Round 9, the module check

Findings 2, 3, 4, 7, 8 and 9 of `codex19a` and 12 and 13 of `codex19b`, review
of `36ef485`. Branch `r9-check`. New tests: `tests/test_round9_check.py`.
**Nothing was run**: no tests, no database, no check command (the owner's
order). Compiled, imported, both generators `--check` and
`pytest --collect-only` pass. All of it was judged by reading.

## Not repaired by the check

**Findings 2, 4 and 7 of `codex19a` are open in the check.** A first repair
watched requests, ended permits during waits and raced two database sessions.
A second review showed that each had to guess (which request is the delivery,
did the two writes overlap), so it refused correct modules and passed faulty
ones. It was taken out. The harm is to be stopped by the core at run time,
which is separate work. Until then the check says, after a clean result and in
both guides, that it does not prove: that a send leaves once, that the permit
is looked at again after a wait, that two writes at once are safe, and who a
message is for when the fixture does not say. A person other than the author
reviews those.

## What holds now

| Finding | Was | Holds now |
|---|---|---|
| 3 | Only one account's pair was looked at. | Nothing may be stored under an account whose secret did not sign, in either delivery. An item with no account, other than a taking-away, is said to be unproved, not refused. The account a named item reaches is the core's (`runtime/services/webhooks.py`, `_decide`). |
| 8, b12 | A wired first poll raising `NotWired` passed; an earlier id stood for a later arrival. | `NotWired`, `CredentialsRefused` and `ConsentWithdrawn` from a wired intake are `intake_did_not_complete`. Only what that poll stored counts. A stream is not driven. |
| 9 | The adapter's own return annotation decided. | The port's annotation decides, and a wired `tuple[Record, ...]` holds that record. |
| b13 | A `BEFORE INSERT` trigger returning `NULL` read as accepted text. | No row is a refusal. A value on two lines is read as a value. Ids are distinct within the column's width; a column too narrow is said, not failed. |

Also: `x.network.fetch_new` is a declared stub (the mentions service polls X),
and the sign-in stand-in takes what the port takes. If the port gains `erase`,
the stand-in gains it at the merge.

## The built-in networks, traced by hand

`test_every_network_module_matches_the_contract`: X's class option is wired;
its `fetch_new` now has its own stub option, so `NotWired` from it is not an
intake failure and no first poll is made. Its `verify_webhook` and `receive`
belong to a polling network, so no signed intake runs. Instagram, Messenger and
WhatsApp are stubs by their class option, so nothing here reaches them.

## The shipped examples and starters

LINE names the account on its signed event. Bluesky's poll runs against the
stand-ins and raises none of the three. Mastodon, the place starter, Slack,
Discord and the desk starter have nothing newly reached that refuses them.

## Still open

- Findings 2, 4 and 7, above.
- A simulator that repeats an arrival id can still hide a lost message.
  `tests/test_round8_inlet.py` `_ARRIVES` repeats `m1`; it was left as it is.
