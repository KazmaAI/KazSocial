# Round 4, builder "approval" (branch fix-approval, from f3636be)

Date: 2026-12-23. The numbers are the outside review's findings. Each was
reproduced by a failing test first; all eight were real. Tests are in
`tests/test_round4_approval.py`.

## What was wrong, and what holds now

2. An approval no person gave survived a stricter setting. It now counts only
   while the organisation's setting reads exactly `none`, asked when a stored
   request is accepted, when it is claimed, and before the send
   (governor 0020). Changed or unset: the waiting reply ends refused, with
   `flows.run_refused`. A setting that cannot be read raises and nothing leaves.
3. The runtime role's grants committed one by one, so an interrupted upgrade
   left it reading sign-ins. The change is one transaction, and a role that
   would still reach those tables through another role is refused.
6. A retried approval card carried an id that was never stored. The stored id
   is used. A closed card is not offered again.
7. A suspension could end approved work. It ends no approval (governor 0021);
   a permit refused during a suspension raises `KillSwitchEngaged`. A member who
   left or was suspended still ends it, once the organisation is active again.
8. A reviewer removed and added again brought the old vote back. A vote counts
   only in the membership that gave it (tenancy 0009, governor 0022).
9. A previous webhook secret that could not be opened was taken as destroyed.
   Only a destroyed one is left out; another failure raises.
10. A switched-off chat connection held every approval. The next one that
    serves the account is used; one that cannot be read still raises.
23. The first reply example changed `kazsocial_app`, a role of the whole server.
    It makes a role of its own name.

## Choices

- 2: under a policy that needs no person, a changed setting ends the reply.
  It does not ask a person instead: the policy asks nobody.
- 6: a reused card starts its day again, since it never arrived.
- 9: a damaged previous secret that is not destroyed holds that account's
  deliveries, which the platform repeats, until it is destroyed or the secret
  is rotated again.
- 10: the on or off check is asked only when there is more than one connection.
- 10: a send that passed a switched-off connection and reached nobody is not
  marked as asked; it waits until the request closes.

## Changed outside this builder's modules

- `flows/services/loop.py`: the words of the lapsed approval, two string lines,
  because a changed setting now ends a reply too.
- `tests/test_private_approval.py`: two assertions follow those words.
- `tests/test_schema_postgres.py`: the approval with no person there relied on
  an unset public setting permitting. It now sets `none`, and also checks that
  unset does not permit.

- `tests/test_could_not_tell.py`: one line in its table. The card insert now
  returns the stored id (6), a new read, and nothing is sent while it fails.

## Not done

- A removed and returned reviewer cannot vote again on a request they voted on
  before: one vote per member per request.
- A reviewer linked only on a switched-off connection gets no card for a
  request whose other cards were delivered.
- The example's role stays on the server after a run. Drop it by hand.
