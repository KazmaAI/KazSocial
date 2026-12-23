# Round 5, intake

Branch `r5-intake`, on `b8a3e08`. Tests: `tests/test_round5_intake.py`.

## Numbering

Conversations migrations 0030 to 0033 are here, and 0029 belongs to the send
set. Alone, this branch fails the numbering check in
`tests/test_kernel_gates.py`. The gates were run with a placeholder 0029 that
was not committed. Storage gained 0008.

## What holds now, and where else I looked

**3. A save from an earlier read.** No update lifts `never_reply` or a
restriction (database trigger; there is no way to lift either, a consent
transition would be a new migration). A stale save renames nobody. A stored
account is connected again, and a webhook secret reference replaced, only by a
save with a later `connected_at`. An erased draft's publication takes no text.
Also looked at: threads (only activity and window move), drafts (only the
current version number), deleted person (guarded before), `blocked_us` (not
written by a save).
Left: two writers of a person's other groups are last writer wins. A stale
account save still overwrites handle, display name and `reply_window`.
`record_template` overwrites a template whole (finding 4, the send set).

**5. An edit of another kind or visibility** keeps no word: the old ones are
cleared, drafts superseded, work cancelled. A reply token is kept only on a
message of the same kind and visibility. Also looked at: the edit while the
account is off (clears already), a repeat that is not an edit (stores nothing).
A new message whose thread is stored with the other visibility, or a public
message of a private kind, is not stored and is counted (`IntakeBatch.refused`,
cursor code `thread_visibility`); the thread is untouched, its opt-out is
honoured and the batch goes on. Before, the database refused the whole batch
every time.

**7. Old work and new words.** Finishing a claim releases the text in the same
transaction, only while the claim is held. A release leaves words edited and
still to be answered (database function, so flows and a person's resolution of
a send get it too). `ConversationStorePort.finish_intake_work` now releases.
Left: an old worker could take the new message's reply token between the last
check and its send.

**10. An unregistered kind** at a webhook address drops that item. A poll and
`Host.webhook` still refuse the batch whole, as the guide says, and their
cursor does not move, so an unregistered kind stalls that account until the
module registers it. Every refused batch or item now still has its opt-outs,
edits and deletions honoured.

**11. A webhook address** is joined, moved and closed in one transaction, one
change of an address at a time, and its route goes with its last account. The
channel service's routes were not looked at.

**12. A disable during a poll or a delivery** goes through one function:
nothing is taken in, no cursor moves, withdrawals are honoured. A disable that
commits during the write itself still raises `PolicyRefused`, after them. Left: the X
module's own poll paths (`networks/x/services`) do not go through the Host.

**13. A delivery report** marks nothing after 30 days, and housekeeping removes
it. Reply tokens and private text already expire there.

**Added 1. No account named.** The item goes to the one account whose secret
verified the delivery; with two it is dropped and counted; while another
account's secret cannot be read it is asked for again. A poll is unchanged.

**Added 7 and 11. Opt-out words.** `is_opt_out_request` reads what a person
sends. `is_opt_out`, the floor on what is sent, is unchanged.

| word | counts | why |
|---|---|---|
| unsubscribe | at the start | only about being messaged |
| stop | alone, or at the start before a sentence mark or contact words | "stop the payment", "stop by tomorrow" |
| cancel | alone | orders and bookings |
| الغاء, إلغاء | alone | "إلغاء الطلب" |
| توقف | as stop | "توقف الجهاز" |
| إيقاف, ايقاف | as stop | "إيقاف البطاقة" |
| an organisation's own | at the start | the organisation chose it |

"Alone" allows punctuation, a short courtesy and words that name the messages
(`_BESIDE_OPT_OUT`). The contact words are `_ABOUT_CONTACT`. "إلغاء الاشتراك"
counts, as the Arabic of "unsubscribe"; "cancel my subscription" does not. When
in doubt the message is an opt-out, so "Stop, that is the wrong address" is one.

**Added 17. An edit with the same words** supersedes nothing. Each row keeps a
salted SHA-256 of the words (16 random bytes per row). It is not keyed, so
someone who reads the database could test guesses of a short message. It goes
when the platform deletes the message, when what came from it is erased
(opt-out, expiry, consent withdrawn) and with the row.
Where the organisation keeps no private text (`max_days` 0) no digest is kept,
so every edit there counts as new words. A text already released loses its
digest when its expiry passes or consent is withdrawn (tested).

## Known limit

A restriction or `never_reply` set by mistake cannot be lifted by anyone yet.
