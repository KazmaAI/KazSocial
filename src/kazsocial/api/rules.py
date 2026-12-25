"""Handlers of the organisation's rules: approval policies, circuits, timing,
engagement, escalations and crisis. The services check their own rights, so each
route names them in ``asks``."""

from __future__ import annotations

from dataclasses import replace

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.handlers import _need, route
from kazsocial.api.http import ApiError, reply
from kazsocial.api.library import _ask
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.ports import (
    ApprovalPolicy, BlackoutPeriod, Circuit, CrisisLevel, EngagementRules, PostingCaps, QuietHours,
    RiskLevel,
)

_POLICY = (
    "name", "action_types", "mode", "steps", "workspace_id", "account_ids", "min_risk",
    "auto_approve", "expires_after_minutes", "on_expiry", "escalate_to",
    "allow_edit_before_approve", "require_comment_on_reject", "surfaces", "priority", "enabled",
)
_CIRCUIT = (
    "account_id", "use", "mode", "trust", "allowed_people", "allowed_lists", "allowed_tags",
    "members_allowed", "closed_response", "per_person_per_day",
)
_QUIET = ("weekdays", "start", "end", "time_zone", "action", "account_id", "workspace_id")
_BLACKOUT = ("reason", "start", "end", "note", "account_ids", "allow_essential", "workspace_id")
_CAPS = (
    "posts_per_hour", "posts_per_day", "replies_per_hour", "replies_per_day", "dms_per_day",
    "min_gap_minutes",
)
_ENGAGEMENT = (
    "verified_only", "min_followers", "min_account_age_days", "ignore_suspected_bots", "languages",
    "max_replies_per_person_per_day", "answer_replies_to_replies",
)

_SEE, _CHANGE = ("settings.view",), ("settings.view", "settings.manage")


# --- approval policies -------------------------------------------------------


async def _policies(deps, r):
    workspace = common.given(r, "workspace_id", required=False)
    return await _need(deps, r, "approval_policies").list_policies(r.ctx, workspace)


async def _policy(deps, r):
    return common.one(await _policies(deps, r), r.id())


@route("GET", "approval-policies", asks=("approval.view",))
async def approval_policies(deps, r):
    return common.paged(r, await _policies(deps, r))


@route("GET", "approval-policies/templates", asks=("approval.view",))
async def approval_templates(deps, r):
    service = _need(deps, r, "approval_policies")
    return reply({"items": await service.templates(r.ctx), "floors": await service.floors(r.ctx),
                  "next_cursor": None})


@route("POST", "approval-policies/simulate", asks=("approval.view",))
async def simulate(deps, r):
    service = _need(deps, r, "approval_policies")
    account = r.uuid_field("account_id", required=False)
    risk = common.chosen(RiskLevel, r.text("risk", 10, required=False) or "low", "risk")
    found = await service.simulate(r.ctx, r.text("action", 100), account, risk)
    return reply({"items": found, "next_cursor": None})


@route("GET", "approval-policies/{id}", asks=("approval.view",))
async def approval_policy(deps, r):
    return common.shown(await _policy(deps, r))


@route("GET", "approval-policies/{id}/history", asks=("approval.view",))
async def approval_policy_history(deps, r):
    """Who changed this policy, and what they saved. The right is approval.view."""
    changes = await _need(deps, r, "approval_policies").history(r.ctx, r.id())
    return reply({"items": changes, "next_cursor": None})


@route("POST", "approval-policies", asks=("approval_policy.manage",))
async def add_policy(deps, r):
    service = _need(deps, r, "approval_policies")
    policy = build(ApprovalPolicy, r.json(), _POLICY, id=new_id())
    return reply(await service.save_policy(r.ctx, policy), 201)


async def _policy_version(deps, r) -> str:
    return common.tag(await _policy(deps, r))


@route("PATCH", "approval-policies/{id}", version=_policy_version,
       asks=("approval.view", "approval_policy.manage"))
