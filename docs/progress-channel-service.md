# Channel service, editing from chat and notifications (branch telegram-desk)

Nothing here has been run: tests are forbidden on this PC. Done: `--collect-only`, imports,
`gen_catalog.py` and `gen_guide_contracts.py` checks. SQL and migrations were read, not loaded.

## Built
- Edit from chat (channels 0013, governor 0033). Over the network's limit is refused with the limit
  named, and the edit stays open. Old cards are rewritten on every connection that is on.
- `ChannelService`: connect, disconnect, health, menu, links, mention gate, send to a member, cards
  to a member or group, update cards, `/link` and `/help`, the outbox (channels 0014), receipts and
  unknown outcomes. `channel.manage` or the member's own link is checked in the service.
- Notifications (channels 0015, the port being the contract): rules, bell, preferences, push
  subscriptions, quiet hours, digests, escalation, once for each member and event.
- `RuntimeNeeds.objects`, lent to Telegram for `send_file`. `Runtime.notifications`.

## Choices
- Migration 0015 drops the rule and notification columns the port has no use for.
- X declares no text limit here: a count in UTF-16 units refused valid posts with long addresses. X's own count comes separately.
- A queued send's words are emptied when it ends. An unknown send is never sent again.
- A time zone that cannot be read holds the notice. Windows needs the `tzdata` package.
- Digests use the zone of the member's quiet hours, else UTC.

## Still open
- Nothing schedules `deliver_due`, `send_digests` or `escalate_unread`, and no event calls
  `on_event`. The runtime worker has to.
- Recipient kinds `account_owners` and `webhook` name nobody. No notifier is wired, so only the
  bell and chat reach a member.
- The wording of a notice is kept until the member is deleted (text_columns.toml says `gap`).
- A card posted to a group keeps its words; no cleanup follows it.
- Cards rewritten after an edit or `update_cards` are not retried when that fails.
- Stubs left: incoming, sender rule, groups, button handling in the service, voice, files,
  threads, sent-message edits.
