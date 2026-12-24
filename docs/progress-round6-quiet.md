# Round six: quiet hours, blackouts, crisis watch, the bound on a held reply

Branch `r6-governor`. Findings 10 to 14. Tests: `tests/test_round6_quiet.py`.

## 10. A refusal wins over a hold

**Was.** The first matching quiet rule answered, and a hold returned before
blackouts and crisis mode were looked at.

**Holds now.** Every rule that applies is asked. Skip, draft only, a blackout
and an active crisis refuse whatever their order. A hold waits for the last
end of the holding rules that apply.

## 11. The bound on a held reply

**Was.** The first hold was read only when the answer was another hold, was
reset an hour after a hold ended, and a give-up told nobody.

**Holds now.** `held_since` keeps the first time until a reply run of the
interaction ends (`flow_holds`, no migration). Every send asks it after the
decision and before anything else. A hold at the handoff counts too. A held
reply that is given up, by the bound, a refusing rule, the network, a paused
flow or an opt-out, leaves a refused run and a staff notice. A send whose
journal says it may have left is settled by the journal, not by the bound.

## 12. Crisis watch and an approval

**Was.** Watch answered ASK before the approval step, so an approval was never
found.

**Holds now.** Watch is carried to the approval step, after the subject and
moderation checks. Only a request that needs at least one person satisfies it,
at the decision and at the handoff. A request opened during watch under a
policy that needs no person is opened as needing one.

## 13. A workspace's rules

**Holds now.** `QuietHours` and `BlackoutPeriod` carry `workspace_id`. A rule
that names a workspace applies to its accounts only; one that names none is the
organisation's. An account with no readable workspace is not permitted.

## 14. Overnight quiet hours

**Holds now.** After midnight the rule belongs to the weekday it began on. The
computed end is the first moment the rule no longer covers, also when the
clock is moved.

## Still open

- A subject marked careful would have the shape of finding 12 (it asks before
  the approval step) once the subject classifier is wired; today any subject
  policy refuses as unread. Not changed.
- A blackout row's `account_id` and `scope` columns are not read: such a
  blackout covers more than it says. Not changed.
- A held automatic reply whose message is deleted or erased ends with that
  removal; no extra notice was added.
- A member's own reply refused by `reply_now` during quiet hours is not queued,
  but its hold counts: a try after the bound is refused once, with a notice,
  and the next one is a new reply.