async def change_policy(deps, r):
    service = _need(deps, r, "approval_policies")
    changes = fields(ApprovalPolicy, r.json(), _POLICY)
    return reply(await service.save_policy(r.ctx, replace(await _policy(deps, r), **changes)))


@route("DELETE", "approval-policies/{id}", asks=("approval_policy.manage",))
async def delete_policy(deps, r):
    await _need(deps, r, "approval_policies").delete_policy(r.ctx, r.id())
    return reply()


# --- circuits ----------------------------------------------------------------


async def _circuits(deps, r):
    return await _need(deps, r, "governor").circuits(
        r.ctx, common.given(r, "account_id", required=False),
        common.given(r, "workspace_id", required=False))


async def _circuit(deps, r):
    return common.one(await _circuits(deps, r), r.id())


@route("GET", "circuits", asks=_SEE)
async def circuits(deps, r):
    return common.paged(r, await _circuits(deps, r))


@route("GET", "circuits/{id}", asks=_SEE)
async def circuit(deps, r):
    return common.shown(await _circuit(deps, r))


@route("POST", "circuits", asks=_CHANGE)
async def add_circuit(deps, r):
    service = _need(deps, r, "governor")
    found = build(Circuit, r.json(), _CIRCUIT, id=new_id())
    return reply({"id": await service.save_circuit(r.ctx, found)}, 201)


async def _circuit_version(deps, r) -> str:
    return common.tag(await _circuit(deps, r))


@route("PATCH", "circuits/{id}", version=_circuit_version, asks=_CHANGE)
async def change_circuit(deps, r):
    service = _need(deps, r, "governor")
    changes = fields(Circuit, r.json(), _CIRCUIT)
    await service.save_circuit(r.ctx, replace(await _circuit(deps, r), **changes))
    return reply()


# --- quiet hours and blackout periods ----------------------------------------


def _times(path: str, method: str, args: tuple, cls: type, allowed: tuple, save: str) -> None:
    """One kind of time without posting. Removing one archives it."""

    async def all_of(deps, r):
        found = await _ask(deps, r, "behaviour.view", "policy_store", method, *args)
        return [item for item in found if not item.archived]

    async def found(deps, r):
        return common.one(await all_of(deps, r), r.id())

    async def version(deps, r) -> str:
        return common.tag(await found(deps, r))

    async def listed(deps, r):
        return common.paged(r, await all_of(deps, r))

    async def read(deps, r):
        return common.shown(await found(deps, r))

    async def add(deps, r):
        service = _need(deps, r, "timing")
        record = build(cls, r.json(), allowed, id=new_id())
        await getattr(service, save)(r.ctx, record)
        return reply({"id": record.id}, 201)

    async def change(deps, r):
        service = _need(deps, r, "timing")
        changes = fields(cls, r.json(), allowed)
        await getattr(service, save)(r.ctx, replace(await found(deps, r), **changes))
        return reply()

    async def remove(deps, r):
        service = _need(deps, r, "timing")
        await getattr(service, save)(r.ctx, replace(await found(deps, r), archived=True))
        return reply()

    route("GET", path)(listed)
    route("GET", path + "/{id}")(read)
    route("POST", path, asks=_CHANGE)(add)
    route("PATCH", path + "/{id}", version=version, asks=_CHANGE)(change)
    route("DELETE", path + "/{id}", asks=_CHANGE)(remove)


_times("quiet-hours", "quiet_hours", (), QuietHours, _QUIET, "save_quiet_hours")
_times("blackout-periods", "blackout_periods", (None,), BlackoutPeriod, _BLACKOUT, "save_blackout")


# --- caps and engagement, one of each per account: {id} is the account --------


async def _caps(deps, r):
    found = await _ask(deps, r, "behaviour.view", "policy_store", "posting_caps", r.id())
    if found is None:
        raise ApiError(404, "not_found")
    return found


async def _engagement(deps, r):
    found = await _need(deps, r, "engagement").rules(r.ctx, r.id())
    if found is None:
        raise ApiError(404, "not_found")
    return found


