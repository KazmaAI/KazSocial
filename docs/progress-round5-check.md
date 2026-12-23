# Round 5, set C: the module check (branch r5-check, base b8a3e08)

Tests: `tests/test_round5_check.py`.

## 6. The runtime role held more than its own grants

Wrong: only effective table privileges were asked, so an inherited column grant
on `users.email` passed. All 22 ways in the test were accepted before.

Holds: `prepare_runtime_role` asks every role the runtime role is a member of
(inherited, `SET ROLE` only, or admin only) and refuses, changing nothing:
superuser, bypassrls, createrole, replication, a `pg_` role; ownership of any
object; default privileges on tables or schemas; `CREATE` on a schema or the
database; `truncate` or `trigger` on any table; any table or column right on
the four sign-in tables; a write on a shared table, on a column too; any reach
to a view or foreign table without `security_invoker` (extension views aside).

Looked at: `_no_shared_writes` and the `revoke all` (a table-level revoke takes
direct column grants too; no change); the module check's probe role in
`testing/check.py` (made by the check in its own disposable database; no
change); `kazmax.start` and `first_reply.py` (no other role is made).

Not checked: `security definer` functions an operator added, functions owned by
others, large objects, foreign-data user mappings, the `MAINTAIN` privilege
(PostgreSQL 17 and later only), and tables in schemas KazmaX does not create.

## 14. The check did not test account webhook secrets

Wrong: the signed fixture's secret was written into `config["secret"]`, so a
network verifier that read the setting passed and ignored every account.

Holds: the check gives the secret as the runtime does (`verifying_with` for a
network, the argument for a staff channel) and puts a value no account has in
`config["secret"]`. Both guides say so; they no longer tell an author to read
the secret from the config.

Looked at: the stale, altered-body and wrong-secret cases, the parse of the
signed event and the hostile bodies all use the same path now. Staff-channel
verifiers take the secret as an argument; the desk resolves it per connection.
`accept_challenge` has no config fallback by contract (no change).

Tests changed: `test_outside_conformance.py` (three made-up verifiers) and
`test_module_profile_path.py` (one) read `config["secret"]`, the fault itself;
they read `webhook_secret` now.
