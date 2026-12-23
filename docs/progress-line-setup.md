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

- `users` is global and the runtime's role can still read every address in it.
- Invitations, org units, updating or deleting a role or workspace, and the
  other user methods are still stubs.

## A suspended organisation stops acting

Where it is checked, all through `storage.ports.tenant_active` (a failed read
raises `CouldNotTell`):

- the effect service and the approval cards, in front of the stop switch
  (`composition._SwitchesWhileActive`): every send passes here, so a suspension
  during a run stops it. A failed read is the switch's `unknown`;
- the drafting service (`composition._DraftsWhileActive`);
- the worker's unit (nothing resumed or drained), `Host.drain`, `Host.poll`,
  `Host.account_open` and `Host.webhook` (deletions and blocks still recorded);
- the desk: a press, decision command or link code is refused, and no code is
  issued;
- the database: `kazmax_member_may` and `kazmax_member_active`
  (`tenancy/migrations/0006`), so every member's right and approval is refused.

Clearing, erasure and asking about sends that left run as before. Suspended
work stays stored; on resuming it is served within a minute, every gate asked
again. The governor keeps the plain stop switch, so a suspension ends no run.

Not gated, because nothing there checks a member today: store writes such as
engaging or releasing a stop switch, saving a flow or editing a draft.
`FlowService.reply_now` and `send_private` by a member are refused at the send,
not at the start (flows belongs to "approve"). A platform that is polled
reports its deletions when polling resumes.

Tests changed: `test_could_not_tell.py` (the new reads have a decision),
`test_runtime_worker.py` and `test_guide_answers_slack_c.py` (their fake
databases answer the status read).
