# LINE inbound: what platforms report that was not wired

Branch `line-inbound`, cut from `combine` at ccef151. Items are from
`examples/line/STUCK.md` on branch `outside-line`. Tests:
`tests/test_inbound_events.py`.

## Item 1: a platform's deletion is recorded while running (STUCK 1)

- A network declares the report kinds that are events in
  `NetworkPort.EVENT_EFFECTS`. A deletion is a `ReceivedInteraction` of a kind
  declared `EventEffect.DELETES`, whose `external_id` is the deleted message.
  `receive` and `fetch_new` keep their signatures. The default is no events.
- `mark_content_deleted` is wired. `advance_intake` writes the tombstones in
  its own transaction, so a failed write moves no cursor. The existing triggers
  clear the text, close drafts and cards, and tell staff.
- A deletion that arrives first wins: its message is stored without words and
  its work is cancelled. A transaction lock per message id keeps a deletion and
  its message, on two workers, from missing each other.
- A webhook for an account that is off still records its deletions: the
  platform is told the delivery arrived, so it will not send them again.
- Changed test: `tests/test_could_not_tell.py` gains the lock's line
  (`store_sql._hold_ids<store_sql.advance_intake|?`) in two tables, as a new
  statement on the intake path. No existing line changed.
- Not done: a deleted or erased person reported by `receive` (only messages).

## Item 2: follow, block and the like are events (STUCK 16)

- `EventEffect` is `nothing`, `blocks`, `unblocks` or `deletes`. An event
  starts no draft and creates no interaction or intake work. Only a kind the
  module declares is an event; an undeclared kind is a message and must be
  registered.
- `NetworkPerson.blocked_us` is kept by the store (migration 0015). Saving a
  person does not change it. The newer platform time wins; a block wins a tie;
  a time in the future counts as now.
- A newer message clears a block only for kinds in
  `NetworkPort.UNBLOCKING_KINDS` (empty by default).
- The Host drafts nothing for a blocked person. An account that is off still
  records blocks and deletions, never unblocks.
- New port method: `ConversationStorePort.apply_events`.

## Item 3: each account verifies with its own webhook secret (STUCK 11)

- `ConnectedAccount.webhook_secret_ref` (migration 0016) holds the vault
  reference. A module saves it with the account; saving without one keeps it.
- `verify_webhook(headers, body)` keeps its signature. A verifier reads
  `webhook_secret(self.config)`, which inside `Host.webhook` is the account's
  secret, for that call only, and otherwise `config["secret"]`. A module that
  reads `config["secret"]` itself works as before, but ignores the account's.
- Nothing is cached. `SecretStorePort.resolve_accepted` gives the current value
  and, in the built-in vault, the one before it until it is destroyed
  (`destroy_version`). That is the whole acceptance rule: **the old secret is
  accepted until someone destroys it**, or until the next rotation.
- A secret that cannot be read raises `CouldNotTell`.
- `runtime` now declares `security` in `requires`.

## Item 4: a reply token survives a restart (STUCK 10)

- `ReceivedInteraction.reply_token` and `reply_token_expires_at`. The Host
  seals the token with `SecretStorePort.seal_value` (new, with `open_value`;
  the built-in vault has both) before the store sees it.
  `conv_reply_tokens` (migration 0017) keeps only the sealed bytes.
- `services.reply_tokens.take_reply_token` gives it once and empties the row in
  the same transaction, before anything is sent, so an unknown outcome finds it
  used. It answers `none`, `ready`, `expired` or `spent`.
- Emptied when taken, expired (at the take, and by the text clean-up job), or
  when the message is deleted or removed, the person is erased, or opts out.
  A redelivery does not bring a used token back.
- Choices: a token with no expiry is not kept; none is kept longer than 24
  hours; one that cannot be sealed is dropped and the message still taken in.
- A sealed token does not hold its encryption key back from being retired.
  Retiring that key makes the take fail until the token expires.
- Not wired end to end: the send must still pass it (below).

## Tests that changed

- `tests/test_could_not_tell.py`: two lines for the new advisory lock read in
  `advance_intake` (item 1).
- `tests/test_conversations.py`: 16 table options, was 15 (item 4).
- `tests/text_columns.toml`: decisions for `conv_reply_tokens` (item 4).
- No X, Slack, Bluesky, Discord or Mastodon test changed.

