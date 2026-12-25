# LINE terms and messaging rules, as read on 2026-12-23

Read as published text; wording is paraphrased. A person must confirm before production.
Pages are under `https://developers.line.biz/en/`.

| Rule | Page | What the module does |
|---|---|---|
| Webhook: base64 HMAC-SHA256 of the raw body with the channel secret, header `x-line-signature`; no timestamp on the page. Each channel has its own secret; reissuing one ends the old one | docs/messaging-api/verify-webhook-signature/ | `verify_webhook` with the account's `webhook_secret_ref` |
| Reply token: once, within one minute of the webhook; the limit may change | reference/messaging-api/, "Send reply message" | expiry is the event time plus 60 s, then push; a 400 "Invalid reply token" sends nothing and goes on as a push after every gate is asked again |
| Push: friends, joined groups, and users who wrote within 7 days. 200 is returned even to a blocked user, who receives nothing | reference, "Send push message" | floors `answer_only` and `not_blocked`; each message sets the reply window to 7 days |
| Retry key: `X-Line-Retry-Key`, a UUID, on push and not on reply; 409 means already accepted; kept 24 h | docs/messaging-api/retrying-api-request/ | the journal's effect id on every push |
| 429 sends nothing; no header names a time; the body's `message` tells a rate limit from a quota | docs/messaging-api/handling-http-429-errors/ | rate limit: wait (the module's choice, 60 s); quota: refused |
| Text at most 5000, counted in UTF-16 code units | reference, "Text message"; docs/messaging-api/text-character-count/ | floor `text_length` |
| Unsend: the message should not be seen or used later | reference, "Unsend event" | event `line.unsend` deletes |
| Follow is a new friend or an unblock; unfollow is a block | reference, "Follow event", "Unfollow event" | events `line.follow`, `line.unfollow` |
| Redelivery is off by default; the same `webhookEventId`; may arrive out of order | docs/messaging-api/receiving-messages/ | a message is stored once by its id |
| `standby` mode: do not send | reference, common properties | follows ignored, and messages too apart from a request to stop; blocks and unsends honoured |
| Store beyond 24 h only after telling users; friend and group information never beyond 24 h | terms2.line.me/LINE_Developers_user_data_policy?lang=en 3.2.3 (revised 2023-10-01) | profile notice. NOT enforced in code; no profile lookup, no groups |
| Delete when use ends or on request | same, 3.5 | the organisation's duty; not enforced by this module |

Not read: LY Common Terms, Official Account Terms and Guidelines (Japanese), privacy policy.
