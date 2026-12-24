# Round 6b: the approval desk and the chat apps

Branch `r6b-desk`. Items intake-0, intake-1 (same as modules-2), intake-2,
intake-3, modules-1, modules-3 and modules-13 of the round 6 review. All
reproduced: `tests/test_round6b_desk.py` failed on the unrepaired code.

## What was wrong, and what holds now

- **intake-0.** The Telegram adapter called every chat direct, so a link code
  typed in a group made the group the member's private chat. Now only Telegram's
  `private` is direct; a group, a supergroup, a channel and a missing or unknown
  kind are not. The store then spends the code and links nobody. `/link@bot
  <code>`, which a group command may look like, is read too, so that code is
  spent as well. The Slack example calls only a `D...` channel direct.
- **intake-1 / modules-2.** A refused press raised out of the webhook. Now the
  desk handles each message by itself: a refusal is told to the presser, the
  other messages are handled and the delivery is answered 200. Database faults
  still raise. A card id that is not a UUID is ignored. A member who already
  decided, and a card past its time by the database's clock, are refused in
  words before the database's trigger would raise.
- **intake-2.** Telegram: a failure before the request leaves, and an answered
  401, 404 or 429, are retryable refusals. An answered 400 or 403 raises the new
  `RefusedByApp`, and the card is settled. A timeout, a 5xx and an unreadable
  answer stay unknown. The Discord and Slack examples follow the same rule.
- **intake-3.** A card that left but whose row could not be written stays done,
  with its message id in the journal. Three tries are made, then
  `ApprovalDesk.clear_cards` writes the row from the journal, so the words can
  be cleared like any other card's.
- **modules-1.** Each press with a `callback_ref` is answered once, within 2.5
  seconds, after the decision is stored. A failed answer changes nothing.
  Telegram now sends `answerCallbackQuery`.
- **modules-3.** The Discord example sends the desk's payload as `custom_id`,
  returns `IncomingMessage` for presses and for `/link`, posts each card to the
  member's direct message and answers presses.
- **modules-13.** `OutgoingCard.expires_at` is the stored expiry. A late press
  is told that the card expired.
- The desk also handles a command that carries no `text`.
- Outside this area, two small migrations let the desk finish a card's record
  without reading other modules' tables: `effects/0011_effects_noted.sql` and
  `conversations/0038_version_text.sql`.

## Choices

- The answer to a press is not a journaled effect and does not ask the stop
  switch. It is the answer to the chat app's own request, with fixed words. A
  journaled answer that timed out would leave an unknown effect for a person to
  resolve.
- 401 and 404 are retried, because an administrator can put a token or an
  address right; 400 and 403 are not.

## Still open

- A link made before this repair that holds a group's chat id still gets cards.
  It must be unlinked and linked again. Telegram group ids are negative.
- A text decision (`approve <id>`) that is refused is not answered: the desk has
  no other send to tell the sender with.
- An app that must be answered in the body of the HTTP reply is not supported.
  Discord may expect status 202 when a press is answered by callback; the
  webhook answers 200. Not verified against Discord.
- The Discord example registers no `/link` command (`register_commands` is a
  stub) and does not answer the command interaction.
- A press in a suspended organisation or a closed channel is refused as before,
  and not answered.
- The option `channel.feature.acknowledge` is still declared a stub.
