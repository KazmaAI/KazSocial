# LINE round, builder "approve" (branch line-approve, from ccef151)

The finding numbers are those of `examples/line/STUCK.md` on branch `outside-line`.

## Item 1 (finding 5): a private reply needs the same leave as a public one

- New setting `governor.private_approval`: `none` or `required`, read as
  `governor.public_approval` is. Unset, unreadable or another value never
  permits. A flow may add approval. An automatic flow removes none.
- Migration `governor/0017_private_approval.sql`: a policy that needs no person
  cannot auto-approve a private action unless the setting is exactly `none`.
  This is stricter than the public rule at one point: unset refuses the
  auto-approval too.
- `_STRICTNESS` in `profiles/services/profiles.py` ranks the choices.
- The request summary says "A private reply is waiting." for a private action.
- Shipped profiles: `profiles.personal` says `none` (it answered direct
  messages without a person before, and says `none` for public actions too).
  `profiles.company` and `profiles.government` say `required`;
  `profiles.corporate` inherits it.
- An organisation that applied a profile before this has no stored value: its
  private sends are refused until the setting is set.
- Tests changed: `test_governor_closed.py`, the private case of
  `test_public_actions_come_from_the_registry_function` now sets the setting
  to `none`; `test_could_not_tell.py`, the private table gained the read of
  the setting. No X, Slack, Bluesky, Discord or Mastodon test changed.

## Item 2 (finding 4): `reply_now` works for a private action

- The draft's own action, and its declared visibility, choose the path at
  first and at the resume. `reply_now` records a private reply as
  `flows.send_private`. A run stored before this as `flows.answer` with a
  private draft still sends it. A module's own action works without being a
  flow action.
- `send_private` now refuses a draft whose action is not private. It used to
  send a public action for a public interaction.
- A refused or failed end of a waiting run records `flows.run_refused` with an
  English and Arabic reason and the policy id, in the same transaction, once
  per run. Where an adapter refuses, its own detail is the reason.

## Item 3 (finding 19): a pending send has its own type

- `flows.ports.ApprovalPending(run_id)` is what `reply_now` and `send_private`
  return while a person must still approve. It is not an `EffectResult` and
  has no `outcome`.
- `run` did not reproduce: it returns the `FlowRunId`, never None, and keeps
  that type.
- Callers: nothing in `src/` reads the result of either method. `Host` calls
  only `run`.

## Item 4 (finding 14): floors are shown stored facts

- `governor.ports.JudgedAction` is a `ProposedAction` with `answered_kind`,
  `answered_at`, `reply_window_open` and `person_blocked`, all defaulted. The
  governor's `_with_facts` reads them from storage over anything a caller set,
  for the floor step and for the last gate before a send.
- A fact that is not stored is empty or None. A read that did not happen
  raises: the floors are not asked and nothing is permitted.
- It is a subclass, not four fields on `ProposedAction`, because
  `conversations/ports.py` belongs to another builder and both guides list
  that class's fields (`tests/test_guide_answers_bluesky.py` holds them to
  it). With nothing to read, a floor is given the plain proposal, so it reads
  the facts with `getattr(proposed, name, None)`.
- A person who blocked the account is refused
  (`conversations.person.blocked`).
- `tests/test_could_not_tell.py`: the three send tables gained the four reads;
  the approved table's `finish_waiting` line now names `_finish_waiting`
  (items 2 and 3 moved that read, and left the table behind them).

## Item 5 (finding 17): the adapter already has the journal's id

Did not reproduce; nothing in `src/` changed. `FlowService._deliver`, the one
caller of the network dispatch, sets `content.extras["effect_id"]` to the
journal row's id. After a "could not tell" the same row runs again (flows 0007),
so the adapter is given the same id and its retry key holds. Three new tests
pin it: a first try and its rerun, a send stopped before the adapter was
called, and an approved send resumed by the worker. The field stays in
`extras`: a typed field would go in `conversations/ports.py`, which is not this
builder's file.

## Needed from others

- Done in the merge of `combine`: the network starter's and both examples'
  profiles set `governor.private_approval` to `required`.
