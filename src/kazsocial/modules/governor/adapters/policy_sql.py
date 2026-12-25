"""Approval policy rows. One row is one action, one count and at most one role.

A change closes what was waiting under the policy, so it is asked again.
"""

from __future__ import annotations

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.governor.adapters.rule_sql import _db, _write, audit
from kazsocial.modules.governor.ports import (
    ApprovalMode,
    ApprovalPolicy,
    ApprovalPolicyId,
    ApprovalStep,
    ApproverKind,
    ApproverRef,
)

_SELECT = (
    "select p.id, p.workspace_id, p.account_id, p.action, p.name, p.required_approvals, "
    "p.second_approver, p.expires_after_s, p.active, p.priority, "
    "array(select r.key from roles r where r.id = any(p.required_role_ids) order by r.key) as roles "
    "from approval_policies p "
)
_CLOSE_WAITING = (
    "update approval_requests set status = 'superseded' "
    "where policy_id = %s and status = 'pending' and executed_at is null"
)


def _said(en: str, ar: str) -> ConfigError:
    return ConfigError(f"{en} {ar}")


def _policy(row: dict) -> ApprovalPolicy:
    required = int(row["required_approvals"])
    mode = (
        ApprovalMode.AUTOMATIC if required == 0
        else ApprovalMode.FOUR_EYES if row["second_approver"]
        else ApprovalMode.SINGLE if required == 1
        else ApprovalMode.N_OF_M
    )
    approvers = tuple(ApproverRef(ApproverKind.ROLE, str(key)) for key in row["roles"] or ())
    return ApprovalPolicy(
        id=ApprovalPolicyId(row["id"]), name=str(row["name"] or ""),
        action_types=frozenset({str(row["action"])}), mode=mode,
        steps=(ApprovalStep(approvers, required),) if required else (),
        workspace_id=row["workspace_id"],
        account_ids=frozenset() if row["account_id"] is None else frozenset({row["account_id"]}),
        expires_after_minutes=int(row["expires_after_s"]) // 60,
        priority=int(row["priority"]), enabled=bool(row["active"]),
    )


async def list_policies(adapter, ctx, workspace_id=None) -> tuple[ApprovalPolicy, ...]:
    async def work(session):
        rows = await session.fetch_all(
            _SELECT + "where %s::uuid is null or p.workspace_id is null or p.workspace_id = %s "
            "order by p.action, p.priority desc, p.created_at",
            (workspace_id, workspace_id),
        )
        return tuple(_policy(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def get_policy(adapter, ctx, policy_id) -> ApprovalPolicy:
    async def work(session):
        row = await session.fetch_one(_SELECT + "where p.id = %s", (policy_id,))
        if row is None:
            raise _said("The approval policy is not stored.", "سياسة الاعتماد غير مسجّلة.")
        return _policy(row)

    return await _db(adapter).transaction(ctx, work)


async def matching_policies(adapter, ctx, action: str, account_id) -> tuple[ApprovalPolicy, ...]:
    """What ``kazsocial_resolve_approval_policy`` chooses from, its choice first."""

    async def work(session):
        workspace = None
        if account_id is not None:
            workspace = await session.fetch_value(
                "select kazsocial_account_workspace(%s, %s)", (ctx.tenant_id, account_id))
        rows = await session.fetch_all(
            _SELECT + "where p.active and p.action = %s "
            "and (p.account_id is null or p.account_id = %s) "
            "and (p.workspace_id is null or p.workspace_id = %s) "
            "order by kazsocial_policy_specificity(p.account_id, p.workspace_id) desc, "
            "p.priority desc, p.created_at",
            (action, account_id, workspace),
        )
        return tuple(_policy(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def save_policy(adapter, ctx, policy: ApprovalPolicy) -> ApprovalPolicy:
    (action,) = policy.action_types
    account = next(iter(policy.account_ids), None)
    step = policy.steps[0] if policy.steps else ApprovalStep((), 1)
    automatic = policy.mode is ApprovalMode.AUTOMATIC
    required = 0 if automatic else 1 if policy.mode is ApprovalMode.SINGLE else step.required
    keys = [] if automatic else [item.ref for item in step.approvers]
    seconds = policy.expires_after_minutes * 60 or 86400

    async def work(session):
        roles = []
        for key in keys:
            role = await session.fetch_value("select id from roles where key = %s", (key,))
            if role is None:
                raise _said("That role is not stored.", "هذا الدور غير مسجّل.")
            roles.append(role)
        if policy.enabled and await session.fetch_value(
            "select id from approval_policies where active and id <> %s and action = %s "
            "and account_id is not distinct from %s::uuid "
            "and workspace_id is not distinct from %s::uuid and priority = %s limit 1",
            (policy.id, action, account, policy.workspace_id, policy.priority),
        ) is not None:
            raise _said(
                "Another policy of the same priority already covers this.",
                "سياسة أخرى بالأولوية نفسها تشمل هذا.")
        await session.execute(
            "insert into approval_policies (id, tenant_id, workspace_id, account_id, action, name, "
            "required_approvals, required_role_ids, second_approver, distinct_approvers, "
            "expires_after_s, active, priority) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s, %s) "
            "on conflict (id) do update set workspace_id = excluded.workspace_id, "
            "account_id = excluded.account_id, action = excluded.action, name = excluded.name, "
            "required_approvals = excluded.required_approvals, "
            "required_role_ids = excluded.required_role_ids, "
            "second_approver = excluded.second_approver, "
            "expires_after_s = excluded.expires_after_s, active = excluded.active, "
            "priority = excluded.priority",
            (policy.id, ctx.tenant_id, policy.workspace_id, account, action, policy.name, required,
             roles, policy.mode is ApprovalMode.FOUR_EYES, seconds, policy.enabled, policy.priority),
        )
        await session.execute(_CLOSE_WAITING, (policy.id,))
        await audit(session, ctx, "approvals.policy_saved", "approval_policy", policy.id, {
            "action": action, "mode": policy.mode.value, "required": required, "roles": keys,
            "account": account, "active": policy.enabled, "priority": policy.priority,
        }, policy.workspace_id)

    await _write(adapter, ctx, work, {
        "approval_policies_tenant_id_":
            "A row the policy names is not stored. سطر تسمّيه السياسة غير مسجّل."})
    return await get_policy(adapter, ctx, policy.id)


async def delete_policy(adapter, ctx, policy_id) -> None:
    """Switch it off and keep the row. A flow that names it is refused from then on."""

    async def work(session):
        found = await session.fetch_value(
            "update approval_policies set active = false where id = %s returning id", (policy_id,))
        if found is None:
            raise _said("The approval policy is not stored.", "سياسة الاعتماد غير مسجّلة.")
        await session.execute(_CLOSE_WAITING, (policy_id,))
        await audit(session, ctx, "approvals.policy_deleted", "approval_policy", policy_id, {})

    await _db(adapter).transaction(ctx, work)
