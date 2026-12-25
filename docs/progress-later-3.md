# later-3

25 Dec 2026. Branch `later-3`. Sections fix-rest3 and fix-rest4 of
`docs/first-run-open.md`.

## What was built

Nothing new. Failed tests were repaired, or brought up to date without being
weakened.

The code:

- A deletion is not counted as a post, so it does not use up a posting cap or
  delay a later post. It is not a removal-only action: it still needs its own
  approval, and the stop switch still holds it.
- An X webhook with no signature header returns false before any lookup. An
  adapter with no database, routes or vault does the same.
- `not_recorded` has its sentence in English and Arabic.
- `x_quota_entries`, `x_quota_reads` and `x_quota_policies` have records. The
  X table count is 30, matching the data model.
- The shared reply and private-send ids are named once on the conversations
  ports. `kinds.py` uses those names. Another module may import only the ports.

The guides, in both languages: section 5 names `ChannelPort.send_message`, and
the LINE webhook example prints the same comment.

## What holds

A delete still asks for approval and still stops when the switch is on.
An empty webhook secret refuses the delivery before a lookup.
The desk and the outbox are the only channel services that call `send_message`,
and nothing there records an incoming message.
Private words stay out of a summary.
The Helm chart tests are not run to a pass: helm is not on this PC, and those
tests treat a missing tool as a failure.

## What is still open

- The two Helm chart tests, until helm is installed.
- A compose installation made before conversations/0069 and not yet migrated:
  the migrate step names the missing privilege, not `upgrade-roles.sql`.
  No test covers that old installation.
