# Round 6b, set "send"

Branch r6b-send. Findings send-0 to send-11 of the second review (send-3 and
send-10 were refuted and are not touched; isolation-1 is send-5). Tests:
`tests/test_round6b_send.py`.

## What holds now

- **send-0, a second draft.** The journal key stays
  `action:interaction:version[:eN]`. Only when the row under it proves that
  nothing left (refused, failed, abandoned, or reconciled absent with a finish
  time: `kazsocial_effect_never_left`, effects 0011) and is another draft's,
  the draft's key is `action:interaction:draft:version[:eN]`. A row that only
  stopped on a read is still being tried, by the same draft or the next (an
  automatic retry writes a new one), so it keeps the plain key and its age;
  once a run of the interaction has ended since, another draft gets its own
  key and takes over neither. A row that may have left keeps the plain key for every
  draft, and so does an absent answer with no finish time: that attempt may
  still land. The answer slot still allows one answer. The row's draft is its publication's;
  with no publication, the draft whose text it carries. Every lasting refusal
  before the send now writes a publication. Rows stored before this need no
  change: the plain key is the old key. An old refused row with no publication
  and the same words as a new draft is read as that draft's own, so that draft
  gets the stored refusal. Governor 0028 records an execution under either key.
- **send-1.** A send that carries an approval request does not ask the flow's
  conditions again. Status, approval mode and policy are still compared.
- **send-2.** `flow_runs.asked_by` (flows 0014) keeps the member who called
  `reply_now` or `send_private`. A closed circuit that admits members admits
  that member's approved reply while they are active. An automatic reply names
  nobody.
- **send-4.** The daily limit counts other interactions, each once.
- **send-5.** `save_circuit` replaces every column and returns the stored id.
  `engage`, the other upsert in `rule_sql.py`, has no such fault: each action
  switch has its own row.
- **send-6.** Storing a waiting run ends the interaction's quiet-hours hold,
  and so does giving a waiting run another request.
- **send-7.** Every try of an approved send, the first included, asks whether
  the approval ran out. flows 0015 drops `flow_runs.send_tried_at`.
- **send-8.** Under crisis watch an unclaimed request approved with no vote is
  superseded by one that needs a person, and its cards are sent. A setting that
  now asks a person does not do this: the old approval has lapsed and the run
  is refused.
- **send-9.** A card expires with its request. A late press is refused with a
  message.
- **send-11.** A permit that only ran out is "could not tell": the reply waits.
  It is asked at the journal, and again with no read between it and the
  adapter (within one second of its end).

## Still open

- A send that stopped and was then found absent with no finish time (its
  process died) keeps the plain key for good: another draft of that version
  reads its refusal. The stricter choice.
- An unread row with no publication and the same words as a new draft is read
  as that draft's own, with its age. So does a new draft that comes while no
  run of the interaction has ended: the earlier reply still counts as tried.
- A subject policy that says "careful" answers ASK before the approval step
  also after a person approved, so such an approved reply is never sent and
  its run fails after ten tries. Not in these findings; not changed.
- A late press reaches the person in the chat app only once the desk answers
  presses (modules-1) and keeps a refusal from escaping `receive` (intake-1).
