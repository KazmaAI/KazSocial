# Progress: branch `fix-privacy`

Base 5cbd22d. Six findings from the intake review, each reproduced by a test
that failed before its fix.

## Built

1. A deleted, expired or opted-out person's words. New migrations:
   `privacy/0002_hold_keeps`, `conversations/0011_erase_derived`,
   `channels/0007_erase_cards`, `agent/0002_erase_derived`,
   `memory/0002_erase_derived`, `networks.x/0003_deleted_authors`.
   The decision for every text column is `tests/text_columns.toml`, checked by
   `tests/test_text_survival.py`. A draft of a gone source is discarded, its
   approval cancelled and its cards expired; `record_publication` refuses it
   before the network call, and the desk opens no request or card for it.
2. `timeout_s` is one deadline for the whole exchange.
3. A redirect to another origin drops every header but accept,
   accept-encoding, accept-language and user-agent; a body is not carried.
4. No query and no user info in a log line, repr or exception URL.
5. Only ordinary public unicast is public.
6. Telegram, Slack, Discord, Bluesky and Mastodon give no message or item for
   an odd body. The two starters parse nothing.

## Choices

- A draft version written from a gone source is stored blank and the draft is
  marked. Raising there ended a flow run in a database error.
- A network's own deletion ignores legal holds. A hold keeps derived text on
  expiry and opt-out, but never permits a send.
- A staff or job removal of a `conv_people` or `conv_interactions` row is
  refused in SQL while a hold in force covers any class that would go with it,
  unless the network already deleted the row (`conversations/0012`). A
  `deletion_wins` rule for that class lifts the refusal. A removal that goes
  ahead has its own cause, `removed`.
- The same applies to clearing a whole organisation: its rows cannot go while
  a hold is in force, so the hold is released first. Organisation rows do not
  cascade: every foreign key to `tenants` refuses, as before.
- The next expiry run after a release clears what the hold kept
  (`derived_swept_releases`, `conversations/0013`, `privacy/0003`,
  `channels/0008`, `memory/0003`).
- Once any hop of an HTTP request has left, no failure is
  `DeliveryNotStarted`.
- An opt-out also clears the person's private interaction text.
- NAT64, 6to4, Teredo and IPv4-compatible addresses are refused whatever they
  embed. An IPv6-only host with DNS64 cannot reach IPv4 servers.

## Known debts

The `gap:` entries of `tests/text_columns.toml`:

- `approval_decisions.comment`: the governor's guard lets no decision change.
  No code writes a comment today.
- `channel_outbox.payload`, `notifications.*`, `jobs.*`, `dead_letters.*`,
  `x_account_activity_events.payload`, `eval_*`,
  `moderation_results.override_note`, `idempotency_keys.response_body`: no
  code writes them today and they name no source.
- `agent_steps` and `tool_calls` of a run with no draft.
- `x_community_notes.summary` names no author.
- A chat message linked to no approval request is not traced to a person.
- Other things that still ignore holds: the 30-day expiry of a private source
  text, on the job run and on a read (unchanged); the older trigger that
  empties private text when a person is removed, reached under a hold only
  when the hold covers none of the classes above (`members`, say); a direct
  delete of a draft, memory or message row by its own route; and nothing stops
  a `legal_holds` row itself being deleted.
- After a release, the clearing waits for the next expiry run.

## Checked

After the review corrections the same test files ran in four parallel parts,
each with its own database: 95, 209, 67 (3 deletion-proof skips without
`KAZSOCIAL_TEST_PG_CONTAINER`, which pass with it) and 274 passed. The catalogue
is current. `python -m kazsocial.testing` passed for `slack.channel`,
`discord.channel` and `bluesky.network` before the corrections.
`mastodon.network` fails it with `no_binding` for `mastodon.send_private`, with
and without this branch's change. The whole suite and
`tests/test_module_template.py` were not run.

## Next

- Module check (another builder's code): feed each adapter's `parse_webhook`
  the odd bodies of `tests/test_http_limits.py` and require `()`; require a
  clear for every text column of an outside module.
