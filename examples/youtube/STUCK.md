# Where the guide failed

Blockers first. "PC" marks what came only from not being able to run checks on the development PC.

## Critical

1. **A comment can go out with no person approving it.** Wanted: a module rule that every YouTube reply is
   approved. Guide ("Turning the module on", "Adding a module"): the profile sets
   `governor.public_approval = "required"`, but `add_module` keeps a value already set. An organisation with
   `none` that adds this module therefore sends automated comments unapproved; a floor is not told whether
   anybody approved. Did: a consent setting floor, which is weaker. Not run. Would have helped: "A floor may
   require approval: ...", or "`add_module` refuses when the module needs a stricter value".

## High

2. **Revoked consent: the core gives no way to delete.** `CredentialsRefused` stops all polling and keeps
   what waits (section 3, "When the platform refuses the credentials"); `runtime_needs` lends no
   `mark_content_deleted` or `erase_person`. Did: `fetch_new` reports every tracked comment as `DELETES`
   first and raises only when none is left (ran: passed). **Still broken in this module:** if a send meets the
   revocation before a poll does, the account goes to `needs_reauth` and the words stay. Sentence: "When
   consent is withdrawn, call X to erase everything of this account."
3. **Names stay.** `DELETES` clears words; the people rows stayed (13 counted after revocation; their columns
   were not read). `DELETES_PERSON` needs author ids, which the module would have to store, and such a column
   counts as a content copy.
4. **Deletions and the 30-day rule are the module's own job, and nothing runs it for it.** "Who calls
   `deletions`: the core never does... your own schedule (an operator's job, not the adapter's)". Did: a table
   of comment ids and a recheck inside `fetch_new`. It stops when the account or module is off.
5. **`fetch_new` is never told that its batch was committed.** The module records the version it saw before
   the core stores the message. If that store fails after an edit, the send-time check accepts the old
   approved reply. Not reproduced. Sentence: "Record what you reported only after ...".
6. **One quota for all organisations cannot be stored.** Tenant tables are isolated and a global table is
   read-only at run time (section "Migrations"). Did: a counter in process memory: two workers each spend the
   whole quota, a restart forgets it, and one busy organisation's channel spends the others'.

## Medium

7. **A setting with `choices` and an invented `value_type` passed the module check and failed at install:**
   "The setting 'youtube.automation.consent' does not match its declared type." The guide names only `email`
   and never lists the types. Had to read the validator (core internals). Cost a run (PC). Sentence: "A fixed
   list has `choices` and no `value_type`"; and the check should refuse an unknown one.
8. **Which kind is a comment under our video?** Public "stop" counts only for `conversations.mention`, a
   named handle, or a reply to our publication. YouTube has one level of replies, so an answer to our reply
   points at the top comment. Used `conversations.mention`.
9. **`start_connect`/`finish_connect`:** the guide does not say where the state and redirect address live,
   whether `finish_connect` saves the account, or who calls `disconnect`. Guessed all three; `disconnect` was
   never run end to end.
10. **The application's client secret has no vault home:** it is installation-wide and the vault is per
    organisation. Put in `module_config`.

## Low

11. The check reported "a wired method raised TypeError" without the exception's message. The cause was mine:
    I passed `reason=` to `ContentGone` and `CredentialsRefused` (the guide shows `(message)`). Cost a run (PC).
12. The check replies to `post-0`/`post-1` as well as `in_reply_to_external_id-harbour`; the guide lists both
    without saying which call gets which, so a simulator that knows only one raises `ContentGone`. Cost a run (PC).
13. The check calls `disconnect` on the same `for_check` client it sends with, so a simulator that honours
    revocation must be told to be lenient. Added before it was seen to matter.
14. `new_module.py` titles the platform "Youtube"; the brand is "YouTube".
15. `reconcile`: the guide's table is `id` and `external_id`. Finding our reply also needs what was sent: kept
    a uuid digest of our own text, a form the guide does not mention.
16. The check prints `problem: 'conversations.approval.reply' is not wired yet` and then `No problems`. The
    guide explains it, far from section 4.
17. Google's pages leave several behaviours unstated (see TERMS.md); the simulator assumes them.

## Worked at the first run

The copy command and the offline install; the module loading; migrations, row security and the deletion
step; the module's own four tests; the guide's printed `first_reply.py` setup with `add_module` (once the
setting was right); and then every end-to-end step, including the lost answer, which `reconcile` settled as
published with no second send.
