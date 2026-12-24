# Round eight: the send path

Findings 2, 3, 4, 6 and 7 of the review of `936b598`. Tests:
`tests/test_round8_send.py`.

## 2. A permit could outlast its approval

**Wrong.** The permit's end was counted from the moment the database's answer
arrived, so a slow answer lengthened it. LINE, Mastodon and Bluesky checked the
permit, then waited for a token, a setting or a count, and sent.

**Now.** The moment is taken before the question. The last look before an adapter
is called compares the permit with the local clock, so it needs no round trip.
The three examples check the permit again right before the request and raise
`RefusedBeforeEffect(reason="could_not_tell")`. Both guides say so.

**Open.** The X client's writes are not wired, and `XApiPort` takes no permit:
whoever wires them must look again after any wait.

## 3. An edit during a running send lost the message

**Wrong.** An attempt that met another one returned a run id that was never
stored, so the intake work ended with no reply and no trace.

**Now.** `_execute` returns no run id when it stored none. `run` keeps the work
(`CouldNotTell`, a growing wait, other messages not held) while the other attempt
may still land. Then: it sent nothing, and the new words are answered; it sent,
or may have, and there is no second reply. A send that left before its run was
stored gets the run. A new approval waits while the old words' approved send is
not over. The approval completion stays pending while its send is in flight.

**Choice.** An unknown outcome counts as answered, as `run` already did.

**Open.** Each retry of kept work writes a new draft first.

## 4. A blank publication id

**Now.** `EffectResult` reads an empty or blank `external_id` as none. Two
triggers (conversations 0042, effects 0014) say the same for every writer and
repair stored rows. The repair names `state`, so the trigger of 0040 applies kept
requests to stop.

## 6. A floor's words about a private message

**Now.** For an action that is not public, the governor stores the floor's
declared title in the decision, from which staff events and logs are written (a
floor that gave no words stores none, as before). Governor 0030 (with profiles
0021, which answers whether an action is listed as public) clears stored ones and the staff events quoting them. About a
public message the words stay, and triggers clear them when the message is
deleted, erased, edited or removed.

**Open.** An adapter's own refusal `detail` can still reach a staff event.
`content_digest` is a hash. A card already sent cannot be taken back.

## 7. "Gone" was forgotten in a crash

**Now.** No new table. The publication (and the journal row) already record the
refusal. Every full worker pass asks `kazsocial_gone_not_cleared`
(conversations 0043, with effects 0014 for the journal) and clears what is left, until the message is marked
deleted. Clearing twice changes nothing.

**Open.** A crash before either record is written leaves the send unsettled;
reconciliation settles it, but `NetworkPort.reconcile` has no way to say "gone".

## Tests changed

`tests/test_could_not_tell.py`: one new aside read,
`flow_sql.gone_not_cleared<loop._forget_gone_due|kazsocial_gone_not_cleared`,
in the three aside tables.
