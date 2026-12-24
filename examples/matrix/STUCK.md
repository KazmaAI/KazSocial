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
   `BLOCKS` does to a reply that is already waiting.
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
