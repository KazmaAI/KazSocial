# Channel service and editing from chat (branch telegram-desk)

Nothing here has been run: tests are forbidden on this PC. Done: `--collect-only`, imports,
`gen_catalog.py` and `gen_guide_contracts.py` checks. The SQL and both migrations were read, not loaded.

## Built
- Edit from chat. An Edit button on apps with buttons and a way to reply. A press opens one pending
  edit (channels 0013, 10 minutes, used once, no words stored). The member's next plain text in that
  direct chat becomes the next draft version, written by them. Old cards of this connection are
  rewritten; the flow loop opens a new request and new cards.
- Governor 0033: under a second approver, anyone who wrote a version of the draft cannot approve it,
  and their vote (or one lent by them) does not count.
- `ChannelService`: connect, disconnect, check_health, register_commands, issue_link_code,
  redeem_link_code, unlink, mention_gate are wired.
- `RuntimeNeeds.objects`, lent as `get` to a channel that declares it (Telegram).

## What holds
- An edit decides nothing; an approval of the old version cannot send the new one (existing triggers).
- Editing needs the right to decide the request plus `draft.edit` and `approval.edit_and_approve`.
- A connection is stored off and turned on only after the app accepts it.

## Choices
- The edit uses the conversation store's `add_version`; `DraftService.edit` stays a stub.
- The command menu publishes `/link` only: the desk reads no other slash command.
- A failed health check stores `last_error_code` and leaves the status.
- A webhook secret is made only for Telegram; other apps issue their own.
- A link code is made only by its own member, and only with one active bot of that kind.

## Still open
- Notifications, not built. The port and the tables disagree: `NotificationRule` (recipients,
  media, urgency, digest, escalation) against `notification_rules` (one target, min_severity), and
  states `held` and `in_digest` are refused by `notifications.status`. Which one changes is a
  decision, then a migration and the store.
- Stubs left: incoming, sender rule, groups, send, both cards, card update, buttons, run command,
  voice, files, threads, edits, outbox, receipts, unknown outcomes.
- Cards of the old version on other connections are voided but not rewritten. A rewrite that
  fails is not retried. An app without edits keeps the old card.
- connect, disconnect, health and unlink do not check `channel.manage`: the caller (API) must.
- No object store adapter is wired, so `send_file` still needs one from the caller.
- A text too long for the network is saved as a version; the governor judges it when the new
  request opens.
