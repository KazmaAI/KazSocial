"""Handlers a person watches the product with: sends whose outcome is not known,
and why the agent answered as it did."""

from __future__ import annotations

from uuid import UUID

from kazsocial.api.handlers import _need, _reads, route
from kazsocial.api.http import ApiError, reply
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.modules.agent.ports import RunQuery, StepKind

_MOST = 100


async def _words(deps, r, draft_id):
    """The words that were sent, when this member may read them; otherwise None."""
    if draft_id is None or deps.drafts is None:
        return None
    try:
        versions = await deps.drafts.versions(r.ctx, draft_id)
    except (NotPermitted, PolicyRefused, ConfigError):
        return None
    return versions[-1].text if versions else None


async def _account(deps, r, target: str):
    try:
        return await deps.conversations.get_account(r.ctx, UUID(target))
    except (ConfigError, ValueError):
        return None


@route("GET", "effects", asks=("effect.view", "dm.view", "post.view"))
async def outcomes(deps, r):
    """Network sends nobody knows the outcome of. A chat card is not one: it has its own desk."""
    if r.query.get("state", "unknown") != "unknown":
        raise ApiError(400, "field.state")
    journal, flows, _ = _need(deps, r, "effect_journal", "flow_store", "conversations")
    records = await _reads(deps, r).of(r.ctx, "effect.view", journal.list_unknown, limit=_MOST)
    more = len(records) == _MOST
    records = [item for item in records if not item.kind.startswith("channel.")]
    asked = await flows.unsettled(r.ctx, [item.id for item in records])
    items = []
    for record in records:
        found = asked.get(record.id, {})
        account = await _account(deps, r, record.target)
        text = await _words(deps, r, found.get("draft_id"))
        items.append({
            "id": record.id, "kind": record.kind, "sent_at": record.started_at or record.created_at,
            "account": None if account is None else account.handle,
            "network": None if account is None else str(account.network),
            "text": text, "checks": found.get("attempts", 0),
            "checking_ended": found.get("ended_at"),
            # Only then may a person decide; the database refuses it earlier.
            "can_settle": found.get("ended_at") is not None, "detail": record.detail,
        })
    return reply({"items": items, "more": more, "next_cursor": None})


@route("POST", "effects/{id}/resolve", asks=("effect.view", "effect.resolve"))
async def settle(deps, r):
    """What the person saw on the platform. It records and never sends."""
    effects = _need(deps, r, "effects")
    happened = r.json().get("happened")
    if not isinstance(happened, bool):
        raise ApiError(400, "field.happened")
    record = await effects.resolve_by_person(
        r.ctx, r.id(), happened=happened, note=r.text("note", 500))
    return reply({"id": record.id, "status": record.status.value})


# --- why the agent answered so -----------------------------------------------


async def _run(deps, r, method: str, *args):
    records = _need(deps, r, "agent_records")
    return await _reads(deps, r).of(r.ctx, "agent.view", getattr(records, method), *args)


@route("GET", "agent/runs", asks=("agent.view",))
async def agent_runs(deps, r):
    found = await _run(deps, r, "find_runs", RunQuery(limit=r.page().limit))
    return reply({"items": found, "next_cursor": None})


@route("GET", "agent/runs/{id}", asks=("agent.view",))
async def agent_run(deps, r):
    return reply(await _run(deps, r, "get_run", r.id()))


@route("GET", "agent/runs/{run_id}/steps", asks=("agent.view",))
async def agent_steps(deps, r):
    found = await _run(deps, r, "run_steps", r.id("run_id"))
    # The words of each reason, lent by the composition; a code with none is left out.
    known, asked = deps.agent_reasons or {}, []
    for step in found:
        if step.kind is StepKind.ESCALATION:
            codes = step.summary.removeprefix("needs a person: ").split(", ")
            asked += [known[code] for code in codes if code in known]
    return reply({"items": found, "asked": asked, "next_cursor": None})


@route("GET", "agent/runs/{run_id}/tool-calls", asks=("agent.view", "dm.view"))
async def agent_tool_calls(deps, r):
    """What a tool was given may quote a private message: only with the right to read one."""
    calls = await _run(deps, r, "tool_calls", r.id("run_id"))
    private = await deps.may(r.ctx, r.ctx.actor.id, "dm.view", None) is True
    items = [call if private else {**call, "arguments": None} for call in calls]
    return reply({"items": items, "private_shown": private, "next_cursor": None})
