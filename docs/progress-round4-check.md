# Round 4: the module check, the starters and the guides

Branch `fix-check`, base `f3636be`. Tests: `tests/test_round4_check.py`.

## What was wrong, and what holds now

| Item | Was | Holds now |
| --- | --- | --- |
| 16 | An adapter could call the platform, then refuse a bad permit. | Any request before the refusal fails the check. |
| 17 | The intake drive never finished, so a wired intake was not checked. | It runs to the end; a wired intake that raises is a problem. |
| 18, 12 | `for_check` could replace the settings reader, and reached other modules. | `settings` is reserved. Each module gets only its own doubles. A strict refusal counts only before a write. |
| 19 | A table with no words still needed a deletion trigger. | Ids and CHECK-limited text are not copies. |
| 20 | A wrongly typed LINE or Bluesky field broke a batch or was stored. | The one event is dropped. |
| 21, 22 | Printed guide examples raised. | Both languages run as printed. |
| STUCK 13 | "raised KeyError", with no place. | Key, file and line, in both languages. |
| STUCK 14 | A wired send needed check-only hooks. | The check lends a database (`fixtures.ROWS`), a vault, the `runtime_needs` calls and `fixtures.HTTP_ANSWER`. |
| STUCK 15 | "Deletion behaviour proved." and then "no SQL trigger". | The applied schema decides: no copy, no trigger asked and nothing "proved". |
| STUCK 11 | `new_module.py` accepted a taken prefix. | It refuses, names the owner, and `--taken` lists them. |
| STUCK 16, 19, 1 | Not in the guides. | `flows.send_private`, where private words are kept, and notes outside `--into`. |

The strict-limit tests of item 18 first built a module the check refused, so
they drove nothing. They now assert that the module builds.

## Not done

- STUCK 4 to 9, 17 and 18 belong to another builder.
- `tests/test_module_template.py` and the whole suite were not run.
- Stand-in database rows come only from `fixtures.ROWS`; it stores nothing, so
  a method that reads back what it wrote finds the declared row or none.
- A port of a module's own is not lent; `for_check` supplies it.
- `discord` `checks.parse_custom_id` raises `ValueError` on a digit such as `²`.
  It is one event, not a batch, and was left.
