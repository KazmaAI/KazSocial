# Round nine: erase

Findings 3 to 9 of the review of `36ef485`, two reviews of the repair, and the
owner's design of 2026-12-25. Tests: `tests/test_round9_erase.py`. **Nothing
here has been run**: the owner forbids test runs on the PC and the month's
minutes on GitHub are used.

## The rule

A connection whose consent was withdrawn is closed for good and erased.
Connecting the platform account again makes a new account without the old
history. Renewing an expired sign-in keeps the account.

## Where it is kept

- `conv_accounts.withdrawn_at` (conversations 0045) is set in the transaction
  that notes what the platform said: a send's publication note, or
  `require_sign_in(withdrawn=True)`. A trigger refuses any later change that
  opens the row, and any new message or publication for it. The hand-off of a
  send refuses it too. No sign-in time is compared to decide any of this.
- A new row for the same platform account is made by the database: it names the
  first connection (`first_connection_id`), copies who asked to stop, was
  blocked or is restricted (platform id and marks, no name), and keeps the
  webhook address. A stop that reaches a closed row later follows to the open
  one.
- One platform message gets one answer: `flow_answers.post_key` uses the first
  connection's id and is unique per organisation (flows 0018). Intake work for
  a message answered before is cancelled. No answered ids are copied.
- A send holds its account id from start to end. Adapters are given only that
  id, and no vault name is made from a platform's account id, so an old send
  cannot use the new connection's token.
- A gone message is closed by the note itself: the publication's transaction
  writes its content tombstone.
- Erasing goes one person or message at a time, each committed, with its own
  time limit. One that fails does not stop the next. The content limits job
  runs before `erase_due`.
- The order of locks: account row, then the advisory locks of message and
  person ids (all, sorted), then rows.
- A delivery to a closed or disconnected account stores identifiers only.
- A request to stop with no author tags nobody, and its message gets no work.

A manual disconnect erases nothing, as before: it can be undone by a new
sign-in. `erase_account` erases what was stored before it began.

The migrations of this branch's earlier passes (0045 to 0047 of conversations,
0018 of flows) were never on `main` and are replaced. Nothing is installed
anywhere, so there is no repair of rows written by an older version.

## Still open

- An edit with no author that arrives before its original loses the mapping of
  the edit's id to the message.
- A person moved aside as `gone:<uuid>` collides with a platform id of that
  shape.
- Staff can still send directly to a message that asked to stop without an
  author: it gets no work, but the send itself is not refused.
- The core does not destroy a closed account's vault secrets or its
  `conv_accounts` row.
- `_tombstone` takes the locks of an edit's chained ids after rows.
- A save of an open account with an older `connected_at` keeps the newer handle
  and secrets, and `require_sign_in` without withdrawal still refuses only the
  sign-in it names.
- `kazsocial_effect_refused_as` (effects 0014) has no caller left.
- `networks.x` `finish_connect` inserts `x_account_details` under the saved
  account's id: connecting an account that is still open again would meet that
  key (this predates the round).

## Tests changed

- `tests/test_round7_inlet.py`,
  `test_a_floor_refusal_before_approval_is_told_to_staff_once`: staff are told
  no word of the message, public too.
- `tests/test_round8_send.py`: `test_a_deletion_clears_a_floors_words_about_a_
  public_message` became `test_a_public_floor_refusal_stores_no_word_either`.
  The test of the upgrade that cleared stored floor words is removed with that
  code. `_later` asks `erase_due`. In the two tests of a clearing that did not
  happen (`..._does_not_lose_it` before the clearing,
  `test_a_clearing_that_failed_is_tried_again`) the message is now already
  closed by the note.
- `tests/test_could_not_tell.py`: the three lines of the read
  `flow_sql.gone_not_cleared` are removed with the read.
