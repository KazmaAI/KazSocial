# Gaps, set D: staff cards and decisions

Branch `gaps-d`, from 2e30a29. Tests: `tests/test_gaps_staff.py`.

## D1. A card kept a person's words after they were gone

**What holds now.** When the stored words of a card go (message deleted,
erased, expired, opted out, or the draft superseded), the same transaction
queues the card (`channel_card_cleanups`, channels/0011). The worker replaces
it with a card that says the message is gone: no words, no draft, no buttons.
A decided card is replaced too. The call goes through the effect journal.
`update_card` is used where the channel edits, else `delete_message`.
Telegram and the Slack and Discord examples are wired.

**Stop switches.** No switch holds a removal back (`REMOVAL_ONLY_ACTIONS`):
a switch is there to stop words going out, and this only takes words away. A
suspended organisation and a channel turned off still wait.

**Retries.** The next time is stored and grows to an hour. The call is
idempotent, so an unknown outcome is tried again, under a new journal key:
this is a deliberate exception to "never retried blindly". After 7 days it
gives up. A channel that can neither edit nor delete, and a give-up, are
recorded and raise `channel.card_not_cleared`.

**Not done.** Cards whose words went before this migration are not queued. A
card that left but was never noted (the process died) cannot be found. A legal
hold that keeps the card's text keeps the card until the release. The reply
published on the platform may quote the person; that is out of reach.

## D2. An edit left the old words

**What holds now.** Superseding a draft clears, in the same transaction, its
versions and publication detail (conversations/0034), the agent record
(agent/0003), draft comments (governor/0026) and the channel message log, and
queues the open card as in D1. Who decided what stays, without the words.

**Outside the owned modules.** conversations/0034 is a new migration in
`modules/conversations`, and agent/0003 one in `modules/agent`. Both only add
triggers. The brief named the conversations range 0040 and up; the module
gate requires consecutive numbers, so it is 0034. Another branch that adds a
conversations migration must renumber one of the two.

**Not examined.** Facts the memory module derived, and escalation text, are
not cleared by an edit.

## D3. Quiet hours ended a held reply as refused

**What holds now.** A held reply raises a "not before" for the end of the
quiet hours. Intake work keeps it without using an attempt; an approval's
completion is deferred the same way. It is decided again and sent once. The
bound is `MAX_DEFER_S` from the first hold (`flow_holds`, flows/0013); past it
the reply ends refused and staff are told. Quiet hours that begin at the
handoff hold it too. Skip and draft-only still refuse.

**Looked at.** Only quiet hours answer HOLD; blackouts, caps and crisis mode
deny, and are unchanged. A reply a member sends by hand during quiet hours
raises the same "not before" to the caller and is not queued.

## D4. Raw database errors for flows and circuits

**What holds now.** `flows.create` and `save_circuit` refuse, in both
languages, what the database would refuse: see the test's list.

**Looked at.** The stop switch already did this. Approval, quiet hour,
blackout, cap and crisis writers are not wired. Flow update, pause, resume and
archive are not wired.

## D5. A module could be called ready with its terms unread

**What holds now.** A notice takes `terms_read`: a day, or `false`. The module
check refuses (`platform_terms_unread`) a module with a wired adapter option
and an outward action when a notice says `false`, or when a network profile,
or one that cites an `https` page, records no day. Applying a profile does not
ask this; only the check does.

**Limits.** "Wired" is the option's declared status: a module that sends while
its options say stub passes. A module that ships no profile is not asked.

**Not recorded.** The LINE profile's first notice cites
`developers.line.biz/en/docs/messaging-api/development-guidelines/`, which
`examples/line/TERMS.md` does not list. It has no `terms_read`. The second
notice, whose page is listed, has one. The network starter says `false`.

## Reads decided in tests/test_could_not_tell.py

The four reads of the card clean-up are ASIDE: it runs beside the sends.
`store_sql.advance_intake<host._keep|conv_private_kinds` has no decision on the
approved-reply path at 2e30a29, so those shards fail on this branch alone.
d54b144 on combine removes the read; no line is added here, which would be
stale after the merge. With that change applied the approved shards pass.

## Seen, not from this work

`tests/test_round5_check.py::test_an_intake_that_stores_nothing_is_refused[no-account]`
fails at 2e30a29 too. `test_a_replayed_signed_request_changes_nothing` in the
Slack and Discord examples fails at 2e30a29 too.
