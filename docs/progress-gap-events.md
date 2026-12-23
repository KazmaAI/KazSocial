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
