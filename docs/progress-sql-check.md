# SQL read-through before the first full test run (branch sql-check)

Nothing was run against a database. No test was run.

## Repaired

- `agent_steps` had no `error_code` column, which the record store writes and
  reads (agent 0004, `tests/text_columns.toml`).
- An organisation's purge would have failed on the rows that modules' guard
  triggers keep (tenancy 0014). It now turns the update and delete triggers of
  those tables off for its own transaction, and asks for a legal hold again
  once they are locked. Writes by other organisations to those tables wait
  until the purge commits.

## Not covered

- No PostgreSQL parser was on the PC, and none was downloaded. So syntax,
  types and PL/pgSQL bodies are not parsed. Parsing every migration with
  `pglast` (a local, parse-only package) would close most of that.
- SQL built from f-strings or variables, parameter types, and the columns a
  function or a `select *` returns are checked only in part or by eye.

## The checker

It is outside the repository, in the owner's Claude work folder
(`work/sqlcheck/sqlcheck.py`). It takes about 6 seconds:

    .venv/Scripts/python.exe -B <work>/sqlcheck/sqlcheck.py <copy>

Its lines are leads, not verdicts: most that remain are names in f-strings,
functions only the owner calls, and enums that match no column.