@route("GET", "posting-caps/{id}")
async def posting_caps(deps, r):
    return common.shown(await _caps(deps, r))


@route("GET", "engagement-rules/{id}", asks=_SEE)
async def engagement_rules(deps, r):
    return common.shown(await _engagement(deps, r))


@route("POST", "posting-caps", asks=_CHANGE)
async def add_caps(deps, r):
    """An account that has caps is changed with PATCH, so no change is lost."""
    service = _need(deps, r, "timing")
    caps = build(PostingCaps, r.json(), ("account_id", *_CAPS))
    held = await _ask(deps, r, "behaviour.view", "policy_store", "posting_caps", caps.account_id)
    if held is not None:
        raise ApiError(409, "already_there")
    await service.save_caps(r.ctx, caps)
    return reply(status=201)


@route("POST", "engagement-rules", asks=_CHANGE)
async def add_engagement(deps, r):
    service = _need(deps, r, "engagement")
    rules = build(EngagementRules, r.json(), ("account_id", *_ENGAGEMENT))
    if await service.rules(r.ctx, rules.account_id) is not None:
        raise ApiError(409, "already_there")
    await service.save_rules(r.ctx, rules)
    return reply(status=201)


async def _caps_version(deps, r) -> str:
    return common.tag(await _caps(deps, r))


async def _engagement_version(deps, r) -> str:
    return common.tag(await _engagement(deps, r))


@route("PATCH", "posting-caps/{id}", version=_caps_version, asks=_CHANGE)
async def change_caps(deps, r):
    service = _need(deps, r, "timing")
    changes = fields(PostingCaps, r.json(), _CAPS)
    await service.save_caps(r.ctx, replace(await _caps(deps, r), **changes))
    return reply()


@route("PATCH", "engagement-rules/{id}", version=_engagement_version, asks=_CHANGE)
async def change_engagement(deps, r):
    service = _need(deps, r, "engagement")
    changes = fields(EngagementRules, r.json(), _ENGAGEMENT)
    await service.save_rules(r.ctx, replace(await _engagement(deps, r), **changes))
    return reply()


# --- escalations and crisis --------------------------------------------------


async def _escalations(deps, r):
    return await _need(deps, r, "escalations").unfinished(r.ctx)


@route("GET", "escalations", asks=("escalation.view",))
async def escalations(deps, r):
    return common.paged(r, await _escalations(deps, r))


@route("GET", "escalations/{id}", asks=("escalation.view",))
async def escalation(deps, r):
    return common.shown(common.one(await _escalations(deps, r), r.id()))


@route("POST", "escalations/{id}/assign", asks=("escalation.manage",))
async def assign(deps, r):
    service = _need(deps, r, "escalations")
    member = r.uuid_field("member_id", required=False) or r.ctx.actor.id
    await service.acknowledge(r.ctx, r.id(), member)
    return reply()


@route("POST", "escalations/{id}/resolve", asks=("escalation.manage",))
async def resolve(deps, r):
    await _need(deps, r, "escalations").resolve(r.ctx, r.id(), r.text("note", 2000))
    return reply()


@route("GET", "crisis-modes/{id}", asks=("escalation.view",))
async def crisis_mode(deps, r):
    """``{id}`` is the workspace."""
    return reply(await _need(deps, r, "crisis").current(r.ctx, r.id()))


@route("POST", "crisis-modes/{id}/activate", asks=("crisis.activate",))
async def declare_crisis(deps, r):
    service = _need(deps, r, "crisis")
    level = common.chosen(CrisisLevel, r.text("level", 10), "level")
    await service.declare(r.ctx, r.id(), level, r.text("note", 2000))
    return reply()


@route("POST", "crisis-modes/{id}/deactivate", asks=("crisis.activate",))
async def stand_down(deps, r):
    await _need(deps, r, "crisis").stand_down(r.ctx, r.id())
    return reply()
