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

## The second attack

A second review of the repair (thirteen findings, two medium, one low). Each was
read in the code and each holds. No new proof or mechanism was added.

| # | Holds now |
|---|---|
| 1 | A column a `CHECK` or an enum limits keeps its value when every unique key that holds it differs anyway. |
| 2 | After a protected insert, every row with that tenant, account and external id is read, and the row's own id. |
| 3 | A refused sign-in is reported at the strictest setting too. |
| 4 | `receive` is watched through a wrapper. Nothing is assigned on the adapter, and `config` is always restored. |
| 5 | `Any` and an annotation `isinstance` cannot take are not judged. |
| 6 | Each proof counts its own values. |
| 7 | psql failing without `ERROR:` leaves the table unproved. It is never taken as a refusal. |
| 8 | A unique integer, date or time is counted past the largest one there. |
| 9 | Each send that should pass has its own permit, templates included. |
| 10 | Not bounded. The guides say a module that never answers hangs the check. |
| 11 | A signed delivery that is stored and then answered other than 2xx is `intake_did_not_complete`. |
| 12 | The guides claim the return type of methods that are not pure, only. |
| 13 | Two arrivals with one id are said to be unproved (`repeated_arrival_note`). |
| medium | A caller that passes no `unproved` list gets the sentence as a problem. |
| low | `No problems.` is the last line again; what is not proved is printed before it. |

## Still open

- Findings 2, 4 and 7 of `codex19a`, above.
- One proof numbers the values of all its tables, so after about six ordinary
  tables a later `varchar(1)` column is said to be unproved.
- A permit still lives 20 seconds of real time: a machine stopped for longer
  between the permit and the send fails a correct module.
- A module that never answers, or a Docker or psql process that stalls, hangs
  the check.
- A pure method with no check of its own, such as `answer_delivery`, can return
  the wrong type and pass.
- Where a unique key holds the external id and only closed values beside it, the
  second copy of the same external id is refused by that key. The insert under a
  new id is what proves the trigger there.
- A simulator that repeats an arrival id can still hide a lost message; the
  check says so. `tests/test_round8_inlet.py` `_ARRIVES` repeats `m1` and was
  left as it is.
