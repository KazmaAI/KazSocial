# Telegram's rules, as read on 23 December 2026

The organisation must confirm these pages itself. The Developer Terms show no
version date.

| Rule | Page | What it means here |
|---|---|---|
| "Bots can't start conversations with users." | core.telegram.org/bots | Floor `telegram.floor.person_wrote_first` |
| No harassment or unsolicited messages, 5.2(b) | telegram.org/tos/bot-developers | The same floor; `telegram.floor.not_blocked` (our stricter reading); held `telegram.held.broadcast` |
| Collect and keep only what is essential; delete on request and when no longer needed, 4.2, 4.3 | same | The module keeps no words of its own. Deletion on request is the organisation's duty: the Bot API reports no deletion |
| Data encrypted at rest, key stored apart, 4.4(a) | same | The deployment's duty (disk or database encryption). The module cannot enforce it |
| A privacy policy easy for users to reach, 4 | same | The organisation sets it in @BotFather |
| No data collection for datasets or models, 4.3 | same, and telegram.org/tos/content-licensing | Nothing is trained |
| Do not circumvent rate limits, 5.2(f); about 1 message a second in a chat, 30 a second in all | same, and core.telegram.org/bots/faq | A 429 waits `retry_after`. No number is a setting: the FAQ gives advice |
| Text of 1-4096 characters | core.telegram.org/bots/api#sendmessage | Setting `telegram.reply.max_chars` |
| Opt-out | No page read states one for bots | KazmaX's built-in opt-out words apply |

No page read states a reply window for bots, or that there is none.

# Connecting a bot (by hand)

1. Create the bot with @BotFather. The bot id is the number before `:` in its token.
2. `secret = new_webhook_secret(bot_id)`. Put the secret and the token in the vault.
3. `runtime.store.save_account(...)` with `external_id=bot_id`, `reply_window=none`
   and `webhook_secret_ref`; then `adapter.save_token_ref(ctx, account_id, token_ref_id)`.
4. `key = runtime.host.open_webhook(ctx, account_id)`.
5. Call setWebhook with the address holding that key, `secret_token=secret` and
   `allowed_updates=["message","edited_message","my_chat_member"]`. The module
   does not make this call.
6. Add `/stop` to the organisation's opt-out words
   (`runtime.store.add_opt_out_words(ctx, ("/stop",))`): the built-in word is `stop`.
