# Round 4: the send path (review findings 1, 5, 13, 14, 15, 4)

Date: 2026-12-23. Branch `fix-send`, from `f3636be`. Each finding was
reproduced by a failing test in `tests/test_round4_send.py` first.

| Finding | What was wrong | What holds now |
|---|---|---|
| 1 | A retry reset `started_at`; the abandoned-send checks read `created_at`, so a live retry could be answered absent | They read `started_at` (effects `0010`). A running action renews it every 15 s. A flow send whose attempt lost the lease does not leave. A done or unknown outcome replaces an absent answer given while it ran, and the answer slot and waiting run are restored |
| 5 | A check settled every publication of an effect | Only the last attempt's takes the answer and the id; earlier unsettled ones are failed (conversations `0020`, flows `0010`) |
| 13 | An action the network does not bind left no run | A refused run is stored and staff are told, for a private send with nowhere to go too |
| 14 | An older or repeated message replaced a thread's reply window | Only a report later than the stored activity changes a stored window |
| 15 | The 24 hour bound judged only the time asked for | A second or later attempt that starts past it is refused, nothing is called, staff are told |
| 4 | An unsend, block or suspension during the token read did not stop the send; an erased token read as none, so LINE pushed | The token reads as `erased` and the send stops. After the token, one statement reads the organisation, message, draft, person and thread (conversations `0021`) before the adapter is called |

## What is left open

- No lock is held across a platform call. A deletion, block, opt-out or
  suspension that commits after the handoff read is not seen by that send: while
  the adapter reads its credentials and writes the request, and while the
  request travels. A request that has left cannot be called back.
- A stop switch or a module or option switched off after the final gate is not
  read again at the handoff. The finding did not name them.
- The lease is renewed by the worker that sends. If renewals fail for 45
  seconds while the request is in flight, a check may still answer absent. The
  sender's done or unknown then replaces it. If the sender also dies, the
  answer stands.
- An adapter whose `send` makes several requests is covered by the lease, not by
  a second handoff read between them.
- `channels` cards use the same effect service, so they renew the lease too;
  they do not ask for it before they leave.
- Attempts are ordered by the publication's time, taken from the worker's clock,
  as the publication repair already does.

## Tests changed

- `test_send_records.py`, `test_could_not_tell.py`: an abandoned send is made by
  ageing `started_at` as well as `created_at`.
- `test_could_not_tell.py`: two new reads have a decision (the handoff read is a
  gate; restoring a slot is aside).
- `test_inbound_events.py`: an erased reply token was expected to read as none.
- `test_private_approval.py`: two repeated-wait tests expected one more platform
  call after 25 hours; none is made.
