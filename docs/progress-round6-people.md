# Round 6, what people said and did

Branch `r6-people`. Tests: `tests/test_round6_people.py`. Findings 3 to 6 of the
review of `d317f6e`. All four reproduced.

## What was wrong, and what holds now

**3. A block was lost when a deleted person wrote again.** The new row started
unblocked. It now starts with the old row's block and block time; only a newer
unblock clears it. This holds whichever of the deletion, the block and the new
message arrives first. A block made before the deletion is carried too.

**4. A public "stop" before the answered post had its id was dropped.** It is
kept in `conv_opt_out_reports` (conversations 0037): the account, the answered
id, the sender's network id, and the publications then on their way. No words.
30 days, as a delivery report. The publication that takes the id marks the
sender `never_reply` in the same transaction. While one of those publications
has no id and no outcome, nothing is sent to that person: the work waits
(`ConversationStorePort.stop_pending`, a new
port method). The check is made again just before the network
call. Intake holds the answered id, shared, so the two cannot miss each other.

**5. A private message of a private kind, reported public, lost its opt-out
while the account was off or the batch was refused.** Every path now uses one
classifier, `store_sql._asked_to_stop`. A visibility that is not the port's type
is not taken as public.

**6. A late message brought back an erased name and handle.** A report dated at
or before the deletion, or with no time, writes no name, handle or handle
history, on intake, `observe_person`, `upsert_person`, blocks and opt-outs. A
row that was deleted takes no name again, so an opted-out person stays nameless
when they return.

## Tests that changed

- `test_gaps_receive.py::test_an_opt_out_survives_the_deletion_of_the_person`
  expected the name back. `progress-gaps-receive.md` says the row and the
  network id only; the document is right.
- `test_conversations.py`: 19 table options, not 18.
- `test_runtime_repair.py::test_a_deleted_person_does_not_regain_handle_history`:
  the name it expects after the lift came from an observation dated before the
  deletion. It is now dated after it, by the database's clock.
- `test_flow_dispatch.py`: the made-up store gained `stop_pending`.
- `test_could_not_tell.py`: the opt-out words are now read by
  `_record_opt_outs` on the public path.

## Still open

- A publication left `outcome_unknown` for good holds, for 30 days, anyone who
  said "stop" to an id we do not know while it was on its way.
- A request to stop from someone who answered another account's post, while one
  of ours was on its way, delays replies to them until ours has its id.
- A post published outside `record_publication` can never be matched.
- A late report from before a deletion still writes the person's language and
  counts; only the name and handle are protected.
