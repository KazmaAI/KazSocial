# grok-check progress

Claude moves this into docs/09 when merging. This branch does not edit
docs/09-progress.md or docs/08-modules.md.

## Where we are

Branch `grok-check`. Group 3 of the third review, profiles, is in progress.
Group 4 has not started.

## What was built

### Third 20 — an extra module needs its own profile and inputs

Commit: (filled in after the commit).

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

## Settlement

| Item | State | Test |
|---|---|---|
| Third 20 | settled | test_an_extra_module_without_its_inputs_is_refused |

## Where the next starts

Third 21. A deliberate enable (`module_choice_sql` and the module guard)
must validate the whole dependency closure inside the locked database
operation, for direct choices and for add, remove and apply. Prove the race
with two Postgres connections and a forced interleaving: one removes the
dependency, the other enables the module that requires it, and the
organisation must not be left with the module on and the dependency off.

Then Third 36: `add_module` returns the effective state read from the locked
SQL operation, for an existing option, a newly enabled one, a restored one,
a deliberate off and an unresolved one.

Then group 4, Third 22 to 27 and 37 to 40.
