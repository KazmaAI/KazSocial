# Three small debts

Date: 2026-12-23. Branch: `modules-step-5` (equal to `combine` at `ccef151`
when it started). Owned for this task: `modules/channels`, `examples/slack`
and `examples/bluesky`. One test that failed first, the fix, one commit.

## Commits

| Item | Commit | What it settles |
|---|---|---|
| 1 | `9c0f6f3` | `slack.link.code_minutes` reaches the link store. |
| - | `40a4604` | Repair: the injected link store is `self._given_links`, so the desk's own `_links` method stays callable. The channel tests found it (exit 1). |
| 2 | `275830d` | The Bluesky example counts its rate limits per account in `bluesky_rate_counts`. |
| 3 | `6cd73b9` | `PostgresChannelStore.history` is wired: paged, newest first, no secret and no private text. |

## Item 1: the link code's lifetime

The store always used `CODE_TTL` (15 minutes). `PostgresChannelLinks` now
finds the setting the module owning the connection kind declares, whose id
ends with `.link.code_minutes`, reads it through the organisation's
`SettingReader`, and uses at most the store's own upper bound (`CODE_TTL`).

Chosen readings:

- The setting is found by suffix in the module's own declarations, not by a
  platform name. No channel store code names Slack (a test reads the file).
- A module that declares no such setting, or a store with no registries,
  keeps `CODE_TTL`.
- A declared setting that reads as `None`, or is not a positive whole number,
  refuses to make a code. A refused read (the reader's `SettingRefused`)
  propagates. Nothing is written.
- A value above `CODE_TTL` is capped, not refused.
- The desk builds the issuing store with the adapter's module-scoped reader;
  an injected store is used as given.

## Item 2: the Bluesky rate limits

`bluesky_rate_counts` (migration `0002_rate_counts.sql`) has `tenant_id`,
forced row security and one row per account, bucket and window. The buckets
are `points_hour`, `points_day`, `requests_5_min` and `platform`.

Chosen readings:

- The count is an upsert inside one transaction. A refusal raises inside it,
  so a request that did not leave is not counted. Two adapters with nothing
  shared but the database see one count.
- The limits are the module's settings, read through `config["settings"]`.
  A missing reader, a refused read or a value that is not a whole number
  refuses the send. With no database (the module check) nothing is counted.
- `reply` is a CREATE: 3 points and 1 request. `fetch_new` is 1 request.
  Other actions count nothing until they are wired.
- A request that would pass a limit is refused with `RateLimited`, which
  says when it may be tried again: the end of the full window.
- The platform's headers are obeyed when stricter:
  `ratelimit-policy`/`ratelimit-limit`/`ratelimit-remaining`/`ratelimit-reset`
  and `retry-after`. An exhausted header blocks the account until the reset
  (a small number is seconds away; a large one is an epoch, as the real
  response observed by others shows). A stated limit or remaining count
  lowers that bucket's cap for its window. HTTP 429 raises `RateLimited`
  after recording the header.
- The rate-limits page was read again on 2026-12-23 at
  https://bsky.network/docs/rate-limits/ (the page
  https://docs.bsky.app/docs/advanced-guides/rate-limits redirects to it).
  Numbers unchanged from 17 December: 5000 write points an hour and 35000 a
  day per account (CREATE 3, UPDATE 2, DELETE 1), 3000 API requests per 5
  minutes per IP, 30 createSession per 5 minutes and 300 a day per account.
  Recorded in `examples/bluesky/TERMS.md` too.

## Item 3: the message log's history

`PostgresChannelStore.history` reads one connection's events for one chat,
newest first (`coalesce(received_at, created_at) desc, id desc`), paged by
`PageRequest`/`PageOf` with an offset cursor, as `list_links` does.

The log keeps neither the sender nor the chat type and must not return the
body or the button payload. Each record is therefore half filled on purpose:
empty `sender_id`, `chat_type` direct (the kind the desk writes to), empty
`text` and no `button_payload`. A stored kind the port has no word for
(`card`, `callback`) is `MessageKind.SYSTEM`.

## Gates

Run on the tree of `40a4604`, after every item commit.

| Command | Exit |
|---|---|
| `pytest tests/test_small_debts.py` (7 tests) | 0 |
| `pytest tests/test_channel_desk.py tests/test_channel_store_postgres.py tests/test_channel_webhook.py tests/test_guide_answers_slack_a.py tests/test_guide_answers_slack_b.py tests/test_guide_answers_slack_c.py tests/test_guide_answers_bluesky.py` (62 tests, with test_small_debts.py) | 0 |
| `pytest examples/slack/tests/test_module.py` (17 tests) | 0 |
| `pytest examples/bluesky/tests/test_module.py` (11 tests) | 0 |
| `pytest tests/test_kernel_gates.py` (46 tests) | 0 |
| `pytest tests/test_gates.py` (38 tests) | 0 |
| `python scripts/gen_catalog.py --check` | 0 |
| `python -m kazsocial.testing bluesky.network` | 0 |
| `python -m kazsocial.testing slack.channel` | 0 |

The whole suite was not run (the task says not to).

## Debts

- The post-request header write raises if the database fails. The request
  has already left then, so the send is recorded as unknown and reconciled.
- `history` cannot return the sender or the chat type until the log keeps
  them; giving them a column is a data-model change, not this task.

## Review when merged (Claude, 23 Dec 2026)

- A count that failed to read raised a plain error, which the send path records
  as an unknown send. It is now a refusal with the reason `could_not_tell`,
  which `storage.ports.could_not_tell` accepts from any module: the reply is
  kept and tried again.
- A failure to record the platform's headers, or the example's note, after a
  confirmed reply turned it into an unknown send. The reply now stays sent.
- Debt: a reply refused by a rate limit ends as refused, although the refusal
  says when to try again. The send path has no "not before" yet.
- Debt: requests per 5 minutes are counted per account; the platform counts
  them per address, so several accounts behind one address share its limit.
