# Round 6b: the inlet (conversations and runtime)

Tests: `tests/test_round6b_inlet.py`. All findings reproduced: on the
unrepaired code 26 of its 27 tests failed (run 51610867404); the one that passed
is the guard that a message which only names the account opts nobody out.

## What was wrong, and what holds now

- **intake-4.** A private message that opened with the account's handle
  ("@account stop") was no opt-out. The handles it opens with are now passed
  over in private messages too.
- **intake-5.** The poller set an organisation's next look from the claim, so a
  poll that finished with a shorter wait was looked at late. The earlier time
  now stands.
- **intake-6.** An organisation that was no longer served kept a past time in
  the poller, which then never rested. It is forgotten.
- **intake-7.** Work whose account or module closed between the claim and the
  handoff was marked done. It goes back to wait, not counted as an attempt.
- **Edit ids (STUCK 5).** `ReceivedInteraction.edit_external_id`, table
  `conv_edit_ids` (migration 0038). A deletion that names any edit of a message,
  in any order of arrival, clears the message like a deletion of it. Another
  person's edit records no id.
- **Unreadable messages (STUCK 6).** `ReceivedInteraction.unreadable` and
  `Interaction.unreadable`. No words are kept, no flow runs, no model is given it
  (`flows.unreadable`).
- **Refused credentials (STUCK 10).** `CredentialsRefused`,
  `ConversationStorePort.require_sign_in`, `Host.sign_in_needed`. The account
  becomes `needs_reauth` once, only for the sign-in that was refused. It is not
  polled, sent for or asked about. Messages, approved replies and open
  reconciliations wait; a webhook still stores what arrives.

Both developer guides describe the last three.

## After the review

The six new tests failed on the code above (run 51615443023: 6 failed, 27
passed).

- Two edits that name each other, then a deletion, recursed until the whole
  batch rolled back, on every later read. Each id is now deleted once.
- An ask that met a refused sign-in was counted. On the last attempt the send
  was given up after the new sign-in without being asked. The attempt is given
  back (`flow_reconciliations.attempts`), also when the account is found waiting
  for a sign-in. The wait already set for the next ask stays, at most an hour.
- An unreadable message later read with no words stayed unreadable.
- A deletion by an edit's id, and an edit of a message that is not taken in,
  locked the edit's id before the message's. An edit now holds both ids at once,
  and a deletion looks up its messages first: all are locked in one order. A row written between the lookup
  and the lock is still locked late; the database then ends one of the two
  writers and it is repeated.
- The comment on the held-send detail describes its own constant again.
- The round had added a read on the send path (`_require_signed_in`) with no
  entry in the table of `tests/test_could_not_tell.py`, so its 24 sweeps failed
  (run 51615930984). The read is in the three gate lists now, and each sweep
  fails it in turn: nothing is sent while it fails.

The whole of `test_could_not_tell.py` does not fit the 20 minutes of a chosen
run. Its sweeps were run as two halves by test id (runs 51624954256 and
51626741533).

## Choices

- Deleting an older, replaced edit clears the whole message as well; the words
  from before an edit never come back.
- The existing limits still hold while an account waits for a sign-in: an
  approval expires, and a send already tried is given up 24 hours after its
  first try.
- A repeat of an unreadable report without `edited_at` changes nothing.

## Outside the area

`kernel/errors.py` (the new exception), `flows/services/loop.py` (the send path
waits for a sign-in; no flow for an unreadable message),
`flows/adapters/flow_sql.py` (no reconciliation while signed out),
`db/registry.py`, `api/resources.py` and `docs/06-architecture.md` (the new
table).

## Still open

- The staff thread view is not built (`ThreadService` is a stub), so staff see
  `unreadable` through the interaction reads only.
- X direct messages are not taken in yet; the flag is there for them.
