# Telegram as a staff channel (branch `telegram-desk`)

25 Dec 2026. **No test was run.** Only `pytest --collect-only`, `py_compile`,
one import and `gen_catalog.py --check`. Everything below was checked by
reading.

## Built

Every method of `ChannelPort` in
[the adapter](../src/kazsocial/modules/channels/telegram/adapters/telegram.py).
Tests: `tests/test_telegram_desk.py`. `tests/test_empty_to_reply.py` expected
`connect` to be `NotWired`; it now expects a connection that works.

## What holds

- The webhook secret is compared in constant time, before parsing.
- The bot token is checked to be path-safe, and no error or log carries it. A
  fault raised by the HTTP client itself is replaced, since it may name the URL.
- A button carries only a reference (1 to 64 of `A-Za-z0-9_.:-`). A URL button
  is refused.
- No `parse_mode` is ever set, so no text is read as markup. `HTML` and
  `MARKDOWN` messages are refused.
- Text is split at 4096 UTF-16 units. The buttons go on the last message, and
  the sent id is all the ids joined by commas. Replacing or deleting a card
  treats every one of them, so no part keeps removed words.
- Arabic lines start with a right-to-left mark.
- A send is made once. When a later part fails, the whole send is unknown.
- An update delivered twice acts once: the desk's stores decide a card once and
  spend a link code once. `update_id` itself is not stored.

## Telegram's pages, read 25 Dec 2026

| Page | Rule | What it means here |
|---|---|---|
| https://core.telegram.org/bots/api (Bot API 10.5, 22 Nov 2026) | `secret_token` is 1-256 of `A-Za-z0-9_-`, sent in a header | `connect` checks it |
| same | message text 1-4096 characters; `callback_data` 1-64 bytes; callback answer 0-200 | split, reference rule, cut |
| same | caption 0-1024; upload 50 MB; `getFile` 20 MB | `send_file`, `download_file` |
| same | commands: 1-32 of `a-z0-9_`, description 1-256, at most 100 | `register_commands` |
| same | a topic name is 1-128; a message can be deleted for 48 hours | `start_thread`; a later delete is refused |
| https://core.telegram.org/bots/faq | about 1 message a second in a chat, 20 a minute in a group; files 20 MB down, 50 MB up | 429 is a refusal; no rate is invented |
| https://telegram.org/tos/bot-developers §4 | a privacy policy the user can reach; keep only needed data | the organisation publishes it, by BotFather |
| same §4.2 | delete user data when asked or no longer needed | erasing and card clean-up in the core |
| same §4.3 | no scraping; no datasets or AI training from Telegram data | chat text is not kept or trained on |
| same §4.4 | encrypt data at rest, key kept apart | a duty of the install |
| same §4.5 | keep the token secret | vault only, masked |
| same §5.2 | no unsolicited messages; do not get around rate limits | cards go only to a member who linked first |

## Still open

- The desk has approve and reject only. **Editing a draft from a chat** needs
  the desk (`channels/services`), which this task did not touch.
- `start_receiving` is refused: no long polling, since nothing takes polled
  updates. `delivery_status` always says unknown: the Bot API cannot tell.
- `send_file` needs `objects` (an `ObjectStorePort`) in the adapter's
  configuration. `build_runtime` does not give one, so it refuses today.
- Voice notes and files are not parsed into `IncomingMessage`.
- A long card sent in part (a later part refused or lost) is recorded as
  unknown with no id, so the parts that arrived cannot be cleared by the
  product. A person deletes them in Telegram.
- `ChannelService.connect` is still a stub, so nothing calls `connect` yet.
- No call was made to Telegram.
