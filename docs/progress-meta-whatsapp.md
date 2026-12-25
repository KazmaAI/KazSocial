# WhatsApp network module (branch meta-whatsapp)

Built 25 December 2026 in `src/kazsocial/modules/networks/whatsapp`. No test was
run (the owner forbids it on this PC): only compile, import, collection and the
two generators. No call was made to Meta's API.

## What was built

- `adapters/network.py`: `send_private` (text or approved template),
  `reconcile`, `disconnect`, `verify_webhook`, `accept_challenge`, `receive`,
  `check`, `floors`, `capabilities`, and `save_account_details`
  (`WhatsAppPort`). Its option `whatsapp.network` stays a stub; each working
  method has its own wired option.
- `adapters/inbound.py`: messages, calls, edits, revokes, failed deliveries and
  the marketing stop and resume. `adapters/floors.py`: a verdict for each floor.
- `migrations/0002_access_token.sql`: `access_token_ref`.
- `settings.py`: `whatsapp.contact.email`, `whatsapp.policy.acknowledged`.
- `simulator.py`, `fixtures.py`, `tests/test_whatsapp_network.py`.
- `INTAKE` is now `webhook`. The `conversations.reply` binding is removed:
  WhatsApp has no public reply.

## Connecting an account (operator)

1. Put the app secret, the verify token and the access token in the vault.
2. `runtime.store.save_account`: network `whatsapp.network`, `external_id` the
   phone number id, `reply_window` `timed`, `webhook_secret_ref` the app secret,
   `webhook_challenge_ref` the verify token.
3. `adapter.save_account_details(ctx, account_id, messaging_account_id, token_ref)`.
4. `runtime.host.open_webhook`, register the address at Meta, and subscribe the
   fields `messages`, `calls` and `user_preferences`.
5. Set the two settings. Record approved templates with
   `runtime.store.record_template`.

## What was read, and what it means for the code

All on 25 December 2026, through a web tool that answers from a page with a
small model, so wording is not quoted from the raw page. A person should open
each once. `D` is
https://developers.facebook.com/documentation/business-messaging/whatsapp

| Page | Rule | In the code |
|---|---|---|
| https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform (updated 23 Sep 2026; whatsapp.com/legal/business-solution-terms redirects there) | 4.7: AI providers may not offer AI as the core product. Platform data does not train or improve a model for others | `no_general_assistant` stays. No training path exists |
| same | 4.1: no tracking or profiling of users, no sharing of the data | No copy and no profile is stored by this module |
| https://whatsappbusiness.com/policy/ | Opt-in before contact; 24-hour window opened and reset by the person; outside it only approved templates; automation needs a path to a person; no speaking as another business. The page read today says last updated 1 Jan 2026; `docs/08-modules.md` says 23 Sep 2026 | The floors below |
| D/getting-opt-in.md | Opt-in names the business and is given by the person | No per-person opt-in is stored, so no send outside the window |
| D/messages/send-messages, D/messages/text-messages.md | `POST /<phone number id>/messages`, v27.0 in the examples; text at most 4096; a 200 means accepted, not delivered; no idempotency key | One request, never repeated; a later `failed` status marks the publication |
| D/templates/overview, D/templates/utility-templates/utility-templates | Only `APPROVED` templates; send by name and language code | `store.template_name`; no parameters, no media header |
| D/business-scoped-user-ids, D/webhooks/reference/messages/text | The user is the business-scoped id (`from_user_id`); the phone number may be absent. Send with `recipient`, a phone number with `to` | `external_user_id` is that id, the phone number only when it is absent |
| D/support/error-codes | Handle by `code`; `error_subcode` is deprecated | 0, 190: sign in again. 4, 80007, 130429, 131056: wait. 2, 131000, 131016 and any 5xx: unknown |
| D/webhooks/create-webhook-endpoint | `hub.challenge`; `X-Hub-Signature-256`; retries for 7 days | Signature over the raw body first; the core drops repeats by message id |
| D/webhooks/reference/messages/status, system, revoke, edit, unsupported; D/webhooks/reference/user_preferences; D/calling/user-initiated-calls | Shapes of each event. Revoke and edit arrive only for numbers shared with the WhatsApp Business app | As `inbound.py` |
| D/embedded-signup/implementation.md | Browser SDK only; no redirect address or `state` | `start_connect`, `finish_connect` not wired |

## Floors

- Refused unless the send answers a stored message or call inside its open
  window: `opt_in`, `customer_window`, `template_approved`.
- `opt_out`: refused unless the person is known not to be blocked.
- `data_for_messaging`: only an answer to a person's own message.
- `human_escalation`: the contact address is stored.
- `prohibited_use`, `government_use`: the organisation typed `yes`.
- `no_general_assistant`, `no_impersonation`, `no_sensitive_identifiers`,
  `no_health`, `no_forward_chat`: refused without that `yes`; with it,
  `needs_person`, because nothing stored can judge the words. So every
  WhatsApp reply waits for a person, whatever the approval setting says.

## What holds

- A timeout or an unclear answer is unknown, and is never sent again.
- A marketing stop blocks every send until the person writes again.
- A changed user id (`system` message) is ignored: see below.

## Still open

- Run the tests and `python -m kazsocial.testing networks.whatsapp` in January.
- A person who changes number gets a new business-scoped id. The core has no
  event that joins two ids, so an opt-out or a block does not follow. The same
  holds for one seen only by phone number and later by id. Needs a core change.
- No stored opt-in, so no proactive template (`privacy.consent` is not wired).
- Template status webhooks are not handled: `receive` writes nothing. Staff
  record a change; a send of a paused template is refused by Meta (132015).
- `reconcile` always answers unknown: no page read names a status query.
- `disconnect` destroys our token; it cannot revoke it at Meta.
- No documented answer was found for withdrawn consent, so
  `ConsentWithdrawn` is never raised. No content age limit was found.
- Not wired: `start_connect`, `finish_connect`, `fetch_new`, `conversation`,
  `publish`, `reply`, `delete`, `lookup_person`, `deletions`.
- Media is neither sent nor downloaded. Groups are ignored. A reaction opens no
  window.
- No profile is shipped. `docs/08-modules.md` still calls WhatsApp unwired.
