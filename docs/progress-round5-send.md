# Round 5, set S "send"

Base b8a3e08, branch r5-send. Findings 1, 2, 4, 8, 9 of the outside review and
item 12 of the outside Telegram module. Tests: `tests/test_round5_send.py`.

## 1. A stop switch of one action stopped nothing

Held now: governor 0024 stores the action (`channel.card` for cards). A row
that names none covers every action. `engage` refuses a switch that could never
match. A tenant or autonomous row stops the organisation whatever its scope id.

Also looked at: every caller of `engaged_for` (governor decision, effect
journal, approval desk) passes the action. `list_switches`, `history`,
`KillSwitchService` and the `/stopall` chat command are stubs.

## 2. A card left a stopped workspace

Held now: the desk reads the account's stored workspace and puts it on the
effect. A switch on that workspace, the chat connection's or the context's
stops the card.

Also looked at: the governor's stop step and the send's effect already use the
stored account's workspace. The journal and `flow_sql` use
`intent.workspace_id or ctx.workspace_id`; every intent of a send and of a card
now names a workspace. The worker's cached context (runtime) was not changed.

## 4. A template changed under an approval

Held now: conversations 0029. A row with wording is one revision that the
database keeps; a sync that records another name, language or wording retires
it and adds one.

Also looked at: what else is resolved by id after the last check. The reply
token is taken at the handoff, the text is passed from the checked version, and
an approval policy's numbers are frozen on the request. Left: nothing in the
database stops a second writer from changing a draft version's `extras`, where
the template id is (the ports have no such write).

## 8. A setting changed after the decision was not seen

Held now: at the handoff `Governor.recheck` asks the steps again, and the flow
is read again. The stop switch makes the send wait. Anything else ends it as
refused, with a reason staff are told. A send authorised without a request is
not switched to a request that happens to permit.

| Read at decision time | A change before the handoff is seen |
| --- | --- |
| Stop switch | yes: the send waits |
| Network floors | yes |
| Circuit rows, `governor.circuit.default`, allowed people and tags, blocklist, daily limit per person | yes. The limit counts what was allowed before this send |
| Option, module, account status | yes |
| Posting caps, quiet hours, blackouts, crisis mode | yes |
| Subject policies, outgoing moderation | yes |
| `governor.public_approval`, `governor.private_approval` | yes. With a request, the request must still permit |
| Flow: status, approval mode, named policy | yes |
| Flow conditions (group, person, circuit, language, hours) | yes for an automatic send; not for one a person approved |
| Approval request: voters, zero-vote setting, live text, status | yes |
| Approval request: expiry | only on a retry, as before |
| Approval policy edited or deactivated after the request was opened | no: the request keeps what it was opened with |
| Opt-out, restriction, block, deletion, erasure, edit, blocked thread, suspension | yes (as before) |
| Reply window, network capabilities, approved template | yes, at the final gate and not after it (the template adapter asks again) |

## 9. One stopped account hid another account's cards

Held now: due cards are read per account before the overall limit, rows already
handled in this call are skipped, and a card that cannot go yet (stop switch,
or an approval it waits on) gets its own next time, a minute on.

Also looked at: completions are read without a limit; reconciliations lease
with a stored, doubling wait, so they rotate. Not changed.

## Telegram item 12

`An execution was not recorded: RaiseException` was a real loss: an approved
reply to an edited message was never recorded as executed (governor 0025).
`An approval completion could not be read: NotYet` was expected; it is now
information. The warnings for a fault say what is lost and what to do.

## Not done or not verified

- A card held by the stop switch is tried again after a minute, not at the
  moment the switch is released.
- The whole suite and `tests/test_module_template.py` were not run.
- In `tests/test_could_not_tell.py`, shards 4 and 5 of `approved-reply` can
  fail with "sent while ... failed" when three run at once, and pass alone. The
  read that fails is a later look of the loop or the host, made while a send it
  had already started is under way, so it depends on how long that send takes.
  The test was not changed.
- One test changed outside this set's files: `test_company_path.py` has a fake
  database that answered True to every read, which the desk's workspace read
  (finding 2) could not use.
- `GovernorService` gained `recheck`.
