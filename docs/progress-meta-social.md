# meta-social: the Messenger and Instagram networks

No test was run (owner's rule). Checked by reading, `compileall`, importing the
modules, `pytest --collect-only`, and `gen_catalog.py --write` and `--check`.

## What was built

- `networks.messenger`: private messages of a Page. Signed webhook in
  (messages, edits), one send inside 24 hours, Facebook Login connect,
  disconnect, thread read, person lookup, simulator, check fixtures.
- `networks.instagram`: direct messages, story replies and mentions, comments,
  mentions, unsent messages in; direct message, private reply to a comment,
  public comment reply, mention reply, comment deletion, image, image carousel
  and image story out.
- Migration `0002_token.sql` in each: the vault reference of the Page token.
- The connect state is a vault secret: no new table.

## Pages read, 25 December 2026 (developers.facebook.com)

No page showed a date except where given.

| Address (under https://developers.facebook.com) | What it means for the code |
|---|---|
| /documentation/business-messaging/messenger-platform/policy | 24 hours to reply (7 days after an ad's first message: the shorter is kept). One private reply within 7 days. Automated replies disclose it; automated bots answer in 30 seconds: every reply waits for a person |
| /documentation/business-messaging/messenger-platform/send-messages | `POST /{page}/messages`, `messaging_type` `RESPONSE`; codes 10, 100, 190, 551, 613 |
| /docs/graph-api/webhooks/getting-started, .../messenger-platform/webhooks | `X-Hub-Signature-256` over the raw body; `hub.challenge`; no timestamp |
| .../webhook-events/messages.md, message-echoes.md, message-edits.md | Echoes are skipped; edits are taken. No delete or unsend event for Messenger |
| .../messenger-platform/conversations.md, identity/user-profile.md | 20 newest messages; code 2018218 is "no profile", not "gone" |
| .../messenger-platform/overview/rate-limiting.md | Limits are per hour or second; no wait is named: 60 seconds after 613 |
| /documentation/business-messaging/instagram-messaging/features/send-message.md | "1,000 bytes or less" and "less than 1,000 characters": both are kept |
| .../instagram-messaging/features/private-replies.md | One per comment, within 7 days; live comments only during the broadcast |
| .../instagram-messaging/features/human-agent-escalation.md | A path to a person |
| /documentation/instagram-platform/comment-moderation.md, instagram-graph-api/reference/ig-comment.md | `POST /{comment}/replies`, `DELETE /{comment}`, `hidden` is read before a public reply |
| .../instagram-platform/webhooks/examples.md, fields.md | `object: instagram`; `is_deleted`; comments and mentions shapes; live comments are not taken in |
| .../instagram-platform/content-publishing.md, .../ig-user/content_publishing_limit.md | Limit read before each post; code 9 / 2207042 waits an hour; the page says both 50 and 100, `quota_total` is used |
| .../instagram-graph-api/reference/ig-user/mentions.md | `POST /{ig}/mentions` |
| .../instagram-api-with-facebook-login/get-started.md | `instagram_business_account` of the Page |
| /documentation/facebook-login/guides/advanced/manual-flow.md, access-tokens/get-long-lived.md | Dialog, code exchange, long-lived token, `/accounts` Page tokens |
| /docs/facebook-login/access-tokens/debugging-and-error-handling | 190 with 458 is also what a new user gets: it is a refused sign-in, never withdrawn consent |
| /docs/graph-api/reference/page/subscribed_apps | `DELETE /{page}/subscribed_apps` on disconnect |
| /terms (updated 3 February 2026), /devpolicy (1 December 2026) | Delete on request and when no longer needed; no profiles without consent; honour opt-outs. The core's erasure and opt-out do this |

## Choices

- Floors a machine cannot judge (disclosure, a path to a person, the 30 second
  rule, the publishing limit, hidden comments) answer `needs_person`, so a
  person approves every reply and post. A plain refusal would send nothing.
- A story mention does not open a private send: the policy does not list it.
- Exactly one Page must be granted when connecting.
- Messenger no longer binds `conversations.reply`: it has no public reply.
- Publishing and mention replies are not bound to actions: they need an extra
  in the content that no flow writes.
- Comment deletion passes every floor that concerns saying something.

## Still open

- Not in any page read, so refused or not built: the `HUMAN_AGENT` tag string;
  Messenger's text limit; a signal for withdrawn consent (the deauthorize
  callback's fields, the data deletion callback); a "message gone" code on a
  send; rate codes 4, 17 and 32; `appsecret_proof`'s encoding.
- Assumed, to confirm against a real app: `GET /me/accounts`; the envelope of a
  `message_edit` (sender, recipient, timestamp); `comment_id` or `id` in a
  comment's value; the unit of `entry.time`; the shape of the
  `content_publishing_limit` answer; comment and private reply parameters.
- Messenger postbacks, comments on a Page's posts and its private reply, and
  the `pages_feed` webhook are not built.
- Videos and reels need their container to finish processing, longer than a
  permit lives. Hide, insights and `publishing_limit` (`InstagramActions`)
  stay stubs.
- A private reply is a private send whose interaction has no thread: the
  shared reply-window floor may refuse it. Not proved either way.
- `conversation` reads direct messages only, not a comment's thread.
- App settings for a real app: advanced access, webhook fields, the callback.
