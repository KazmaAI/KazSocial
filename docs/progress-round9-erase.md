# Round nine: erase

Findings 3 to 9 of the review of `36ef485`, and the second review of that
repair (of `e49acb4`). Tests: `tests/test_round9_erase.py`. **Nothing here has
been run**: the owner forbids test runs on the PC and the month's minutes on
GitHub are used. In both passes the tests were committed before the repair.

## One durable fact

What a platform said and must be acted on is a row of `conv_platform_facts`
(conversations 0047): consent withdrawn for an account and its `connected_at`,
or a message gone, by account and external id.

- A send writes it in the transaction of its publication's note: both or
  neither. `require_sign_in(withdrawn=True)` writes it before anything else,
  for every other caller.
- It is acted on at once. The row goes in the transaction that disconnects the
  account (the erasing is then owed on the account itself), or that writes the
  content tombstone. What is cut short `erase_due` does, whatever became of the
  publication, its detail or the journal.
- It replaces the search through refused publications
  (`kazsocial_gone_not_cleared`, dropped).
- **When the write fails**, the send ends unknown, not refused, and the write
  is tried twice more (once at once, once after the journal). If the database
  is away for all three, nothing is stored: the adapter's `reconcile` may not
  say it again, so it is heard at the next call that meets it (a poll or a send
  with the withdrawn sign-in; a deletion report or another send for a gone
  message). An account that only receives webhooks and never sends stays
  connected until then.

## The lock and the time

A withdrawal and `erase_account` take the account row first and read
`clock_timestamp()` after it, so everything stored before the lock is older
than the cutoff. Every batch takes the same lock (`for no key update`: it
excludes other erasers and intake, and lets a row naming the account be added).
`save_account` is one statement whose conflict update refuses to write over a
withdrawal not acted on, or a newer sign-in over words still to be erased.

`erase_due` gives each account 10 seconds (`_ERASE_TURN_S`) and starts at the
next account each run. A bound around the whole of it must stay well above 10
seconds; 30 seconds gives three turns, and a cut run goes on with the rest.

## Which sign-in

The intake cursor carries the `connected_at` its content was fetched or
verified under (`signed_in_at`), compared under the account's lock. Older
content is refused; deletions, blocks, edits and requests to stop in it are
honoured, with no name or handle, and the platform is not told to send it
again. A save of an older sign-in never changes the status. One of the same
sign-in cannot reconnect, or move a disconnected account anywhere.

## Ids

An empty person id is no person: intake stores no person, name or handle, and
the message has no `person_id`. An erasure uses a stored id as it is, and a
batch that takes the same rows as the one before ends with an error.
`honour_reports` holds the writers' person locks alone, so a returning person
is not moved aside between the look and the tag.

## Floor words

The declared title is stored, told and logged for every floor. Governor 0031
replaces stored reasons of a floor's decision; flows 0018 replaces the reason
of a staff event found by its `run_id` and that run's decision.

**Nothing is installed anywhere** (no installation of this project exists).
That is why stored rows of an older version get no further repair: no matching
of a floor's words in event text; an event with no such run, or whose run holds
another decision, is left; an account withdrawn before 0045 gets no mark and no
content tombstones. Were there an installation, each of these would need one.

## Still open

- A message with no author that asks to stop is recorded against nobody, and a
  reply to it is not held for that.
- A sign-in saved with a later `connected_at` for any reason, a renewed one
  included, drops the content of a webhook delivery already being handled; the
  platform is answered as served. A poll fetches it again.
- Content of an older sign-in delivered again by the platform as a new webhook,
  verified under the new sign-in, is taken in as this sign-in's.
- A request to stop or a block delivered to a disconnected account of the same
  sign-in still makes a person row with the name it carries.
- The send path stores a withdrawal and a gone message together with the note;
  a stop between the platform's answer and that write loses the answer.
- `kazsocial_effect_refused_as` (effects 0014) has no caller left.
- A save with an older `connected_at` cannot disconnect. A disconnect reads the
  account and saves it with its own `connected_at`.

## Tests changed

- `tests/test_round7_inlet.py`,
  `test_a_floor_refusal_before_approval_is_told_to_staff_once`: staff are told
  no word of the message, public too.
- `tests/test_round8_send.py`: `_public_refusal` writes the old floor words
  itself; `test_a_deletion_clears_a_floors_words_about_a_public_message` became
  `test_a_public_floor_refusal_stores_no_word_either`; `_later` asks the
  scheduled upkeep (`erase_due`), which now does what reconciliation did.
- `tests/test_could_not_tell.py`: the three lines of the read
  `flow_sql.gone_not_cleared` are removed with the read. No other read on its
  paths was added or moved.
- `tests/text_columns.toml`: the new table.
