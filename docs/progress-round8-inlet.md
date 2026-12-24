# Round 8, the inlet

Findings 1, 5 and 8 of the review of `936b598`. Branch `r8-inlet`. New tests:
`tests/test_round8_inlet.py`. All three reproduced on GitHub before the repair
(run 51668273881: 12 failed, 5 passed; the 5 are the correct modules and cases).

## 1. A shared webhook address

**Was wrong.** Ambiguity was judged one key at a time, so two organisations each
took the same unnamed private message.

**Holds now** (`runtime/services/webhooks.py`). Every address is verified before
anything is stored, then items are handed out once (`_decide`). A single address
runs the same code with one proof.

`receive_shared`, path by path:

| Way | Conclusion |
|---|---|
| Unnamed message, unblock, failed send, event with no effect | Stored only when exactly one account of all the organisations verified. Otherwise nobody gets it; counted and logged once. |
| The same, while any secret is unreadable or a key could not be looked at | Nothing unnamed is given out; 503. |
| Unnamed deletion or block | Every account that verified, as before. Names are not copied for a block. |
| Named deletion or block, account in two organisations | Both. It only takes away. |
| Named message, unblock or failed send, account connected in two organisations | **Choice:** neither stores it, because the application's secret cannot say whose it is. Each still honours an opt-out in it, without the sender's names. A disconnected account does not count as a holder, so disconnecting settles it. |
| The same, one holder's secret unreadable or a key could not be looked at | 503, nothing of that item stored. |
| Named item for one organisation's account | As before. |
| `answer_delivery` | Made once per request, after everything is stored, under no organisation's address, and only when something was taken and no retry is asked. It used to be made per organisation and one was returned. It goes to the platform only. |
| `WEBHOOK_ANSWER` | A class constant: the same for all. |
| Challenge (GET, empty body, body challenge) | Unchanged. The first organisation that can prove it answers the platform; nothing is stored and no organisation sees another's answer. With one application secret the answers are identical. |
| `dropped` and `taken` | `dropped` now counts items that no account kept, by their place in the delivery, so a deletion taken twice no longer hides a dropped report. |
| Log lines | Counts and exception class names only. No organisation, account or text. |
| Status | 503 when any organisation could not take it; 401 only when none verified. A fault in one organisation's storing does not stop the others. |

Other ways to the same harm:

- `receive_webhook` (one key): one organisation, the same `_decide`.
- `Host.webhook(ctx, account_id, ...)`: the caller names the account, and an
  unnamed item is that account's. An operator who posts one application-wide URL
  to it for several accounts would reproduce the harm. Left as is: it is the
  caller's statement that the URL is that account's. **Open.**
- Polling: each account asks with its own credentials.

## 5. The first insert under a tombstone

**Was wrong.** No proof step inserted a new id under a `deleted` tombstone, and
a refusal by a unique constraint passed for protection.

**Holds now** (`testing/deletion.py`, `_first_insert`). For each content table:
a row for a new id goes in with no tombstone and must hold the words; it is then
rewritten out of the way of a unique index; the same insert for another new id
under a `deleted` tombstone must be refused or store no words. `deleted` is the
only kind the runtime writes (`store_sql`); the tombstone cannot be lifted, so
the control is a second id and not a lift.

**Open.** A person deletion names a user id, and the proof has no rule that
links a module's content row to a person.

## 8. The first poll

**Was wrong.** The check only polled with two made-up cursors.

**Holds now** (`testing/binding.py`, `_first_poll`). A wired polling `fetch_new`
is polled with no cursor through `Host.poll`, and the cursor it returns is kept
exactly. When `for_check` supplies `message_arrives(external_account_id) ->
external_id`, a message arrives after the first poll and another after an empty
poll, and both must come. A platform that keeps its own place passes with no
cursor, because the behaviour is what is judged. Without `message_arrives` the
check prints, in both languages, that this was not proved.

Contract change for module authors, in both guides: the optional `for_check` key
`message_arrives`, and the new problem `first_poll_lost_a_message`.

**Open.** A module without `message_arrives` (the starter's `fetch_new` is a
stub; the Mastodon and Bluesky examples supply none) can still lose everything;
it is only told that it was not proved. The check does not prove that a first
poll returns no old message.
