# Round 7, set "send"

Branch r7-send. Findings 1 to 5 of the review of `80caf4c9`. Tests:
`tests/test_round7_send.py`.

All five reproduced before the repair (run 51650658979: 10 failed, 3 passed).
The 3 that passed are two controls and the claimed path with a waiting run,
which the check made at every try already stopped.

## What holds now

1. **An approval that ran out never permits.** `kazsocial_request_permits`
   (governor 0029) asks its end, so the lookup, the claim, the claimed path and
   the recheck do too. A permit ends no later than its approval. Every send
   carries its decision's request, with or without a waiting run. A waiting run
   whose approval ran out ends and staff are told. A direct call asks a person
   again, under a new request. Recording a send that left does not ask the
   function, and a lapsed request ends with its own reason, as before.
2. **One attempt at a time.** The claim of the answer slot asks the journal
   about every attempt at the interaction, whatever its key and action
   (effects 0013, flows 0016), under one lock per slot. While one is pending,
   running, unknown, done, or absent with no finish time, no other key claims,
   and the caller gets that attempt's stored outcome. A row that never started,
   or that a person settled, does not count. `_send_key` is unchanged, so the
   age of an automatic retry is as before.
3. **A member is asked of the database.** A closed circuit admits the sending
   member, or the one who asked, only while active, at the decision and at the
   handoff. A read that fails holds the send.
4. **The last read holds.** `kazsocial_dispatch_revoked` (conversations 0040)
   answers `stop_pending` while a kept request to stop waits for a post's
   outcome. The send is held, not ended.
5. **A post with no id.** A request to stop kept for a post that is then
   published with no id is applied. While an account has any such post, a public
   "stop" that answers an id it does not know opts its writer out at once. There
   is no end date and nothing is held. Both guides say what an adapter owes.

## Existing tests changed

- `test_could_not_tell.py`: one line in the table of reads, for the read of the
  approval's end that the permit makes.

- `test_governor_closed.py`: the member of the closed circuit is now answered
  by the database, which the fake did not do.
- `test_personal_path.py`: the member was a made-up id. It is now an active
  member. Both relied on the fault of finding 3.

## Still open

- An attempt that was found absent with no finish time (its process died while
  sending) blocks every later draft of that interaction for good, not only of
  its own version. The stricter choice. Nothing lets a person end it.
- Finding 5 counts private posts with no id too: the publication does not say
  whether it was public. A "stop" that was meant for another account's post,
  delivered to this one, opts its writer out as well.
- A waiting run that meets another draft's finished send is settled with that
  send's outcome, as one that met its slot already is.
