# WhatsApp terms and data duties, read 23 December 2026

| Rule | Page | What the module does |
|---|---|---|
| Opt-in before contacting a person | whatsappbusiness.com/policy | Never starts a conversation (floor `reply_only`). |
| Free-form messages only within 24 hours of the person's last message; after that, approved templates only | same, and .../messages/send-messages | Floor `service_window`; templates are held. |
| Honour opt-out and blocking | whatsappbusiness.com/policy | Opt-out word becomes a block; floor `opt_out`. |
| A prompt, clear path to a person | same | Floor `human_path` checks only that an address is stored. The organisation must tell people about it. |
| Data only as needed to support the conversation; no profiles; nothing shared with other customers | same, and facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform (updated 23 September 2026) | Keeps no words in its own tables. |
| No training or improving AI models on platform data (exclusive fine-tune excepted); general AI assistant providers barred | Meta terms, section 4.7 | Recorded as a profile notice. Not enforced by code. |
| Text at most 4096 characters | .../messages/text-messages | Setting `wacloud.reply.max_chars`. |
| Webhooks signed with HMAC-SHA256 of the body; retried up to 7 days; duplicates possible | .../webhooks/create-webhook-endpoint | `X-Hub-Signature-256` checked; the store refuses a second copy. |

Not proved: that the signature covers the exact raw bytes (the page says "payload"); the
`biz_opaque_callback_data` field on the send request (only the status webhook reference and
a search summary mention it, not the send reference page I opened); the `recipient` field for
business-scoped ids (the send guide has it, the API reference does not); the meaning of an
opt-in word (`start`), which is this module's own choice.
