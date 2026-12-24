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

## Not done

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
- the flow's send (`flows/services/loop.py`): `reply_now`, `send_private`, an
  approved publish (before its approval is claimed), the resume of completed
  runs, the final gate, before the reply token is taken and again after it, as
  the last read before the adapter is called, where a suspension records
  "nothing left" and raises. A suspension that commits after that read is not
  seen by that one send: no lock is held across the platform call, so the
  request may leave, and one that has left cannot be called back;
- the desk: a press, decision command or link code is refused, and no code is
  issued;
- the database: `kazsocial_member_may` and `kazsocial_member_active`
  (`tenancy/migrations/0006`), so every member's right and approval is refused.

Clearing, erasure and asking about sends that left run as before. Suspended
work stays stored; on resuming it is served within a minute, every gate asked
again. The governor keeps the plain stop switch, so a suspension ends no run.

Not gated, because nothing there checks a member today: store writes such as
engaging or releasing a stop switch, saving a flow or editing a draft. A platform that is polled
reports its deletions when polling resumes.

Tests changed: `test_could_not_tell.py` (the new reads have a decision),
`test_runtime_worker.py` and `test_guide_answers_slack_c.py` (their fake
databases answer the status read).

## Tables that belong to no organisation

The runtime's role (`prepare_runtime_role`) now has no right on `users`,
`user_identities`, `user_credentials` and `user_sessions`, and may only read
every other table without `tenant_id`, one added later included. Identity goes
through `kazsocial_create_user`, `kazsocial_find_user` and `kazsocial_user_usable`,
which run as the owner and list nothing. Run `prepare_runtime_role` again after
upgrading.

The judgement, table by table:

- `users`, the three sign-in tables: addresses and credentials. Closed.
- `profile_locks`, `profile_module_requires`, `profile_module_catalog`,
  `setting_bounds`, `public_actions`, `profile_rule_installs`: the floors and
  rules. The role could call `kazsocial_install_rules` and loosen them. Read only.
- `conv_private_kinds`, `schema_migrations`: read only.
- `tenants`: row security (0003) and read only.
- `tenant_routes`: has `tenant_id` and had no row security. **Changed**
  (`storage/migrations/0006_tenant_routes_isolation.sql`): row security is
  enabled and forced with the tenant policy, so an organisation reads and
  changes only its own routes, and an unbound statement is an error, as on
  every tenant table. Before an organisation is bound `resolve` calls
  `kazsocial_route_tenant`, which runs as the owner and answers one key with the
  id of its active organisation. Forced row security binds the owner too, so
  the owner alone has a second policy that reads the one row whose kind and
  key the function named. `add` still refuses a key another organisation
  holds, without naming it. The table left every list of global tables; only
  `tenants` may now be global and name a tenant.
  `tests/test_tenant_routes.py` asks the migrated database for any table with
  a `tenant_id` and no forced row security and policy; there is none other.
  Changed tests: `test_platform_schema.py` (the table is no longer global;
  the check that it had no row security now requires it).

The functions that run as the owner now name `pg_temp` last: a caller's
temporary table answered for the real one (reproduced on `tenants`).

## An owner who is no superuser

Proved with an owner that has only `CREATEROLE` (`test_owner_without_superuser.py`):
migrate, `create_tenant`, `create_user`, `prepare_runtime_role` twice, the
profile functions, and `scripts/first_reply.py`. What failed and was fixed:

- A migration's own statements (a foreign key's check, an update) met forced
  row security: they failed, or would change no row. The migration now lifts
  `force` from the owner's tables inside its transaction and restores it. Other
  roles keep row security. An owner who bypasses it is unaffected.
- `prepare_runtime_role` a second time named `nosuperuser` on an existing role,
  which only a superuser may.
- `apply_profile`, `add_module`, `remove_module` and the settings reads ran
  with no organisation bound. They now bind the one they are given, only when
  none is bound (storage 0005, tenancy 0008, profiles 0020).

The vector extension is not trusted: an administrator creates it once.
Not done: the runtime-role SQL producers for single settings and options are
unchanged, since the runtime runs them bound.

## Inbound and approval facts in the guides

The "For the guides" texts of line-inbound and line-approve are in both guides,
corrected: a public approval setting never covered a private reply, and
`governor.private_approval` does. The module check refuses an `EVENT_EFFECTS`
entry or an `UNBLOCKING_KINDS` kind that is not valid
(`test_module_check_rules.py`).

The module check says when a network profile leaves
`governor.private_approval` unset and the module has a private send action.

The module check shows each floor the stored facts (`JudgedAction`) and takes
one away at a time, so a floor that reads a fact and allows its absence is
refused. It judges no floor that reads none.

A network whose class option is wired may leave a method as `_not_wired()`
without a stub option, unless the method has its own option, is bound in
`ACTION_METHODS`, or is the fetch of a module that is not on webhooks.

## Found by the LINE rebuild

- The printed `add_module` example is synchronous now and a test runs it from
  both guides.
- Both guides name `content.extras["effect_id"]` as the idempotency key and say
  what a platform with console tokens does.
- The module check reads migrations without their comments.
- `conversations.approval.send_private` is marked wired: the governor refuses
  the send while it is off (`test_private_approval.py`).
  `conversations.approval.reply` and `.publish` are still marked stubs and were
  left for their owner.
