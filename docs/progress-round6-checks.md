# Round 6: the module check, the database roles, the runner and the starters

Findings 1, 2, 7, 19, 20, 22, 23 and 24 of the round 6 review. Branch
`r6-checks`. The tests are `tests/test_round6_checks.py`.

## What was wrong, and what holds now

- **1, one SDK, two owners.** The module check kept only messages that began
  with the module's package, and the duplicate-owner message began with the
  SDK. Now each owner is told (`sdk_has_two_owners`), and `start` refuses too.
- **2, unseen requests.** A stand-in that took no new attribute, or dropped it,
  left a placeholder that the stub check cleared, so a request before a refusal
  passed. Now such an object is wrapped and its requests are counted. Calling
  any other method of the wrapped object, or giving an `http` with no async
  `request`, is `stand_in_unobserved`: the adapter is not certified.
- **7, database roles.** `01-roles.sh` granted `kazsocial_app` every table the
  owner made, the shared identity tables among them, and the supported
  preparation refused to run beside those grants. The script now makes no
  application role and no default grant, and gives the owner CREATEROLE.
  `scripts/migrate_database.py` migrates and then runs
  `prepare_runtime_role`.
- **19, the runner.** `PYTEST_ADDOPTS` no longer reaches collection or a part.
  The example and LINE wrappers (`tests/example_runs.py`) fail on a skipped
  test or on a written test function that did not run, and run every test file.
- **20, starter names.** `new_module.py` refuses a distribution or package name
  that is installed, importable or used by an example, whatever the prefix.
- **22, dates.** A whole ISO date and a zero-padded day before a month's name
  count. A month alone (`2026-08`) still does not.
- **23, 24, the guides.** A thread is needed only for the `conversation`
  binding, and the reply window is stated apart. The three `ChannelPort`
  methods that take no connection are named.

## An existing installation (finding 7)

Run `deploy/postgres/upgrade-roles.sql` once as a superuser, then
`scripts/migrate_database.py`. An outside database (Helm) needs the same: an
owner with CREATEROLE and ADMIN on the application role, and no default
privileges for that role.

## Findings 8 and 9

They need no code: nothing was ever released under the project's old name.

## Still open

- The image's `migrate` role (and every other role) is not wired:
  `deploy.container_image` is a stub, and the image installs no database
  driver. So the compose and Helm files do not run the migrate step by
  themselves; their comments say so.
- Nothing grants `kazsocial_dispatcher` its columns. The init script's old
  comment said the migrate step would.
- The check does not compare the dates written in a terms notice with its
  `terms_read`.
