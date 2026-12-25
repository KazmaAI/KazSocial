"""Approval policy rows. One row is one action.

A plain policy names one role. A chain names ordered steps, each one person or
one role and the minutes before the next. A change closes what was waiting, so
it is asked again, and writes who changed it.
"""

from __future__ import annotations

import json
from uuid import UUID

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.adapters.rule_sql import _db, _member, _write, audit
from kazsocial.modules.governor.ports import (
    ApprovalMode,
    ApprovalPolicy,
    ApprovalPolicyId,
    ApprovalStep,
    ApproverKind,
    ApproverRef,
    ExpiryAction,
)

_SELECT = (
    "select p.id, p.workspace_id, p.account_id, p.action, p.name, p.required_approvals, "
    "p.second_approver, p.expires_after_s, p.active, p.priority, p.on_expiry, "
    "kazsocial_role_keys(p.required_role_ids) as roles, "
    "coalesce((select json_agg(json_build_object("
    "'position', s.position, 'kind', s.approver_kind, "
    "'ref', case when s.approver_kind = 'role' "
    "then coalesce((kazsocial_role_keys(array[s.approver_id]))[1], s.approver_id::text) "
    "else s.approver_id::text end, 'minutes', s.within_minutes) order by s.position) "
    "from approval_policy_steps s "
    "where s.tenant_id = p.tenant_id and s.policy_id = p.id), '[]'::json) as steps "
    "from approval_policies p "
)
_EXPIRY = {"reject": ExpiryAction.REJECT, "wait": ExpiryAction.ESCALATE}
_CLOSE_WAITING = (
    "update approval_requests set status = 'superseded' "
    "where policy_id = %s and status = 'pending' and executed_at is null"
)


def _said(en: str, ar: str) -> ConfigError:
    return ConfigError(f"{en} {ar}")


def _steps_of(raw) -> tuple[dict, ...]:
    if isinstance(raw, str):
        raw = json.loads(raw)
    return tuple(raw or ())


def _policy(row: dict) -> ApprovalPolicy:
    required = int(row["required_approvals"])
    stored = _steps_of(row.get("steps"))
    mode = (
        ApprovalMode.AUTOMATIC if required == 0
        else ApprovalMode.FOUR_EYES if row["second_approver"]
        else ApprovalMode.SINGLE if required == 1
        else ApprovalMode.N_OF_M
    )
    if stored:
        mode = ApprovalMode.SEQUENTIAL
        steps = tuple(
            ApprovalStep(
                (ApproverRef(ApproverKind(item["kind"]), str(item["ref"])),),
                1, int(item["minutes"]),
            )
            for item in stored
        )
    else:
        approvers = tuple(ApproverRef(ApproverKind.ROLE, str(key)) for key in row["roles"] or ())
        steps = (ApprovalStep(approvers, required),) if required else ()
    return ApprovalPolicy(
        id=ApprovalPolicyId(row["id"]), name=str(row["name"] or ""),
        action_types=frozenset({str(row["action"])}), mode=mode, steps=steps,
        workspace_id=row["workspace_id"],
        account_ids=frozenset() if row["account_id"] is None else frozenset({row["account_id"]}),
        expires_after_minutes=int(row["expires_after_s"]) // 60,
        on_expiry=_EXPIRY.get(row.get("on_expiry") or "expire", ExpiryAction.EXPIRE),
        priority=int(row["priority"]), enabled=bool(row["active"]),
    )


def _chain(policy: ApprovalPolicy) -> tuple[ApprovalStep, ...] | None:
    """The steps to store, or None for a plain one-role policy."""
    steps = policy.steps
    if (
        len(steps) > 1
        or any(step.sla_minutes for step in steps)
        or any(item.kind is not ApproverKind.ROLE for step in steps for item in step.approvers)
        or policy.on_expiry is not ExpiryAction.EXPIRE
    ):
        return steps
    return None


def _expiry_value(policy: ApprovalPolicy) -> str:
    if policy.on_expiry is ExpiryAction.REJECT:
        return "reject"
    if policy.on_expiry is ExpiryAction.ESCALATE:
        return "wait"
    return "expire"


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


def _snapshot(policy: ApprovalPolicy, steps: list[dict], *, minutes: int, expiry: str) -> dict:
    """The rule that was saved. Ids and minutes, never a message or a secret."""
    return {
        "name": policy.name,
        "action": next(iter(policy.action_types)),
        "on_expiry": expiry,
        "enabled": policy.enabled,
        "priority": policy.priority,
        "minutes": minutes,
        "steps": steps,
    }


async def _remember(session, ctx, policy: ApprovalPolicy, snapshot: dict) -> None:
    await session.execute(
        "insert into approval_policy_changes "
        "(id, tenant_id, policy_id, changed_by, snapshot) "
        "values (%s, %s, %s, %s, %s::jsonb)",
        (new_id(), ctx.tenant_id, policy.id, _member(ctx), json.dumps(snapshot)),
    )


async def _step_ids(session, ctx, steps: tuple[ApprovalStep, ...]) -> list[dict]:
    """Resolve each step to a stored role or member. The ref is not a message."""
    stored = []
    for index, step in enumerate(steps):
        approver = step.approvers[0]
        if approver.kind is ApproverKind.ROLE:
            found = await session.fetch_value("select kazsocial_role_id(%s)", (approver.ref,))
            if found is None:
                raise _said("That role is not stored.", "هذا الدور غير مسجّل.")
        else:
            try:
                member = UUID(approver.ref)
            except ValueError:
                raise _said("That member is not stored.", "هذا العضو غير مسجّل.") from None
            found = member if await session.fetch_value(
                "select kazsocial_member_known(%s, %s)", (ctx.tenant_id, member),
            ) else None
            if found is None:
                raise _said("That member is not stored.", "هذا العضو غير مسجّل.")
        stored.append({
            "position": index, "kind": approver.kind.value, "id": str(found),
            "minutes": step.sla_minutes,
        })
    return stored


