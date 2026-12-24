# Events a platform sends after the fact

Date: 2026-12-23. Branch: `gap-events`, from `f0feebb`.
Tests: `tests/test_gap_events.py`, real Postgres.

## A. A send that was accepted and then not delivered

Was wrong: no event could say it. A platform's deletion of our own post left
the publication `published`.

Holds now:

- `EventEffect.DELIVERY_FAILED`: the publication with that account and
  platform id becomes `failed` with the platform's reason. Staff get one
  `flows.run_refused` event with a fixed sentence (the reason stays on the
  publication, where erasure reaches it). The journal stays `done`. Nothing is
  sent again. A later answer about the send does not undo it.
- A report before the publication has its id waits in `conv_delivery_reports`
  (30 days) and the database applies it when the id is written.
- A `DELETES` of our own post marks its publication `deleted`.
- `publication_by_external_id` is wired.
- Migrations: conversations `0022`, flows `0011`.

Not done: the flow run keeps the status `done`, and its answer slot stays, so
the person is not answered again by itself.

## D. Opt-out words

Was wrong: only `x.network` recorded an opt-out word; a new network recorded
none.

Holds now:

- `advance_intake` marks the sender of a private opt-out message
  `never_reply`, in the transaction that stores it, so before any draft. The
  existing trigger then erases what was made for them.
- The words are `PRIVATE_OPT_OUT_WORDS` and the organisation's own
  (`conv_opt_out_words`, `add_opt_out_words`, `remove_opt_out_words`,
  `opt_out_words`), compared after `fold`.
- A delivery not taken in (account or module off) still records it
  (`honour_reports`); no message is stored.
- `XDirectMessageService.poll` no longer does this itself. The x floor that
  refuses an outgoing text starting with an opt-out word is unchanged.
- Migration: conversations `0023`.

Not done: there is no screen, permission check or audit entry for changing the
organisation's words (the store call is the only way), and the x floor on
outgoing text reads the built-in words only. Nothing lifts an opt-out; no
opt-in rule for it exists in the code.

## E. Edited messages

Was wrong: no event could say it. An adapter had to report a deletion and a
new message.

Holds now:

- `ReceivedInteraction.edited_at` reports an edit of the message with that
  `external_id`. The stored words are replaced and `revision` goes up.
- Every draft for the old words is superseded: discarded, never sent. A
  pending or approved, unclaimed approval is superseded, the waiting run is
  refused and its answer slot freed, and staff are told. The handoff reads it
  too (`kazsocial_dispatch_revoked`: `edited`). A draft written from the old words
  after the edit arrived is superseded as it is stored.
- The work is queued again; work already claimed runs again when its claim
  ends. A message already answered (a run done or unknown) gets no second
  reply. A send for edited words has its own journal key (`:e<revision>`).
- An edit of an unknown message is a new message. An older edit, one by
  another person and one of a deleted message change nothing.
- An edit not taken in (account or module off) clears the words and the
  answers, and stores no new words.
- Migrations: conversations `0024`, flows `0012`, governor `0023` (one trigger
  in the governor's module, for its own table).

Not done:

- An old private message past the time its words may be kept is cleared and
  not answered again.
- A send already handed to the platform when the edit arrives goes out.
- If the edit arrives between the draft and the request for approval, that
  attempt ends with a database error in the log and the work runs again.
- A send that was refused for an edit frees the answer slot as any refused
  send does; a draft made by a staff member for the old words is superseded
  too.

The revision a text was written from is stored on the draft version
(`DraftVersion.source_revision`), not on `Draft`: the record gate cannot read
columns added to `conv_drafts` after `0011` (its column reader stops at the
first comma inside that file's check list). `conv_drafts.superseded_at` is
read by the database and, in the flows, as the draft's `discarded` state.
