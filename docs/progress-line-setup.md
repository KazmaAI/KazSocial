# Setting up an organisation through public calls

Date: 2026-12-23. Branch: `line-setup`, cut from `combine`.

## What was built

1. **The organisation stores are wired.** `PostgresTenantStore` (`create_tenant`,
   `get_tenant`, `set_status`), `PostgresOrgStore` (workspaces),
   `PostgresMemberStore`, `PostgresRoleStore` and identity's `PostgresUserStore`
   (create, get, find by folded address). Every change of members, roles and
   grants is one database function that checks the acting member, changes and
   audits (`tenancy/migrations/0005_membership.sql`). `tenants` has row security
   (`storage/migrations/0003_tenant_isolation.sql`): the runtime's role reads
   only its own organisation and writes none.
2. **An adapter is lent what it declares** (`runtime_needs`), and no more. The
   core names no network. `x.network` declares four store reads and writes, one
   journal read and one flow read.
3. **The script and both guides use public calls only.** `prepare_runtime_role`
   in `composition.py` replaces the script's role statements.

## Rules chosen

- Changes need the permission for the whole organisation, not one workspace.
- Nobody grants, wakes (reactivates) or revokes a permission they do not hold,
  and a temporary hold cannot grant a longer one.
- An administrator holds `member.invite`, `member.manage` and `role.assign`
  for the whole organisation with no end date. One must remain.
- Removal deletes the member's grants. A removed member returns only through
  `add_member`, holding nothing.
- A grant is to a member, for the organisation or a workspace, with no
  condition. Other principals, scopes and conditions raise `NotWired`.
- Organisation status is the database owner's act.

## Open, for the owner of the governor module

**A suspended member's earlier vote still counts.** On a request that needs two
approvals: A approves, A is suspended, B approves, and the request is
`approved` with 2. Reproduced on Postgres. `kazmax_matching_approvals`
(`governor/migrations/0004_approval_tally.sql`) does not ask whether each
voter is still active unless the policy names required roles. It needs
`kazmax_member_active` there in a new governor migration. Whether an already
approved and unsent request of a later suspended member is still permitted was
not checked.

A new press by a suspended member is refused. The refusal is a database error
out of `receive_webhook`, not a clean answer to the chat app.

## Not done

- Suspending an organisation stops its webhooks only. The worker and members'
  permissions do not read `tenants.status`.
- `users` is global and the runtime's role can still read every address in it.
- Invitations, org units, updating or deleting a role or workspace, and the
  other user methods are still stubs.
