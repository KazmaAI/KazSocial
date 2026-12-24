# Round 7: the inlet

Branch `r7-inlet`. Findings 3, 4, 5, 6 and 13 of an outside developer's
`STUCK.md` (an Instagram module). Tests: `tests/test_round7_inlet.py`.

## What was wrong, and what holds now

| # | Was | Holds now |
|---|---|---|
| 3 | One callback URL could serve one organisation: another's entries were dropped with a 200. | `Host.receive_shared_webhook(keys, ...)` hands each address the same request. 503 if any could not take it, 401 only if all refuse, a challenge answered once, no log or answer says what another organisation has. |
| 4 | A report naming no account was dropped when accounts shared a secret, so a data deletion erased nothing. | `DELETES_PERSON`, `DELETES` and `BLOCKS` (without handle or name) reach every account whose secret verified. `UNBLOCKS`, `DELIVERY_FAILED`, `NOTHING`, messages and edits stay dropped. |
| 5 | The answer to a delivery was fixed words. | `NetworkPort.answer_delivery(headers, body)`, not required, called after verification and storing; an answer naming a sender is not given out. `Host.erase_person` erases by platform user id. A signature inside the body is in the guide (not tested here). |
| 6 | A message deleted and never reported kept its words. | A send raises `kernel.errors.ContentGone`: the run is refused, staff are told, and the words are cleared by `mark_content_deleted`. The guide says who calls `deletions`. |
| 13 | A refusal before approval (floor, reply window, no desk, governor rule) was silent. | A refused run and one `flows.run_refused` event. A private message's event uses the floor's declared title, never the verdict's words. Cards that could never be sent now say why too. |

Ordinary refusals that tell nobody: opted out, restricted, blocked; unreadable,
deleted, edited or already waiting; no flow matches; stop switch; feature off;
and the circuit's three answers about a person. A block found after drafting is
still told, as before.

## Contract changes

`NetworkPort.answer_delivery`, `Host.receive_shared_webhook`,
`Host.erase_person`, `ContentGone`, `NetworkWebhookReply.challenge`. Both
guides.

## Still open

- The shared address does not serve a platform that signs the address it posts to.
- An organisation whose secret cannot be read keeps the whole shared delivery
  coming back; the operator takes its key out.
- If clearing a gone message fails (a database fault), it is logged and not
  tried again. A `reconcile` that learns the message is gone clears nothing.
- A send the platform refuses after an automatic approval still stores a
  refused run with no event, unless the reason is one the core names.
- The three circuit answers are matched by their English text; a changed wording
  makes them told, not silent.
