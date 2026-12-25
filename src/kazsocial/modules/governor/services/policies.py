"""Approval policies and tool policies. Saving a policy checks the registered id."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.conversations.ports import ConnectedAccountId
from kazsocial.modules.governor.kinds import require_action, require_tool
from kazsocial.modules.governor.ports import (
    ApprovalMode,
    ApprovalPolicy,
    ApprovalPolicyId,
    ApprovalStep,
    ApprovalStore,
    ApproverKind,
    ApproverRef,
    RiskLevel,
    ToolPolicy,
    ToolPolicyStorePort,
)


#: What the table cannot hold, or nothing reads. A policy that sets one is not saved.
_PLAIN = ApprovalPolicy(id=ApprovalPolicyId(UUID(int=0)), name="", action_types=frozenset(),
                        mode=ApprovalMode.SINGLE)
_UNHELD = ("min_risk", "auto_approve", "on_expiry", "escalate_to", "allow_edit_before_approve",
           "require_comment_on_reject", "surfaces")
#: The actions a template covers.
_TEMPLATE_ACTIONS = ("conversations.publish", "conversations.reply", "conversations.send_private")
_TEMPLATES = (
    ("individual", "One person approves. يعتمد شخص واحد", ApprovalMode.SINGLE, 1, ""),
    ("company", "Another approves what one wrote. يعتمد غير الكاتب", ApprovalMode.FOUR_EYES, 1, "publisher"),
    ("government", "Two others approve. يعتمد اثنان غير الكاتب", ApprovalMode.FOUR_EYES, 2, "publisher"),
)


def _is_chain(policy: ApprovalPolicy) -> bool:
    """A chain names minutes, more than one step, or a member rather than only a role."""
    steps = policy.steps
    return bool(
        len(steps) > 1
        or any(step.sla_minutes for step in steps)
        or any(item.kind is not ApproverKind.ROLE for step in steps for item in step.approvers)
    )


def _chain_said(policy: ApprovalPolicy) -> str | None:
    """``None`` when this is not a chain. Empty when the chain can be kept."""
    if not _is_chain(policy):
        return None
    if policy.mode is ApprovalMode.AUTOMATIC:
        return "A chain is not automatic. السلسلة ليست آلية."
    held = tuple(name for name in _UNHELD if name != "on_expiry")
    if any(getattr(policy, name) != getattr(_PLAIN, name) for name in held):
        return ("Risk, automatic rules and surfaces are not kept yet. "
                "الخطورة والقواعد الآلية وأسطح القرار لا تُحفظ بعد.")
    for step in policy.steps:
        kind = step.approvers[0].kind if len(step.approvers) == 1 else None
        if step.required != 1 or step.sla_minutes < 1 or kind not in (
            ApproverKind.ROLE, ApproverKind.MEMBER,
        ):
            return ("Each step names one person or one role, and the minutes before the next. "
                    "كل خطوة تسمّي شخصا أو دورا، ودقائق ما قبل التالية.")
    return ""


def _refuse_unheld(policy: ApprovalPolicy) -> None:
    said = ""
    steps = policy.steps
    chain = _chain_said(policy)
    if len(policy.action_types) != 1 or len(policy.account_ids) > 1:
        said = ("A policy covers one action, and one account or all of them. "
                "السياسة لفعل واحد، ولحساب واحد أو لكل الحسابات.")
    elif chain is not None:
        said = chain
    elif policy.mode is ApprovalMode.SEQUENTIAL or len(steps) > 1:
        said = "A chain of steps is not kept yet. سلسلة الخطوات لا تُحفظ بعد."
    elif steps and (
        len(steps[0].approvers) > 1 or steps[0].sla_minutes
        or any(item.kind is not ApproverKind.ROLE for item in steps[0].approvers)
    ):
        said = ("A policy names one role at most, and no other kind of approver yet. "
                "تسمّي السياسة دورا واحدا على الأكثر، ولا تقبل نوعا آخر من المعتمدين بعد.")
    elif steps and (steps[0].required < 1 or (policy.mode is ApprovalMode.SINGLE and steps[0].required > 1)):
        said = "The number of approvers does not fit the mode. عدد المعتمدين لا يناسب النمط."
    elif policy.mode is ApprovalMode.N_OF_M and not steps:
        said = "Say how many approve. حدّد عدد المعتمدين."
    elif any(getattr(policy, name) != getattr(_PLAIN, name) for name in _UNHELD):
        said = ("Risk, automatic rules, escalation and surfaces are not kept yet. "
                "الخطورة والقواعد الآلية والتصعيد وأسطح القرار لا تُحفظ بعد.")
    if said:
        raise ConfigError(said)


@dataclass(frozen=True, slots=True)
class PolicyStepChange:
    """One step as it was saved: a role or a member, and the minutes."""

    kind: str
    ref: str
    minutes: int


@dataclass(frozen=True, slots=True)
class PolicyChange:
    """Who changed a policy, when, and the rule they saved. No message and no secret."""

    changed_by: UUID | None
    changed_at: datetime
    name: str
    action: str
    on_expiry: str
    enabled: bool
    priority: int
    minutes: int
    steps: tuple[PolicyStepChange, ...]
    who: str = ""


class ApprovalPolicyService:
    """Keeps the organisation's approval policies."""

    def __init__(self, store: ApprovalStore, registries: object | None = None) -> None:
        self.store = store
        self._registries = registries

    async def list_policies(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
    ) -> tuple[ApprovalPolicy, ...]:
        """Every policy, switched off ones too."""
        ctx.require("approval.view")
        return await self.store.list_policies(ctx, workspace_id)

    async def save_policy(self, ctx: Context, policy: ApprovalPolicy) -> ApprovalPolicy:
        """Create or change a policy. What was waiting under it is asked again.

        ``four_eyes`` keeps the author out of the count. No policy lifts a floor.
        """
        ctx.require("approval_policy.manage")
        for action_id in policy.action_types:
            require_action(self._registries, action_id)
        _refuse_unheld(policy)
        return await self.store.save_policy(ctx, policy)

    async def history(self, ctx: Context, policy_id: ApprovalPolicyId) -> tuple[PolicyChange, ...]:
        """Who changed this policy, and what they saved, oldest first.

        The right is the one that may see policies. The rows hold the rule, not
        a message and not a secret.
        """
        ctx.require("approval.view")
        rows = await self.store.policy_history(ctx, policy_id)
        return tuple(
            PolicyChange(
                changed_by=row["changed_by"], changed_at=row["changed_at"], who=row["who"],
                name=row["name"], action=row["action"], on_expiry=row["on_expiry"],
                enabled=row["enabled"], priority=row["priority"], minutes=row["minutes"],
                steps=tuple(
                    PolicyStepChange(item["kind"], item["ref"], item["minutes"])
                    for item in row["steps"]
                ),
            )
            for row in rows
        )

    async def delete_policy(self, ctx: Context, policy_id: ApprovalPolicyId) -> None:
        """Switch a policy off; actions it covered fall to the next one, or to one person."""
        ctx.require("approval_policy.manage")
        await self.store.delete_policy(ctx, policy_id)

    async def simulate(
        self, ctx: Context, action: str, account_id: ConnectedAccountId | None, risk: RiskLevel
    ) -> tuple[ApprovalPolicy, ...]:
        """Which policies would apply, the chosen one first, without asking anyone.

        Empty: no policy, so one person approves where approval is asked for.
        """
        ctx.require("approval.view")
        require_action(self._registries, action)
        return await self.store.matching_policies(ctx, action, account_id=account_id, risk=risk)

    async def templates(self, ctx: Context) -> tuple[ApprovalPolicy, ...]:
        """Ready-made policies, for public posts and replies and private messages."""
        ctx.require("approval.view")
        return tuple(
            ApprovalPolicy(
                id=ApprovalPolicyId(uuid5(NAMESPACE_URL, f"kazsocial:policy:{key}:{action}")),
                name=name, action_types=frozenset({action}), mode=mode,
                steps=(ApprovalStep(
                    (ApproverRef(ApproverKind.ROLE, role),) if role else (), required),),
            )
            for key, name, mode, required, role in _TEMPLATES for action in _TEMPLATE_ACTIONS
        )

    async def floors(self, ctx: Context) -> tuple[dict, ...]:
        """The floors that hold whatever a policy says. They are shown, never changed."""
        ctx.require("approval.view")
        entries = getattr(self._registries, "entries", ())
        return tuple(
            {"id": entry.id, "title": entry.value.title} for entry in entries
            if entry.kind is RegistryKind.FLOORS and getattr(entry.value, "title", None) is not None
        )

    async def apply_template(self, ctx: Context, template_key: str) -> tuple[ApprovalPolicy, ...]:
        """Start from a ready-made set of policies, as new rows the organisation can change."""
        ctx.require("approval_policy.manage")
        ids = {
            uuid5(NAMESPACE_URL, f"kazsocial:policy:{template_key}:{action}")
            for action in _TEMPLATE_ACTIONS
        }
        chosen = [item for item in await self.templates(replace(
            ctx, permissions=ctx.permissions | {"approval.view"})) if item.id in ids]
        if not chosen:
            raise ConfigError("That template is not known. هذا القالب غير معروف.")
        return tuple([await self.save_policy(ctx, replace(item, id=ApprovalPolicyId(new_id())))
                      for item in chosen])


class ToolPolicyService:
    """Whether a tool may run. An unknown tool is refused first."""

    def __init__(self, store: ToolPolicyStorePort, registries: object | None = None) -> None:
        self.store = store
        self._registries = registries

    async def policies(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
    ) -> tuple[ToolPolicy, ...]:
        """The stored policies."""
        return await self.store.tool_policies(ctx, workspace_id)

    async def save(self, ctx: Context, policy: ToolPolicy) -> None:
        """Add or change a tool policy."""
        if isinstance(policy, ToolPolicy):
            require_tool(self._registries, policy.tool_name)
        await self.store.save_tool_policy(ctx, policy)

    async def remove(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None = None,
    ) -> None:
        """Remove a tool policy."""
        if isinstance(tool_name, str):
            require_tool(self._registries, tool_name)
        await self.store.remove_tool_policy(ctx, tool_name, workspace_id)
