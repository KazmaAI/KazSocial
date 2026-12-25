"""A member's correction offered as an approved answer, and the written special days."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.handlers import _need, route
from kazsocial.api.http import reply
from kazsocial.api.library import _ask
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.behaviour.ports import Occasion
from kazsocial.modules.behaviour.services.occasions import OccasionService


@route("POST", "knowledge/approved-answers/from-correction")
async def from_correction(deps, r):
    """A draft answer only. The server itself says whose names to take out."""
    service, inbox = _need(deps, r, "answers", "inbox")
    private = await inbox.person_names(r.ctx, r.uuid_field("interaction_id"))
    found = await service.offer_correction(
        r.ctx, r.text("question", 8000),
        Bilingual(r.text("answer_en", 8000), r.text("answer_ar", 8000)), private)
    return reply({"id": found}, 201)


# --- special days ------------------------------------------------------------

_DAY = ("kind", "name", "start", "end", "country", "tone_note")
_SEE, _CHANGE = ("behaviour.view",), ("behaviour.view", "behaviour.manage")


async def _days(deps, r):
    """The written days that are not long past."""
    today = date.today()
    return await _ask(
        deps, r, "behaviour.view", "behaviour_store", "confirmed_occasions",
        today - timedelta(days=31), today + timedelta(days=800), None)


async def _day(deps, r):
    return common.one(await _days(deps, r), r.id())


def _written(deps, r) -> OccasionService:
    """Writing needs the store alone; the calendar's expectations are not asked for here."""
    return OccasionService((), _need(deps, r, "behaviour_store"))


async def _day_version(deps, r) -> str:
    return common.tag(await _day(deps, r))


@route("GET", "occasions", asks=_SEE)
async def days(deps, r):
    return common.paged(r, await _days(deps, r))


@route("GET", "occasions/{id}", asks=_SEE)
async def day(deps, r):
    return common.shown(await _day(deps, r))


@route("POST", "occasions", asks=_CHANGE)
async def add_day(deps, r):
    service = _written(deps, r)
    return reply({"id": await service.confirm(r.ctx, build(Occasion, r.json(), _DAY))}, 201)


@route("PATCH", "occasions/{id}", version=_day_version, asks=_CHANGE)
async def change_day(deps, r):
    service = _written(deps, r)
    changes = fields(Occasion, r.json(), _DAY)
    await service.change(r.ctx, replace(await _day(deps, r), **changes))
    return reply()


@route("DELETE", "occasions/{id}", version=_day_version, asks=_CHANGE)
async def remove_day(deps, r):
    service = _written(deps, r)
    found = await _day(deps, r)
    await service.remove(r.ctx, found.id, found.version)
    return reply()


# --- trying the agent --------------------------------------------------------


@route("POST", "agent/try", asks=("moderation.view",))
async def try_agent(deps, r):
    """The whole answer to a typed message: a draft and why. Nothing is sent."""
    service = getattr(deps, "trying", None)
    if service is None:
        raise NotWired(r.route.option_id)
    found = await service.answer(r.ctx, r.text("text", 4000))
    return reply({
        "answer": found.text, "language": found.language, "failed": found.failed,
        "needs_person": found.needs_person, "sources": [c.title for c in found.sources if c.title],
    })


# --- what this member may press ----------------------------------------------

#: The rights behind the screens' buttons. The server asks again at every change.
BUTTON_RIGHTS = (
    "alert.manage", "approval.request", "approval_policy.manage", "behaviour.manage",
    "channel.manage", "draft.create", "draft.delete", "draft.edit", "kill_switch.engage",
    "kill_switch.release", "knowledge.approve", "knowledge.manage", "member.invite",
    "member.manage", "member.remove", "mention.manage", "moderation.manage",
    "network_account.connect", "reply.publish", "role.assign", "stance.manage",
    "workspace.create", "workspace.manage",
)


@route("GET", "me/rights")
async def my_rights(deps, r):
    """Held for the whole organisation or in any workspace, so no button is hidden wrongly."""
    org = _need(deps, r, "org")
    spaces = await org.list_workspaces(r.ctx, PageRequest(limit=50), False)
    scopes = [None, *(space.id for space in spaces.items)]
    held = []
    for right in BUTTON_RIGHTS:
        for scope in scopes:
            if await deps.may(r.ctx, r.ctx.actor.id, right, scope):
                held.append(right)
                break
    return reply({"items": held})
