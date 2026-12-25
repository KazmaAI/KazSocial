# Staff accounts (branch staff-accounts)

Not run: tests are forbidden on this PC. The code and the SQL were checked by
reading; `tests/test_staff_accounts.py` collects (7 tests) and has never run.

## Built (group 1, the staff part of the tenancy and authz stores)

- Migration `0013_staff_accounts.sql` of tenancy.
- Roles: `update_role`, `delete_role`, `grants_on`. `PostgresRoleStore` now has
  no unwired method (grants to other than members are still refused).
- Members: `update_member` and the five invitation methods.

## What holds

- A custom role's added and removed permissions must both be held by the actor,
  tenant-wide and with no end. A built-in role is never changed or deleted.
- A role that any row with a foreign key on `roles` names, expired or revoked
  rows included, or that an open invitation names, is not deleted.
- An invitation token is `<organisation hex>.<256-bit secret>`, returned once,
  stored as SHA-256. It lasts 30 days at most.
- The inviter needs `member.invite`, `role.assign` and every permission of the
  roles, when the invitation is made and again when it is accepted.
- A workspace invitation whose workspace is gone cannot be used.
- Accepting never wakes a suspended member.

## Open

- Still `NotWired` in `tenancy_postgres.py`: organisation list, lookups, update,
  deletion and domains; org units; workspace update, archive and delete; join
  requests; settings and preferences other than one organisation setting.
- Still `NotWired` in `authz_postgres.py`: access governance, all of it.
- Groups 2 to 4 are not started: users (rest), sessions, policies, PBKDF2,
  recovery codes, TOTP, one-time tokens, machine access, and every service.
- `redeem_invitation` takes no token. The service must call `find_invitation`
  first and pass only the signed-in person's own user id. An email invitation
  also compares the address, which proves nothing for a user created with an
  unverified one.
- When sessions are built: rotate them when a role's permissions rise, and end
  them when a member is removed.
- `InvitationRequest.message` is not stored; the service that mails it keeps it.
