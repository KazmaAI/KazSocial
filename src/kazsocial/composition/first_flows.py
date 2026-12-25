"""The first rules of a connected account: what arrives is drafted and waits for a person.

Connecting from the command, the web or X's sign-in all come here. A flow is for a
network and a kind of message, not for one account, so it is made once, and the policy
it names must fit every account of that network.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.kinds import REPLY, SEND_PRIVATE
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.governor.ports import ApprovalMode, ApprovalPolicy, ApprovalPolicyId

logger = logging.getLogger("kazsocial.composition")

_NEEDS = frozenset({
    "approval.view", "approval_policy.manage", "behaviour.view", "behaviour.manage"})


async def ask_first(ctx: Context, policies, flows, account) -> None:
    """Private messages always; on X mentions and public replies too.

    A kind that has a flow already, in any state, is left as the organisation has it.
    """
    ctx = replace(ctx, permissions=ctx.permissions | _NEEDS)
    public = str(account.network) == "x.network"
    # One flow for each kind of message, so a mention is never answered in private.
    private = (
        "Private messages of", "flows.send_private", SEND_PRIVATE,
        ("conversations.private_message",) if public else ("",))
    mentions = (
        "Mentions of", "flows.answer", REPLY,
        ("conversations.mention", "conversations.public_reply", "conversations.summon"))
    there = {
        (flow.action_id, flow.interaction_kind) for flow in await flows.flows(ctx)
        if flow.trigger_id == "flows.interaction" and flow.network_id == str(account.network)
    }
    for title, flow_action, action, kinds in (mentions, private) if public else (private,):
        missing = [kind for kind in kinds if (flow_action, kind) not in there]
        if not missing:
            continue
        policy_id = await _policy_for(ctx, policies, action, account)
        for kind in missing:
            await flows.create(ctx, Flow(
                id=FlowId(new_id()), name=f"{title} {account.handle} {kind}".strip(),
                status=FlowStatus.ACTIVE, trigger_id="flows.interaction", action_id=flow_action,
                approval=FlowApproval.POLICY, approval_policy_id=policy_id,
                network_id=str(account.network), interaction_kind=kind))


async def _policy_for(ctx: Context, policies, action: str, account):
    """The organisation's own policy for this account, chosen as the database would.

    With none, one person approves, under a policy for every account. A policy that
    names one account would refuse the others: a named policy must apply.
    """
    fitting = [
        item for item in await policies.list_policies(ctx)
        if item.enabled and action in item.action_types
        and item.account_ids <= {account.id} and item.workspace_id in (None, account.workspace_id)
    ]
    if fitting:
        return max(fitting, key=lambda item: (
            2 * bool(item.account_ids) + (item.workspace_id is not None), item.priority)).id
    made = ApprovalPolicy(
        ApprovalPolicyId(new_id()), f"Waits for a yes. ينتظر الموافقة ({action})",
        frozenset({action}), ApprovalMode.SINGLE)
    await policies.save_policy(ctx, made)
    return made.id


def on_connect(runtime) -> Callable[[Context, object], Awaitable[None]]:
    """``(ctx, account_id)``, for the services that connect an account."""
    async def connected(ctx: Context, account_id) -> None:
        try:
            account = await runtime.store.get_account(ctx, account_id)
            await ask_first(ctx, runtime.rules["approvals"], runtime.flow, account)
        except Exception as exc:  # the account is connected; connecting again makes them
            logger.warning("The first flows of an account were not made: %s", type(exc).__name__)

    return connected
