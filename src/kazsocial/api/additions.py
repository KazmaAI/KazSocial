"""A member's correction offered as an approved answer, and the written special days."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from kazsocial.api import common
from kazsocial.api.decode import build, fields
from kazsocial.api.handlers import _need, route
from kazsocial.api.http import reply
from kazsocial.api.library import _ask
from kazsocial.kernel.i18n import Bilingual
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
