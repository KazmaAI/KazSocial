"""Handlers of a member's own posts: help from the agent, a time to send, what
waits, what was published, and deleting it. A new post itself is ``POST
/v1/drafts`` and its words ``PATCH /v1/drafts/{id}``. The services check the
member's right on the account themselves."""

from __future__ import annotations

from kazsocial.api import common, desk
from kazsocial.api.handlers import _draft_tag, _need, route
from kazsocial.api.http import ApiError, reply
from kazsocial.kernel.errors import ConfigError, NotPermitted
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.conversations.ports import (
    REPLY, DraftBrief, DraftState, PublicationState,
)
from kazsocial.modules.flows.ports import DeletionPending

#: What a page of published and waiting words shows: never a private message.
_PUBLIC = ("conversations.publish", REPLY)


async def _draft_version(deps, r) -> str:
    return _draft_tag(await _need(deps, r, "drafts").get(r.ctx, r.id()))


@route("POST", "drafts/from-brief")
async def from_brief(deps, r):
    """The agent writes a post as this member's draft. Nothing is sent."""
    service = _need(deps, r, "flows")
    body = r.json()
    brief = DraftBrief(
        topic=r.text("topic", 2000),
        language=common.chosen(Locale, body.get("language", "en"), "language"),
        points=r.texts("points", 10) if body.get("points") else (),
        persona_id=r.uuid_field("persona_id", required=False),
    )
    found = await service.draft_from_brief(r.ctx, r.uuid_field("account_id"), brief)
    return reply({"id": found}, 201)


@route("POST", "drafts/{id}/schedule", version=_draft_version)
async def schedule_draft(deps, r):
    """A time to send, not before. A draft not yet submitted is submitted with it."""
    at = desk._moment(r, "at")
    service = _need(deps, r, "drafts")
    found = await service.get(r.ctx, r.id())
    if found.state is DraftState.SUBMITTED:
        await service.schedule(r.ctx, r.id(), at)
        return reply()
    if not await deps.may(r.ctx, r.ctx.actor.id, "approval.request", None):
        raise NotPermitted("approval.request")
    return reply({"approval_request_id": await service.submit(r.ctx, r.id(), at)})


@route("POST", "drafts/{id}/unschedule", version=_draft_version)
async def unschedule_draft(deps, r):
    """Take a timed submission back before its time: nothing is sent."""
    await _need(deps, r, "drafts").unschedule(r.ctx, r.id())
    return reply()


async def _words(service, ctx, draft_id) -> dict:
    """A draft's last words. Nothing where they are gone or not this member's to read."""
    if draft_id is not None:
        try:
            last = (await service.versions(ctx, draft_id))[-1]
        except (ConfigError, NotPermitted, IndexError):
            pass
        else:
            return {"text": last.text, "language": last.language}
    return {"text": "", "language": None}


def _publication_tag(found) -> str:
    return f'"{found.state.value}"'


async def _publication_version(deps, r) -> str:
    return _publication_tag(await _need(deps, r, "drafts").publication(r.ctx, r.id()))


async def _shown(service, ctx, found) -> dict:
    return {
        "id": found.id, "account_id": found.account_id, "action": found.action,
        "state": found.state, "created_at": found.created_at, "draft_id": found.draft_id,
        **await _words(service, ctx, found.draft_id),
    }


@route("GET", "publications")
async def publications(deps, r):
    """Public posts and replies, newest first, with their words."""
    service = _need(deps, r, "drafts")
    page = await service.publications(
        r.ctx, common.given(r, "account_id"), r.page(), states=desk._states(r, PublicationState))
    items = [await _shown(service, r.ctx, each) for each in page.items if each.action in _PUBLIC]
    return reply({"items": items, "next_cursor": page.next_cursor})


@route("GET", "publications/{id}")
async def publication(deps, r):
    service = _need(deps, r, "drafts")
    found = await service.publication(r.ctx, r.id())
    if found.action not in _PUBLIC:
        raise ApiError(404, "not_found")
    return reply(
        await _shown(service, r.ctx, found), headers=[("etag", _publication_tag(found))])


@route("POST", "publications/{id}/delete-on-x", version=_publication_version)
async def delete_publication(deps, r):
    """Delete it on the network. ``waits``: a person must approve it first."""
    result = await _need(deps, r, "flows").delete_post(r.ctx, r.id())
    if isinstance(result, DeletionPending):
        return reply({"outcome": "waits", "approval_request_id": result.request_id})
    return reply({"outcome": result.outcome, "detail": result.detail})


@route("GET", "schedules/calendar")
async def calendar(deps, r):
    """What waits to go out for one account, with the time chosen for it."""
    service, flows = _need(deps, r, "drafts", "flows")
    account_id = common.given(r, "account_id")
    found = await service.list(
        r.ctx, account_id, r.page(),
        states=frozenset({DraftState.SUBMITTED, DraftState.APPROVED}))
    mine = [each for each in found.items if each.action in _PUBLIC]
    zone, times = await flows.send_times(r.ctx, account_id, tuple(each.id for each in mine))
    items = [{
        "draft_id": each.id, "action": each.action, "state": each.state,
        "send_at": times.get(each.id), "current_version": each.current_version,
        **await _words(service, r.ctx, each.id),
    } for each in mine]
    return reply({"items": items, "next_cursor": found.next_cursor, "timezone": zone})