- start: decide whether `governor.private_approval` joins `_GOVERNOR_SETTINGS`
  (`profiles/services/profiles.py`, `testing/profiles.py` and a profiles
  migration like 0017's `add_module` check), so a profile that turns a network
  on must set it. Until then an unset value refuses at send time only.
- start: the module check builds a plain `ProposedAction`
  (`options/gates.py`), so a floor that requires a fact refuses there. It
  should pass a `JudgedAction` with the facts a floor's passing case needs.
- guides: `tests/test_guide_answers_mastodon.py::test_the_token_reference_reaches_the_vault_through_the_composition_config`
  fails since `combine` added `ConnectedAccount.webhook_secret_ref`: it
  asserts that no account field names a secret or a ref.

## For the guides

English, where the guide lists a profile's governor settings:

> `governor.private_approval` is `none` or `required`. It is the same rule for a
> private reply that `governor.public_approval` is for a public one. When it is
> not set, a private send is refused. A flow may require approval in addition;
> no flow removes it.

Arabic:

> `governor.private_approval` قيمته `none` أو `required`. وهو للرد الخاص ما
> يكونه `governor.public_approval` للرد العلني. وإذا لم يُضبط يُرفض الإرسال
> الخاص. ويجوز لتدفق أن يشترط الاعتماد فوق ذلك، ولا يرفعه أي تدفق.

English, under floors:

> A floor may read `answered_kind`, `answered_at`, `reply_window_open` and
> `person_blocked` with `getattr(proposed, name, None)`. The core reads them
> from storage. None or empty means not known: a floor that needs one refuses.

Arabic:

> للقاعدة الأرضية أن تقرأ `answered_kind` و `answered_at` و `reply_window_open`
> و `person_blocked` بـ `getattr(proposed, name, None)`. تقرؤها النواة من
> التخزين. وغيابها (None أو فارغ) يعني أنها غير معروفة: والقاعدة التي تحتاج
> إحداها ترفض.

English, where the guide shows `reply_now`:

> `reply_now` works for a public and a private draft, a module's own action
> included. It returns an `EffectResult`, or `ApprovalPending` (with the run id)
> while a person must approve. A refusal after the approval is recorded as the
> `flows.run_refused` event with its reason.

Arabic:

> يعمل `reply_now` للمسودة العلنية والخاصة، ومنها أفعال الوحدة نفسها. ويُرجع
> `EffectResult`، أو `ApprovalPending` (ومعه معرّف التشغيل) ما دام الاعتماد
> مطلوبا. وكل رفض بعد الاعتماد يُسجَّل في الحدث `flows.run_refused` بسببه.

## Item 7: a blocked person, on the real field

- `_person_closed` and the floors' `person_blocked` read
  `NetworkPerson.blocked_us`.
- Staff hear why, as `flows.run_refused`: an approved reply, a block that lands
  between the decision and the network call, and one that lands while an
  automatic draft is written. `flows.adapters.flow_sql.start_run` takes a
  `reason` written in the same transaction.
- Choice: a message from a person already blocked is not drafted (the Host's
  rule), and no run or event is made for it. A direct `send_private` or
  `reply_now` raises the reason to its caller.

## Item 8: the send is given its message's reply token

- `FlowService._deliver` takes the token after `record_publication` and before
  the adapter, and puts it on `content.reply_token`. Only for the roles that
  answer (`in_reply_to`, `person`, `conversation`). A token that cannot be read
  means nothing left: the reply is kept, and so is the token.
- `take_reply_token` moved to `conversations/ports.py`: the gate lets a module
  import only another module's ports. `services/reply_tokens.py` re-exports it.
- The token is taken before the adapter is called, so a send the adapter
  refuses before anything left (a rate limit) has used it. Its rerun is given
  `spent`.

## Item 9: a refusal that names a time keeps the reply

- `RefusedBeforeEffect` takes `not_before`. The send path keeps the reply:
  the journal row is reusable, an automatic send's intake work and an approved
  send's completion wait until that time, and no attempt is counted
  (`storage.ports.NotYet`; events `0008_defer_until.sql`;
  `release_intake_work(..., not_before=)`).
- Every gate is asked again before it leaves. An approval whose time passed
  while the send waited ends it (governor `0018_approval_expired.sql`).
- Bound: `kernel.effects.MAX_DEFER_S`, 24 hours from the send's first attempt.
  A wait past it ends the reply as refused, and staff are told.
- Choices: the expiry check is for any approved send on a second or later
  attempt, a failed read's rerun included. An automatic send drafts again when
  it is retried, as it already did after a failed read. A direct `reply_now`
  or `send_private` with no approval raises `NotYet`: its caller tries again.
- Bluesky's `RateLimited` passes its `retry_at`.

## For the guides (rate limits)

English:

> When the platform refuses before anything left and names a time, raise
> `RefusedBeforeEffect(message, reason="rate_limited", not_before=when)`. The
> reply waits and every gate is asked again. A reply does not wait more than
> 24 hours from its first attempt.

Arabic:

> إذا رفضت المنصة قبل أن يخرج شيء وحدّدت وقتا، فارفع
> `RefusedBeforeEffect(message, reason="rate_limited", not_before=when)`.
> ينتظر الرد وتُسأل كل البوابات من جديد. لا ينتظر الرد أكثر من 24 ساعة من
> محاولته الأولى.

## Item 10: only an active member's vote counts

- Governor `0019_active_voters.sql`: `kazsocial_matching_approvals` (only 0004
  defines it) counts a vote only when its member, and the lender of a delegated
  right, are active now, whatever the policy.
- An approved, unsent reply whose votes no longer reach the number is ended:
  the waiting run is refused with the reason (`flows.run_refused`) and the
  request is `cancelled`. Checked when the completion is taken up, and again
  inside the send before the adapter. A member who comes back does not revive it.
- A send that left stays as recorded: since 0014 the record asks for the done
  effect, not for the request to permit.
- A press by a member who may not decide raises `PolicyRefused`
  (`approval.member`) with fixed bilingual words. The card stays pending.
- Choices: the closing is for a member who is no longer active. A required role
  taken away keeps its existing refusal (`approval.withdrawn`). Nothing sends
  the refused member a chat message: the desk has no reply to a press.
