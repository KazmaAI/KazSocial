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

- `conv_accounts.withdrawn_at` (conversations 0049) is set by the closing that
  applies a platform note, or by `require_sign_in(withdrawn=True)`, which writes
  the note first. A trigger refuses any later change that opens the row, and any
  new message or publication for it. The hand-off of a send refuses it too. No
  sign-in time is compared to decide any of this.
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
- A gone message stops from its note; applying the note writes its tombstone.
- Erasing goes one person or message at a time, each committed, with its own
  time limit. One that fails does not stop the next. The content limits job
  runs before `erase_due`.
- The order of locks: account row, then the advisory locks of message, person
  and publication ids (under the first connection's id, sorted), then rows.
- A delivery to a closed or disconnected account stores identifiers only.
- A request to stop with no author tags nobody, and its message gets no work.

A manual disconnect erases nothing, as before: it can be undone by a new
sign-in. `erase_account` erases what was stored before it began.

The migrations of this branch's earlier passes (0045 to 0047 of conversations,
0018 of flows) were never on `main` and are replaced. Nothing is installed
anywhere, so there is no repair of rows written by an older version.

## The third review (attack9-erase3)

The remaining cause was one: facts of the platform account and facts of one
connection were not divided in one place. The division is written in
conversations 0049 and docs/06, and reached through `kazsocial_connections`.

- Deletions the platform said carry `platform_at` and are copied to every
  connection by a trigger; an erasing's tombstones are not.
- Claims and approvals are refused while another connection's attempt may land
  (flows 0018); one advisory lock per post key.
- A lock on the platform account is taken before a connection is made, closed
  or renewed.
- A run removed while waiting, nothing sent, releases its reservation; a
  released reservation makes the work it held back due again.
- A closed connection is never used to ask a platform: `require_open`.
- A scheduled erasing turn gives people and messages half each and goes on
  after the last one tried.
- An older copy of an account changes no status, and renames nothing.
- The separate time of the content limits job is left to r9-inlet, which gives
  each clearing its own.

## The review of the joined version (attack9-join-a and -b)

Repaired here; nothing was run.

- A reservation lives exactly as long as something may still be, or was,
  delivered (flows 0018; effects 0015 says which sends may). Intake locks the
  reservation it cancels work for, so its release waits and requeues.
- One write each, strictest or latest, for deletions and edit times
  (conversations 0049). Edits of stored messages are recorded and carried. A
  record with a stored message on any connection is kept; others expire after 30
  days. A person who returns keeps a restriction.
- An older copy changes no reply window. One form of a platform id. Handle
  history before an erasing's cutoff goes by its own time. The edit ids' unique
  key is made of digests.

## The simpler design, rules 2 and 3 (approved 2026-12-25; nothing run)

Replaced, not layered.

- **One note** (`conv_platform_notes`, `kazsocial_platform_noted`). Removed:
  `effect_journal.platform_said`, its index and two functions,
  `EffectResult.platform_said`, the loop's replay and its two special note
  writes, `withdrawn` and `gone_id` of `set_publication_state`, the second
  clearing after a send, and the rule that a `ConfigError` meant "nothing left".
  Added: `NotRecorded`, which leaves the journal row started.
- **One lock** (`kazsocial_hold_ids`). Removed: the loops over connections in
  three triggers, the sibling locks of carried deletions and edits, the key
  strings built in Python and in 0050.
- An edit learned on a closed connection now clears the older words stored on
  the open one (`kazsocial_withdraw_words`, the one write of a withdrawal). An
  authorless stored message keeps its withdrawal time.
- A release locks the reservation first and decides in a new statement.
- A locked account no longer holds up the scheduled erasing; the content limit
  holds the network's accounts before messages; an address change takes the
  address locks before the account row; an unknown reply window is not loosened
  by a copy of the same connection time.

For the join: rule 1 (flows 0019) calls `kazsocial_platform_noted`, made by
conversations 0049. It is not on the r9-guard branch by itself.

## Still open

From the review of the joined version, not repaired: the low finding (a closed
connection can keep a route alive). The test of joins and closes at once still
tolerates a deadlock; none is expected now.
The content limit of 0042 still keeps the earlier handles of a person who wrote
again.

- An edit with no author that arrives before its original loses the mapping of
  the edit's id to the message.
- A person moved aside as `gone:<uuid>` collides with a platform id of that
  shape.
- Staff can still send directly to a message that asked to stop without an
  author: it gets no work, but the send itself is not refused.
- The core does not destroy a closed account's vault secrets or its
  `conv_accounts` row.
- `_tombstone` takes the locks of an edit's chained ids after rows.
- A platform that cannot be asked, when a note could not be written: the send
  ends unknown for a person to look at, and nothing is noted until the platform
  says it again.
- A save of an open account with an older `connected_at` keeps the newer handle
  and secrets, and `require_sign_in` without withdrawal still refuses only the
  sign-in it names.
- `kazsocial_effect_refused_as` (effects 0014) has no caller left.
- Work of a new connection, made due by a released reservation while an old
  attempt may still land, ends refused; a person's later finding that the
  attempt never landed does not wake it again.
- An edit id learned by one connection after another was made is not copied to
  it.
- `networks.x` `finish_connect` inserts `x_account_details` under the saved
  account's id: connecting an account that is still open again would meet that
  key (this predates the round).

## Tests changed

- `tests/test_round5_intake.py`: an older copy no longer renames the account;
  the test renames with the account as it is.
- `tests/test_could_not_tell.py`: `record_publication` now takes the account
  row first, a read added on both send paths.

- `tests/test_round8_send.py` and `tests/test_round9_erase.py`: tests of the
  journal's `platform_said` and of `gone_id` are replaced by tests of the note;
  a message is cleared by the scheduled work where the worker stops before the
  note is applied; a gone answer whose publication is not updated now ends
  refused.
- `tests/test_could_not_tell.py`: the reads of `platform_said` are removed, and
  two reads are relabelled (`kazsocial_hold_ids`, `kazsocial_platform_noted`).
- `tests/text_columns.toml`: the column removed, the new table added.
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
