# Progress: branch `fix-privacy`

Base 5cbd22d. Six findings from the intake review, each reproduced by a test
that failed before its fix.

## Built

1. A deleted, expired or opted-out person's words. New migrations:
   `privacy/0002_hold_keeps`, `conversations/0010_erase_derived`,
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
- The 30-day expiry of the source text itself does not ask for a legal hold
  (unchanged).
- A hold released after an expiry: the drafts are cleared by the next job run,
  the card text is not.

## Checked

626 tests passed on the whole tree: the new files, the schema, deletion proof,
signing, runtime, send path, flows, conversations and gate tests. The
catalogue is current. `python -m kazmax.testing` passes for `slack.channel`,
`discord.channel` and `bluesky.network`. `mastodon.network` fails it with
`no_binding` for `mastodon.send_private`, with and without this branch's
change. The whole suite and `tests/test_module_template.py` were not run.

## Next

- Module check (another builder's code): feed each adapter's `parse_webhook`
  the odd bodies of `tests/test_http_limits.py` and require `()`; require a
  clear for every text column of an outside module.
