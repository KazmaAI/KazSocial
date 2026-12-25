"""Handlers of the organisation's numbers, health and alerts, and of one's organisations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from kazsocial.api.handlers import _need, route
from kazsocial.api.http import ApiError, reply
from kazsocial.api.library import _ask
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import KazSocialError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.analytics.ports import MetricQuery
from kazsocial.modules.observability.ports import HealthState

_NUMBERS = {
    "home": "home_numbers", "response-times": "response_times", "model-spend": "model_spend",
}
_LONGEST = timedelta(days=366)


# --- numbers and costs -------------------------------------------------------


def _query(r) -> MetricQuery:
    """The asked days, the last thirty unless said, and never more than a year."""
    try:
        end = datetime.fromisoformat(r.query["end"]) if r.query.get("end") else None
        start = datetime.fromisoformat(r.query["start"]) if r.query.get("start") else None
        zone = r.query.get("time_zone") or "UTC"
        ZoneInfo(zone)
    except Exception:
        raise ApiError(400, "field.period") from None
    end = end or datetime.now(timezone.utc)
    start = start or end - timedelta(days=30)
    if end.tzinfo is None or start.tzinfo is None or not timedelta(0) < end - start <= _LONGEST:
        raise ApiError(400, "field.period")
    return MetricQuery((), start, end, time_zone=zone)


async def _numbers(deps, r, name: str):
    service = _need(deps, r, "metrics")
    found = await getattr(service, _NUMBERS[name])(r.ctx, _query(r))
    return reply({"items": found, "next_cursor": None})


@route("GET", "analytics", asks=("analytics.view",))
async def home_numbers(deps, r):
    """Received, answered, waiting, refused and cost, per workspace and day."""
    return await _numbers(deps, r, "home")


@route("GET", "analytics/{id}", asks=("analytics.view",))
async def numbers(deps, r):
    """``{id}``: home, response-times or model-spend."""
    if r.params["id"] not in _NUMBERS:
        raise ApiError(404, "not_found")
    return await _numbers(deps, r, r.params["id"])


# --- health ------------------------------------------------------------------


@route("GET", "health/ready")
async def ready(deps, r):
    """One word, for anyone: no names and no reasons."""
    found = await _need(deps, r, "health").open_answer()
    return reply(found, 503 if found["status"] == HealthState.FAILING.value else 200)


async def _checks(deps, r):
    found = await _need(deps, r, "health").details(r.ctx)
    return [{"id": name, "status": state, "message": words} for name, state, words in found]


@route("GET", "health/checks", asks=("health.view",))
async def health_checks(deps, r):
    return reply({"items": await _checks(deps, r), "next_cursor": None})


@route("GET", "health/checks/{id}", asks=("health.view",))
async def health_check(deps, r):
    found = next((c for c in await _checks(deps, r) if c["id"] == r.params["id"]), None)
    if found is None:
        raise ApiError(404, "not_found")
    return reply(found)


# --- alerts ------------------------------------------------------------------


async def _firing(deps, r):
    return await _ask(deps, r, "alert.view", "alerts", "firing")


@route("GET", "alerts", asks=("alert.view",))
async def alerts(deps, r):
    return reply({"items": await _firing(deps, r), "next_cursor": None})


@route("GET", "alerts/{id}", asks=("alert.view",))
async def alert(deps, r):
    found = [a for a in await _firing(deps, r) if a.alert_id == r.params["id"]]
    if not found:
        raise ApiError(404, "not_found")
    return reply({"items": found, "next_cursor": None})


@route("POST", "alerts/{id}/acknowledge", asks=("alert.manage",))
async def acknowledge(deps, r):
    await _need(deps, r, "alerts").acknowledge(
        r.ctx, r.params["id"], fingerprint=r.text("fingerprint", 200, required=False))
    return reply()


@route("POST", "alerts/{id}/resolve", asks=("alert.manage",))
async def resolve_alert(deps, r):
    await _need(deps, r, "alerts").resolve(
        r.ctx, r.params["id"], fingerprint=r.text("fingerprint", 200, required=False))
    return reply()


# --- one's organisations -----------------------------------------------------


@route("GET", "me/organisations")
async def my_organisations(deps, r):
    """Where this person is a member; the id is what switching organisation takes."""
    accounts, tenants = _need(deps, r, "accounts", "tenant_store")
    items = []
    for found in await accounts.organisations(r.ctx):
        other = Context(tenant_id=found, actor=Actor(ActorKind.SYSTEM, new_id()),
                        trace_id=r.ctx.trace_id)
        try:
            profile = await tenants.get_tenant(other)
            name, name_ar = profile.name, profile.name_ar
        except KazSocialError:
            name = name_ar = ""
        items.append({"id": found, "name": name, "name_ar": name_ar,
                      "current": found == r.ctx.tenant_id})
    return reply({"items": items, "next_cursor": None})
