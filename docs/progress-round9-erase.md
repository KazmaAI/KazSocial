# Round nine: erase

Findings 3 to 9 of the review of `36ef485`. Tests:
`tests/test_round9_erase.py`. **Nothing here has been run**: the owner forbids
test runs on the PC and the month's minutes on GitHub are used. The tests were
committed before the repair.

## 3, 4, 5. A withdrawn consent is a fact about one sign-in

**Wrong.** A send stored it after the journal and the answer slot, so a stop
between lost it. An account disconnected meanwhile refused the update. A stale
copy saved as `needs_reauth` opened the account again.

**Now.** `require_sign_in(withdrawn=True)` records `withdrawn_connected_at`
with the erasing, whatever the status. A send records it before anything else
it writes; when that fails, the send ends unknown, not refused, so
reconciliation asks the platform again. A trigger (conversations 0045) keeps
the account disconnected until a later `connected_at`. A later sign-in first
finishes an erasing still owed, under a lock on the account, and raises when it
cannot.

## 6, 7. Erasing an account

**Wrong.** Messages already marked deleted with their person got no content
tombstone. A platform id starting `gone:` kept its name.

**Now.** Every message of the account with no content tombstone gets one. The
`gone:` test is removed: a retired row has nothing left to erase. The last step
clears every name and handle of the account, whatever the id (an empty one has
no person tombstone to reach it). Opt-outs and blocks stay.

## 8. A floor's words

**Now.** The declared title is stored, told and logged for every floor, public
too, and the floor's id is in the staff event. Governor 0031 clears what is
stored and drops the triggers of 0030.

## 9. A message that is gone

**Now.** `kazsocial_gone_not_cleared` no longer looks at `edited_at`
(conversations 0046). The same rule as at once: the platform said the id no
longer exists, and no edit, of the same words or of others, brings it back. An
edit reported after the send may have been made before the deletion, so it is
no proof that the message is there.

## Choices

- A withdrawal of a sign-in older than the stored one records nothing, as
  before: the owner has signed in again.
- Governor 0031 cannot know a stored floor's title: old reasons become
  "A network floor refused this." with the floor's id. An old staff event with a
  floor's id loses its wording even when the core wrote it.

## Still open

- An account withdrawn and fully erased before 0045 has no mark, and messages
  it cleared then have no content tombstone. Conversations may not read the
  events that would tell. `erase_account` by hand writes the tombstones.
- When a send cannot store a withdrawal and the adapter cannot `reconcile`, it
  is heard again only at the next poll or send.
- A block or a request to stop still delivered to a disconnected account makes a
  person row with the name it carries, also after a withdrawal.
- `kazsocial_gone_not_cleared` still looks through every publication of the
  organisation at each pass. No cheap way was found: the fact is on two tables
  and the detail is the caller's.

## Tests changed

- `tests/test_round7_inlet.py`,
  `test_a_floor_refusal_before_approval_is_told_to_staff_once`: staff are told
  no word of the message, public too.
- `tests/test_round8_send.py`: `_public_refusal` now writes the old floor words
  itself; `test_a_deletion_clears_a_floors_words_about_a_public_message` became
  `test_a_public_floor_refusal_stores_no_word_either` (nothing is left for a
  deletion to clear).
- `tests/test_could_not_tell.py`: unchanged. No read on its three paths was
  added, moved or removed.