async def save_policy(adapter, ctx, policy: ApprovalPolicy) -> ApprovalPolicy:
    (action,) = policy.action_types
    account = next(iter(policy.account_ids), None)
    chain = _chain(policy)
    step = policy.steps[0] if policy.steps else ApprovalStep((), 1)
    automatic = policy.mode is ApprovalMode.AUTOMATIC
    if chain is not None:
        required, keys, second = 1, [], False
        seconds = chain[0].sla_minutes * 60
        expiry = _expiry_value(policy)
    else:
        required = 0 if automatic else 1 if policy.mode is ApprovalMode.SINGLE else step.required
        keys = [] if automatic else [item.ref for item in step.approvers]
        second = policy.mode is ApprovalMode.FOUR_EYES
        seconds = policy.expires_after_minutes * 60 or 86400
        expiry = "expire"

    async def work(session):
        roles = []
        for key in keys:
            role = await session.fetch_value("select kazsocial_role_id(%s)", (key,))
            if role is None:
                raise _said("That role is not stored.", "هذا الدور غير مسجّل.")
            roles.append(role)
        timed = [] if chain is None else await _step_ids(session, ctx, chain)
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
            "expires_after_s, active, priority, on_expiry) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s, %s, %s) "
            "on conflict (id) do update set workspace_id = excluded.workspace_id, "
            "account_id = excluded.account_id, action = excluded.action, name = excluded.name, "
            "required_approvals = excluded.required_approvals, "
            "required_role_ids = excluded.required_role_ids, "
            "second_approver = excluded.second_approver, "
            "expires_after_s = excluded.expires_after_s, active = excluded.active, "
            "priority = excluded.priority, on_expiry = excluded.on_expiry",
            (policy.id, ctx.tenant_id, policy.workspace_id, account, action, policy.name, required,
             roles, second, seconds, policy.enabled, policy.priority, expiry),
        )
        await session.execute(
            "delete from approval_policy_steps where tenant_id = %s and policy_id = %s",
            (ctx.tenant_id, policy.id),
        )
        for item in timed:
            await session.execute(
                "insert into approval_policy_steps "
                "(id, tenant_id, policy_id, position, approver_kind, approver_id, within_minutes) "
                "values (%s, %s, %s, %s, %s, %s, %s)",
                (new_id(), ctx.tenant_id, policy.id, item["position"], item["kind"],
                 item["id"], item["minutes"]),
            )
        await session.execute(_CLOSE_WAITING, (policy.id,))
        shown = [
            {"kind": item["kind"], "ref": item["id"], "minutes": item["minutes"]} for item in timed
        ]
        await _remember(session, ctx, policy, _snapshot(
            policy, shown, minutes=seconds // 60, expiry=expiry))
        await audit(session, ctx, "approvals.policy_saved", "approval_policy", policy.id, {
            "action": action, "mode": policy.mode.value, "required": required,
            "roles": keys, "steps": len(timed), "on_expiry": expiry,
            "account": str(account) if account is not None else None,
            "active": policy.enabled, "priority": policy.priority,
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
        await session.execute(
            "insert into approval_policy_changes "
            "(id, tenant_id, policy_id, changed_by, snapshot) "
            "select %s, tenant_id, id, %s, jsonb_build_object("
            "'name', name, 'action', action, 'on_expiry', on_expiry, "
            "'enabled', false, 'priority', priority, "
            "'minutes', expires_after_s / 60, 'steps', coalesce(("
            "select json_agg(json_build_object('kind', s.approver_kind, "
            "'ref', s.approver_id, 'minutes', s.within_minutes) order by s.position) "
            "from approval_policy_steps s "
            "where s.tenant_id = approval_policies.tenant_id "
            "and s.policy_id = approval_policies.id), '[]'::json)) "
            "from approval_policies where id = %s",
            (new_id(), _member(ctx), policy_id),
        )
        await audit(session, ctx, "approvals.policy_deleted", "approval_policy", policy_id, {})

    await _db(adapter).transaction(ctx, work)


def _change(row: dict) -> dict:
    snapshot = row["snapshot"]
    if isinstance(snapshot, str):
        snapshot = json.loads(snapshot)
    steps = tuple(
        {"kind": str(item.get("kind") or ""), "ref": str(item.get("ref") or ""),
         "minutes": int(item.get("minutes") or 0)}
        for item in (snapshot.get("steps") or ())
    )
    return {
        "changed_by": row["changed_by"],
        "changed_at": row["changed_at"],
        "who": str(row["who"] or ""),
        "name": str(snapshot.get("name") or ""),
        "action": str(snapshot.get("action") or ""),
        "on_expiry": str(snapshot.get("on_expiry") or ""),
        "enabled": bool(snapshot.get("enabled")),
        "priority": int(snapshot.get("priority") or 0),
        "minutes": int(snapshot.get("minutes") or 0),
        "steps": steps,
    }


async def history(adapter, ctx, policy_id) -> tuple[dict, ...]:
    """The saved changes, oldest first. The snapshot is the rule, nothing else."""

    async def work(session):
        rows = await session.fetch_all(
            "select c.changed_by, c.changed_at, c.snapshot, "
            "kazsocial_member_name(c.tenant_id, c.changed_by) as who "
            "from approval_policy_changes c "
            "where c.policy_id = %s order by c.changed_at, c.id",
            (policy_id,),
        )
        return tuple(_change(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)
