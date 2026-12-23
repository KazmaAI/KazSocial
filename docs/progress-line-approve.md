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
