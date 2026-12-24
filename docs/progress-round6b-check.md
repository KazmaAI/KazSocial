# Round 6b: the module check and the test runner

Branch `r6b-check`, 24 December 2026. Tests: `tests/test_round6b_check.py`.

## What was wrong, and what holds now

| Finding | Was | Holds now |
|---|---|---|
| modules-0 | A channel method got a string as its connection, so an adapter that reads `bot_token` could not pass. | It gets a whole `ChannelConnection` with `bot_token` and `webhook_secret` references. `fixtures.CONNECTION` names other references and settings, and a missing one is said. |
| modules-4 | Anything `parse_webhook` returned passed. | A channel's signed fixture must parse to at least one `IncomingMessage`, each field of the port's type. |
| modules-5 | Only `text`, `varchar`, `json`, `jsonb` and `bytea` were copies. | Every column is a copy unless its type holds no words or the database closes it. Arrays and domains are resolved. |
| modules-6 | The probe was a bare word, read back as text. | The probe is written in the column's type and compared with what the database stored. `fixtures.ROWS` supplies it for any column, and a column the check cannot write is named. |
| modules-7 | A global table had to pass row security, which it cannot. | It is left out of row security and the deletion proof, and must not be writable at run time. |
| modules-12 | The stand-in `execute` returned None. | It counts one row for a table in `fixtures.ROWS`, else none. `execute_many` follows the same rule. |
| modules-15 | Another installed module's readiness fault refused the checked one. | It is printed as a notice. |
| modules-16 | A network named otherwise than `.network` passed with no governor settings. | The check and startup refuse a `NETWORKS` id that does not end in `.network`. |
| modules-17 | A test file skipped at import left the run clean. | `scripts/run_tests.py` stops when a written test is not collected. |

## The review of these repairs

| Fault | Was | Holds now |
|---|---|---|
| Generated columns in the placed row | A `not null` generated or identity-always column was named in the insert, so a correct module of any kind was refused. | No insert of the check names one. A `ROWS` value for one is refused by name. |
| One `ROWS` value in two rows | A unique column named in `ROWS` failed the control insert, and the rehearsal row kept the probe. | The control takes the check's own word where the column accepts it; a unique column with one value only is named. |
| Quoted column | Dropped, so a table holding words could count as holding none. | A column name that is not plain lower-case is refused by name. |
| Empty generated column | The advice was to put it in `ROWS`, which cannot work; `draft_key` could never pass. | One computed from no words is not a copy. Otherwise its sources are named. |
| Definer writes | `begin atomic`, `truncate`, `merge`, quoted names and other schemas were missed. | The whole definition of every definer function is read. |
| Short `external_id` | The made-up id did not fit and every column was blamed. | The ids are cut to its length; a type that takes none is named. |
| Domain CHECK | The column counted as a copy. | A CHECK of literals on the column's domain closes it. |
| Missing reference without `KeyError` | No hint. | `RefusedBeforeEffect` from a method with a connection names `fixtures.CONNECTION`. |

## Choices

- `vector` and number types are not copies. An embedding holds no words, but it
  is derived from them; a module that stores embeddings of network content has
  to delete them itself.
- A network id must end in `.network` even for a module whose own id does.
  The network id and its option are one spelling.

## Still open

- The deletion proof does not read global tables. A `security definer` function
  that writes one through dynamic SQL, or by calling another function, is not
  seen.
- A module whose tables refuse a delete keeps the proof's rehearsal row, and a
  unique content column in such a table is still refused beside it.
- A generated column that is not empty when its sources are (a hash of the
  text) is refused.
- A domain over a domain is treated as a type the check cannot write, so it
  needs a `fixtures.ROWS` value.
- A secret reference in the check resolves to one made-up value. An adapter
  that validates the token's shape cannot be checked with it.

## Runs for the review's repairs

- Unrepaired code, 51618765042: 21 failed, 42 passed. The `uuid` case of the
  `external_id` test failed there because of a fault in the test, fixed with
  the repair.
- Code at 58be55a: 51624390090, 255 passed, 1 failed
  (`test_diagnostics.py::test_every_code_has_its_own_text`, which fails on a
  text already in the base: `intake_did_not_complete`); 51630749098, 142
  passed; 51639136640, 34 passed.
- Not run at 58be55a: the rest of `test_module_template.py` and of
  `test_outside_conformance.py`. Together they pass the 20 minutes a chosen
  run is allowed, and three runs were cancelled there.
