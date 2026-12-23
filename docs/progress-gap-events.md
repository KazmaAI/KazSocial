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
