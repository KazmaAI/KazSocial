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
  governor's `with_facts` reads them from storage over anything a caller set,
  for the floor step and for the last gate before a send.
- A fact that is not stored is empty or None. A read that did not happen
  raises: the floors are not asked and nothing is permitted.
- It is a subclass, not four fields on `ProposedAction`, because
  `conversations/ports.py` belongs to another builder and both guides list
  that class's fields (`tests/test_guide_answers_bluesky.py` holds them to
  it). With nothing to read, a floor is given the plain proposal, so it reads
  the facts with `getattr(proposed, name, None)`.
- A person who blocked the account is refused
  (`conversations.person.blocked`), read as
  `getattr(person, "blocked_us", False)` until the inbound branch merges.
- `tests/test_could_not_tell.py`: the three send tables gained the four reads;
  the approved table's `finish_waiting` line now names `_finish_waiting`
  (items 2 and 3 moved that read, and left the table behind them).
