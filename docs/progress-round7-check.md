# Round 7: the deletion of an edit, and the deletion proof

Tests: `tests/test_round7_check.py`. All three findings reproduced: on the
unrepaired code 15 of its 21 tests failed (run 51650476775). The six that
passed are the guards: an outsider's edit erases nothing, a correct module and
the starter and Mastodon example pass, and a forgotten second table is refused.

## What was wrong, and what holds now

- **6. An edit reported before its message.** While intake was off, the id of
  an edit of a message not yet stored was not kept, so a deletion of the edit
  never reached the message. It now waits in `conv_edit_ids` with the id of
  the person who reported the edit (migration 0040). A waiting row stands for
  nothing: when the message is stored, the rows of its own author stand for it
  and a deletion already on record deletes it before its words are written; the
  others are dropped. A deletion of a waiting edit also takes the message's
  lock, so the two cannot miss each other. A waiting row goes after 30 days, on
  the next such write and in `clear_expired_private_text`, as early delivery
  reports do. Ids only.
- **7. The proof never wrote `deleted`.** The runtime writes only `deleted`.
  The proof now also changes `kind` alone to `deleted` on a row that holds
  words, inserts a new `deleted` tombstone over another, requires text to be
  refused or cleared under it, and writes a person tombstone of kind `deleted`
  that must leave content rows. The `suspended` and `withheld` steps stay.
  The guides say so in both languages.
- **14. Two content tables.** The comparison account's id on the network came
  from the same account for every table. It comes from its own new id. A
  made-up external id cut to a narrow column (`obj-` in `varchar(4)`) was also
  the same for every table: the random part now comes first.

## Choices

- A waiting edit id whose report names nobody is not kept: its author could
  not be checked.
- A waiting row older than 30 days is ignored even before it is removed, as an
  early delivery report is. After 30 days a deletion of that edit no longer
  reaches a message that arrives.
- The kind-only change to `deleted` is made from a lifted tombstone, the only
  state in which a correct module can hold words under one. The database drops
  the lift itself, so a trigger that does not listen for `kind` does not run.

## Tests changed

- `tests/test_deletion_proof.py`: the stand-in database now does what
  `conv_network_deletions` does: `deleted` drops a lift, and a change of kind
  on a person tombstone clears no content.
- `tests/text_columns.toml`: the new column, an id.

## Still open

- Nothing known in these three findings.
