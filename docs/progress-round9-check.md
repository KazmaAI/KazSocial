# Round 9, the module check

Findings 2, 3, 4, 7, 8 and 9 of `codex19a` and 12 and 13 of `codex19b`, review
of `36ef485`. Branch `r9-check`. New tests: `tests/test_round9_check.py` (21),
committed before the repair. **Nothing was run**: no tests, no database, no
check command (the owner's order). Compiled, imported, both generators
`--check` and `pytest --collect-only` pass. All of it was judged by reading.

## What was wrong, and what holds now

| Finding | Was | Holds now |
|---|---|---|
| 2 | One permitted send could deliver twice. | `testing/sends.py` calls each wired action again on a fresh adapter and counts the requests through `http` that carry the approved text: each once (`delivered_more_than_once`), and none again after one got no answer (`sent_again_after_no_answer`). |
| 4 | A permit that ended during a wait was never tried. | The permit is ended at each wait in turn (lent stand-ins, `for_check` objects, other requests), up to 25. A request with the text after that is refused (`sent_after_the_permit_ended`). |
| 3 | Only the first account's pair was looked at. | Every stored pair counts. A parser that names no account, with the account in the signed body, is refused (`signed_event_names_no_account`); with it not in the body, the check says what was not proved. |
| 7 | Two writes at once were never tried. | A copy and its `deleted` tombstone run from two `dblink` sessions, in both orders, judged by what is left (`writes_passed_each_other`). |
| 8, b12 | A wired first poll raising `NotWired` passed; an earlier id stood for a later arrival. | `NotWired` from a wired intake is `intake_did_not_complete`. Only what that poll stored counts. |
| 9 | The adapter's own return annotation decided. | The port's annotation decides. |
| b13 | A `BEFORE INSERT` trigger returning `NULL` read as accepted text. | No row is a refusal. |

Other paths to the same harm: templates sent by `send_private`
(`_template_sends`) are not put through the send proof; they use the same
method, so the same lines. Channel adapters are not covered at all.

## A sign-in refused during intake

`_Conversations.require_sign_in` takes what the host passes (`connected_at`,
`withdrawn`, `erase`). A wired intake that loses its sign-in in the ordinary
pass or the first poll is `intake_did_not_complete`; `Host.poll` returns
normally, so it passed before. The strict pass stays exempt. LINE's intake is a
webhook and reads no token; Bluesky's poll raises neither against the
stand-ins; the other examples have no wired intake.

## The shipped modules, traced by hand

- LINE: its second `covered()` follows the token read and the POST follows at
  once; one POST; a timeout returns `UNKNOWN`. Its signed event names the
  account. No copy table.
- Bluesky: `_covers` again after the rate count, then the request. No content
  column after migration 0003. No `message_arrives`, said as before.
- Mastodon and the place starter: no wired send, so no send proof. Both
  migrations take the content lock in both triggers.
- Slack, Discord, the desk starter: channels; only finding 9 reaches them, and
  none declares a return annotation.
- X: `for_check` supplies `api`, not `http`, so the check now says that its
  sends were not proved. Instagram, Messenger, WhatsApp: nothing new applies.

## Still open

- The send proof does not see: a wait outside the stand-ins; a method the
  adapter kept before it was watched; compressed, encrypted or split text; a
  later step without the text; two different requests that each deliver; the
  recipient; channels.
- Two sends that differ only in a value count as the same, except the values of
  `query`, `operationName`, `method` and `action`. A preparatory request with
  the text needs its own path, field names or operation.
- The permit lapse changes the permit object the method was given: an adapter
  that copied the deadline before its wait and compares the copy is refused.
- A request with the text sent elsewhere after the delivery (a mirror, an
  archive) is taken for the delivery, so a wait between the two is judged.
- The two-session proof needs `dblink` and a local connection without a
  password. It covers one insert per table, not an update of an existing row.
  Where it cannot run it says so, and its two tests here would then fail.
- A simulator that repeats an arrival id can still hide a lost message from the
  check. `tests/test_round8_inlet.py` `_ARRIVES` repeats `m1`; it still passes
  and was left as it is.
- Tests that count requests across a whole check run on a module-level
  simulator now see more calls. None was found by reading.
