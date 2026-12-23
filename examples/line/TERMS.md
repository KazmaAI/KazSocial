# LINE terms and messaging rules, as read on 2026-12-22

Read through a page-to-text tool, so wording is paraphrased. A person must confirm before production.

| Rule | Page | What the module does |
|---|---|---|
| Webhook: base64 HMAC-SHA256 of the raw body with the channel secret, header `x-line-signature`; no timestamp | developers.line.biz/en/docs/messaging-api/verify-webhook-signature/ | `verify_webhook` |
| Reply token: once, within one minute (LINE may change it) | developers.line.biz/en/reference/messaging-api/nojs/ (search result) | token held in memory, older than 60 s means push |
| Push: friends, joined groups, and users who wrote within 7 days. 200 is returned even if blocked | reference, "Send push message" | floor `answer_only` (stricter); a block seen by this process refuses |
| Monthly message quota by plan; 429 | docs/messaging-api/sending-messages/ | 429 is `refused`, no number declared |
| Text at most 5000, counted in UTF-16 code units | reference (validation error text); text-character-count page | floor `text_length` |
| Unsend: the message must not be seen or used later | docs/messaging-api/receiving-messages/ | `unsent()`; the host records it |
| `standby` mode: do not send | reference | event ignored |
| Redelivery: deduplicate by `webhookEventId`; may arrive out of order | receiving-messages | stored once by external id |
| No mass requests, no repeated messages, no attribute inference, no invalid user ids | docs/messaging-api/development-guidelines/ | no broadcast (held), answers only |
| Consent; store beyond 24 h only after telling users; friend and group information never beyond 24 h | terms2.line.me/LINE_Developers_user_data_policy (revised 2023-10-01) | profile notice. NOT enforced in code; no profile lookup, no groups |
| Delete on leaving or on request; no other use; no sale; no linking across services | same, 3.2 and 3.5 | organisation's duty; not enforced by this module |
| Proxy sending only on the user's explicit request (3.3) | same | not applicable: the account answers as itself |
| No AI-training clause found in the Developers Agreement (2025-02-03), API terms (2023-10-01) or User Data Policy | those pages | KazmaX's own floors apply |

Not read: LY Common Terms, Official Account Terms and Guidelines (Japanese), privacy policy.
