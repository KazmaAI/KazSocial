# Where the guide failed, building a Matrix module (kept as I went)

Ratings: blocker, wrong, missing, unclear. "No local checks" marks a cost that
came only from not being able to run anything on the development PC.

## Before the first run

1. **missing** Section 3 says `new_module.py` gives a working starter, but the
   copy keeps sample code tied to it (`checks.py`, `http_call.py`, a test file
   of guide demos). "Replace or delete each" does not say that `tests/` imports
   them, so deleting one means rewriting the tests. Wanted sentence: "The
   starter's tests import these; delete those tests with them."
2. **missing** Joining a room. A Matrix account receives nothing until it
   accepts an invitation, which is a write to the platform. The guide's only
   write paths are permit-bearing actions (section 3, "The effect journal");
   nothing says whether `fetch_new` may write. I join direct, unencrypted
   invites inside `fetch_new`. Wanted: "An intake method may / may not make the
   writes the platform needs in order to receive."
3. **missing** A person leaving the conversation. `EventEffect` has `BLOCKS`,
   `DELETES`, `DELETES_PERSON`, none for "gone from the conversation". I report
   `BLOCKS` and check membership before the send. The guide does not say what
   `BLOCKS` does to a reply that is already waiting. (Observed in the end to
   end run: pressing approve afterwards sent nothing and recorded no
   publication.)
4. **missing** A deactivated account. Matrix's API does not report it (the
   deactivation endpoint says erasure sends no redactions), so
   `DELETES_PERSON` cannot be raised. Not the guide's fault; but the guide
   could say what a module should record when a platform cannot report it.
5. **missing** A redacted *edit*. An edit is reported under the original's
   `external_id`, so a redaction of the edit event names an id the core never
   stored. The edited words stay. No way in the guide to say "this other id is
   part of that message". Wanted: an `edit_external_id` field, or a sentence
   saying how to handle it.
6. **missing** End-to-end encryption. `Capability.END_TO_END` exists for staff
   channels only. A network has no declared way to say "this message could not
   be read": nothing reaches staff. I used a `HELD` id, a profile notice,
   `extras`, and a log line.
7. **unclear** "The idempotency key" (section 3) says to give the platform
   `effect_id`, and elsewhere "a timeout after the request left is UNKNOWN,
   never a second request" and "`reconcile` only reads: it never sends". So a
   platform whose repeat is provably safe (Matrix transaction ids) may not be
   repeated. Wanted: "Even when the platform's key makes a repeat safe, do not
   repeat; [or: you may]."
8. **missing** `reconcile(ctx, account_id, effect_id)` gets no conversation.
   The guide lends `journal.get` but does not list the record's fields. I scan
   the recent `/sync` for my transaction id.
9. **missing** A per-account value that is not a secret (the homeserver URL).
   `module_config` is per module, settings are per organisation, and a text
   column in a module table is treated as content that a deletion must clear
   ("When the check cannot guess a value"). I put the URL in the vault with the
   token. Wanted: how to store per-account configuration.
10. **missing** A token the platform refuses. `AccountStatus.NEEDS_REAUTH`
    exists, but `runtime_needs` lends nothing that sets it.
11. **missing** A sync/poll cursor the platform no longer accepts, and the
    first poll of a new account (history): the guide says nothing about either.
    Matrix's spec defines no error for a refused `since` token either; I treat
    any 400 with a token as refused (my guess, unproved against a real server).
12. **unclear** Section 2 tells me to read the terms but not what to do when an
    organisation runs its own server with its own terms: a profile is one file
    for everyone.

## From the first run (run 51597604173)

13. **unclear** Module check, `platform_terms`. Exact message: "problem:
    matrix.network: A profile that turns a network on must record the platform
    terms." / "what to do: Record the terms in both languages, with a date and
    an https page." My profile had a notice with both languages, an https
    `source` and `terms_read = "2026-12-24"`. The message does not say what is
    missing or in which notice. I guessed the date must also be written inside
    the `en` and `ar` text, and gave every notice a `source`. Wanted: "Write
    the date inside both texts" in section 3, and the same in the message.
14. **blocker** (until worked around) Module check,
    `does_not_complete_against_its_own_simulator`. Exact message: "send_private
    does not complete against its own simulator (refused)". It was not my
    simulator: it was the check's stand-in, which answers every request with
    status 200 and the one `HTTP_ANSWER` body. An adapter that reads before it
    sends (is the room encrypted? is the person still there?) must make one
    body satisfy every endpoint, and may not treat "200" as an answer. The
    message names neither the refusal's `detail` nor the request. Wanted: "The
    same `HTTP_ANSWER` answers every request of a method; put every field each
    of them reads in that one body", and the refusal's detail in the message.
15. **wrong/unclear** A send refused with `rate_limited` and `not_before`
    leaves a `conv_publications` row in state `failed` with the reason, then a
    second row `published`. The guide says "The reply waits"; it does not say a
    failed publication is recorded.
16. **unclear** No local checks: three test-side mistakes of mine (a simulator clock that
    was not strictly increasing, and 13 and 14) each needed a run of several
    minutes to see.
17. **unclear** Section 4 says the check calls wired methods against "a client
    that ... answers status 200" and section 3 says "a simulator that answers
    only for ids it knows must know the ids the check sends". Neither says the
    error "against its own simulator" means the check's stand-in when the
    adapter has no `for_check`.
18. **missing** The fields of `ReceivedInteraction`, `OutgoingContent` and
    `ConnectedAccount` are not listed in the guide (those of
    `NetworkCapabilities`, `ProposedAction` and `OutboundRequest` are). I read
    `conversations/ports.py`, which the guide names, and, not named for this,
    the `RefusedBeforeEffect` class in `kernel/errors.py`. Wanted: the two
    records' fields beside the method block.

## What worked at the first try

`new_module.py` (ids, prefix, Arabic title, entry point, private-kind uuid);
installing the copy; the table, row security and private-kind migration; the
manifest, options and profile loading; `runtime_needs`; polling started by
`runtime.start()` for two accounts; the guide's "empty database to one
approved reply" steps with my network swapped in, `add_module` included; the
approval card, one press, one send; edits, redactions, opt-out words in both
languages, the rate limit on poll and on send, and `reconcile` after a lost
answer. Second run: module check "No problems", 7 tests, 20 of 20 end to end
(run 51599491922).

## Not proved

Nothing was run against a real homeserver. What a real server answers for a
refused `since` token, and whether it echoes `unsigned.transaction_id` on an
initial sync for a lost send, are assumptions built into my simulator. The
terms of homeservers other than matrix.org were not read. The full text of the
Client-Server specification page was read only in parts (it is too long for one
fetch); the rest came from the specification's source files.
