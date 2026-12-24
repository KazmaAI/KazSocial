# Round 9, the inlet

Findings 1, 2, 10 and 11 of the review of `36ef485`, and the attack on the first
repair (`6358ad2`), which decided whose a report was from which secrets happened
to verify. Branch `r9-inlet`. Tests: `tests/test_round9_inlet.py`. **Nothing was
run** (no tests on this PC and no GitHub minutes): everything here is confirmed
by reading only.

## What holds now

**One holder.** A platform account (network and platform account id) is held by
one organisation. `conv_account_holders` (a digest, tenant row security forced,
unique among the uncontested) is kept by a trigger on `conv_accounts`
(`0045_one_holder.sql`), in the transaction of the save, so every writer is
covered. A second connect is refused in both languages, naming nobody.
`needs_reauth`, `restricted` and a suspended organisation still hold;
`disconnected` does not. An upgrade marks both of two holders contested: neither
holds, the start logs the count, and the one left after a disconnect holds.

**A named report** goes to the holder, when that account's own secret verified.
`webhooks._holders` asks each organisation at the URL, as itself. It is sent
again (503) only when the holder could not be read: a secret of a holding
account, the holder lookup, or a whole address. A disconnected account on the
address still honours what is withdrawn when no organisation there holds the
name.

**An unnamed report** other than a deletion or a block is stored only when the
URL serves one key, the address has one account and it verified. Otherwise
nobody stores it, and `record_stop` (`store_holders.py`) records a common
opt-out word for each verified account: the sender's id and `never_reply`, no
organisation's words, no edit id, no retraction, no row about a message.

**Suspended.** `kazsocial_route_suspended` (`0009_suspended_route.sql`) finds
the organisation. Its accounts verify; what is taken goes through `_take`, which
reads the status again and only forgets (deletions, blocks, failed sends, stops,
edit retractions). No message is stored, no challenge is answered, nothing is
sent (dispatch already refuses a suspended organisation). With nothing
withdrawn the answer is 401.

**Time.** Verification and storage are per account, side by side, four at a time
for one request, each with its own limit. Within an account the reports are
taken first, then the refused ones withdraw. Requests to stop from unnamed
reports run beside the storing. A proved challenge answers at once. `receive`
and `answer_delivery` are bounded. What was stored is counted when something
else times out.

**Housekeeping.** Each clearing job and each network's content limit has 30
seconds, and the worker's limit on a run covers them all. `CONTENT_MAX_AGE` is
refused only when it is not above zero.

## Tests changed, and why

- `conftest.py`: an autouse fixture empties `conv_account_holders` before each
  test that uses `ready`. A module's tests share a database and reuse made-up
  platform ids; one holder per installation would refuse them.
- `test_inbound_events.py`, `test_interaction_listing.py`,
  `test_schema_postgres.py`: tests that need one platform id in two
  organisations empty the table between the two.
- `test_gap_webhook.py`: the other organisation's account has another id.
- `test_round8_inlet.py`: one verified account of two keys no longer takes an
  unnamed message; the held-back case sends a request to stop; the test of two
  holders is replaced in round 9's file (a second holder cannot be connected).
- `test_round5_intake.py`: two accounts at one address no longer take an
  unnamed message.

## Still open

- **A contested account gets nothing**, deletions and stops included, until one
  organisation disconnects it. That is the rule; the start says how many.
- **A disconnected account whose id another organisation now holds** does not
  get later deletions when both are at one URL: the report goes to the holder.
- **Unnamed edits** reach a stored message only at a URL with one key and one
  account. A platform whose adapter cannot name the account needs that.
- **A refused connect** may leave what the adapter stored before `save_account`
  (a token in that organisation's own vault).
- **Connecting and disconnecting** reads every organisation once (forced row
  security hides the others'), so it grows with their number.
- **Inside `erase_due`** (`store_sql.py`, the other builder's file) accounts are
  still erased one after another with no limit each.
- A network's own clearing takes the same rows first on each run.
