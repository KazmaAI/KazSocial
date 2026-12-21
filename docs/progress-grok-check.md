# grok-check progress

Claude moves this into docs/09 when merging. This branch does not edit
docs/09-progress.md or docs/08-modules.md.

## Where we are

Branch `grok-check`. Group 3 of the third review, profiles, is in progress.
Group 4 has not started.

## What was built

### Third 20 — an extra module needs its own profile and inputs

Commit: `f15c2f6ed32b60148869610793aaf2573bed28a4`.

SQL computes the permitted closure from the selected profile and the
catalogue. `profile_module_catalog` gains kind `member`: the modules a
profile names. `kazmax_profile_member_closure` adds what those modules
require. A module in the call that this closure does not explain is an
independent addition. It must ship exactly one profile, and every input of
that profile must already be stored or be in this call's settings. A module
with no profile, or with more than one, is refused. The root profile's own
input check is unchanged.

Choice: an independent module is accepted when its single profile's inputs
are satisfied. The alternative, refusing every module outside the root
closure, would reject a real second module that does bring its inputs.
Dependencies of an accepted module are part of its closure, so they are not
asked for a profile of their own.

The catalogue now records member rows (`_catalog_rows`). No option was
added. `scripts/gen_catalog.py --check` passed. docs/05 was not regenerated.

Test: `test_an_extra_module_without_its_inputs_is_refused`. It failed before
the fix: adding i18n together with Mastodon, whose dependencies and governor
settings were present and whose contact address was not, stored Mastodon.
The same call with `ops@example.com` stores Mastodon. That second half is a
regression guard; it would also have passed before the fix.

Affected tests run: 226 passed
(schema 92, profiles 28, platform schema 17, gates 37, kernel gates 41,
settlement 3, doc paths 5, storage migrations 3). The schema loaded.
No test was edited to make it pass. No gate was loosened.

### Third 21 — an enable rechecks the dependency closure under the lock

Commit: the commit that adds `0016_module_closure.sql`.

`kazmax_guard_enabled_closure` is a deferred constraint trigger on
`profile_modules`. At the end of the transaction it re-reads the row and
walks the whole requirement closure. A module that is on while something it
requires is off raises, and the transaction rolls back. Direct choice, add,
remove and apply all write `profile_modules`, so they all meet it. The
profile lock is an advisory transaction lock, so it is still held when the
trigger runs.

Choice: a deferred constraint trigger, not a before-row check. One statement
can enable a module and its dependency together. A row trigger would see the
dependency still off and refuse a valid call. The trigger reads the row
again, so a module that ends the transaction off is not checked.

Test: `test_a_deliberate_enable_cannot_skip_its_dependency`. It failed before
the fix. Two connections. The remover holds the profile lock, turns storage
off, and commits only when `pg_locks` shows the enable waiting on that lock.
The enable then commits. Before the fix the result was `security:true` and
`storage:false`. The synchronisation is the lock grant and the waiting lock,
not a sleep. A 30 second statement timeout only stops a lost session.

Affected tests run: 227 passed
(schema 93, profiles 28, platform schema 17, gates 37, kernel gates 41,
settlement 3, doc paths 5, storage migrations 3). The schema loaded.
No test was edited to make it pass. No gate was loosened.

## Settlement

| Item | State | Test |
|---|---|---|
| Third 20 | settled | test_an_extra_module_without_its_inputs_is_refused |
| Third 21 | settled | test_a_deliberate_enable_cannot_skip_its_dependency |

## Where the next starts

Third 36. `kazmax_add_module` still returns void, and `add_module` builds
`Resolved` with `_effective_options` before the write. An option the
organisation enabled outside the profile is reported on the first restore
and omitted on the second, while the database keeps it on. Return the state
read back from the locked SQL operation, and cover an existing option, a
newly enabled one, a restored one, a deliberate off and an unresolved one.

Then group 4, Third 22 to 27 and 37 to 40.