## Not done, or not checked

- A platform report that a *person* was erased is not taken through `receive`;
  only deleted messages are.
- `accept_challenge` gets no per-account secret.
- Already failing at ccef151, not from this branch:
  `test_platform_catalogues.py::test_wired_options_are_few_and_real` finds
  `profiles.settings.change` and `tenancy.store.settings` wired and not listed.
- `tests/test_module_template.py` and the whole suite were not run.

## Needed from others

**approve (`modules/flows/services/loop.py`).** In `_deliver`, inside `act`,
after `record_publication` and before `perform_network`, put the token on the
content. A failure here means nothing was sent:

```python
from dataclasses import replace
from kazsocial.modules.conversations.services.reply_tokens import take_reply_token

try:
    token = await take_reply_token(
        self._conversations, getattr(adapter, "config", {}).get("secrets"), ctx,
        interaction.account_id, interaction.id,
    )
except Exception as exc:
    raise nothing_left() from exc
content = replace(content, reply_token=token)
```

`content` is local to `act` and built there, so the `replace` needs nothing
else. Until this is done an adapter always sees `NONE`. Also from the seam: refuse a send to a person with
`blocked_us` in `_person_closed`.

**start (check harness, guides).** Nothing has to change for the check to pass.
A conformance case for `EVENT_EFFECTS` and `UNBLOCKING_KINDS` (each key a
non-empty kind of the module, each value an `EventEffect`) would catch a typo
that turns an event into a refused message.

## For the guides

### English

**Events.** A follow, a block or a deletion is not a message. Declare each such
kind on your network adapter: `EVENT_EFFECTS = {"yours.block":
EventEffect.BLOCKS, ...}` with `nothing`, `blocks`, `unblocks` or `deletes`,
and report it from `receive` or `fetch_new` as a `ReceivedInteraction` of that
kind. For a deletion, `external_id` is the deleted message's id. `occurred_at`
is the platform's time: the newer block or unblock wins. List in
`UNBLOCKING_KINDS` the message kinds that show the person no longer blocks you.

**Webhook secrets.** Save each account with `webhook_secret_ref`, the vault id
of its signing secret. In `verify_webhook`, read it with
`webhook_secret(self.config)`, never `config["secret"]`, and keep it nowhere.
After a rotation the old secret is accepted until you destroy that version.

**Reply tokens.** Set `reply_token` and `reply_token_expires_at` on the
interaction in `receive`. At the send, `content.reply_token.state` is `ready`
(use `value` once), `expired`, `spent` or `none`; choose the platform's other
method for the last three. Never log the value.

### العربية

**الأحداث.** المتابعة والحظر والحذف ليست رسائل. أعلن كل نوع منها في محوّل
المنصة: `EVENT_EFFECTS = {"yours.block": EventEffect.BLOCKS, ...}` بإحدى القيم
`nothing` أو `blocks` أو `unblocks` أو `deletes`، وأبلغ عنه من `receive` أو
`fetch_new` في صورة `ReceivedInteraction` من ذلك النوع. في الحذف يكون
`external_id` معرّف الرسالة المحذوفة. و`occurred_at` هو وقت المنصة: الأحدث من
الحظر أو إلغائه هو النافذ. ضع في `UNBLOCKING_KINDS` أنواع الرسائل التي تدل على
أن الشخص لم يعد يحظرك.

**أسرار خطافات الويب.** احفظ كل حساب مع `webhook_secret_ref`، وهو معرّف سر
توقيعه في الخزنة. في `verify_webhook` اقرأه بـ `webhook_secret(self.config)` لا
من `config["secret"]`، ولا تحتفظ به. بعد التدوير يبقى السر القديم مقبولا حتى
تتلف ذلك الإصدار.

**رموز الرد.** عيّن `reply_token` و`reply_token_expires_at` على التفاعل في
`receive`. عند الإرسال تكون `content.reply_token.state` إحدى: `ready` (استعمل
`value` مرة واحدة) أو `expired` أو `spent` أو `none`؛ وفي الثلاث الأخيرة اختر
طريقة المنصة الأخرى. لا تسجل القيمة أبدا.
