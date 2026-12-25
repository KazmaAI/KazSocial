"""Handlers of the staff's desk: the shared inbox, mentions, private conversations
and drafts. The services check the member's right on each account themselves."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.api import common
from kazsocial.api.handlers import _need, route
from kazsocial.api.http import ApiError, reply
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.conversations.ports import (
    Draft, DraftId, DraftState, DraftVersion, InboxFilter, InboxStatus,
)


def _item_tag(item) -> str:
    """An item's version is the time of its last change."""
    return f'"{item.updated_at.isoformat()}"'


def _seen(r) -> datetime:
    """The time of the last change the member read, from ``If-Match``."""
    try:
        return datetime.fromisoformat(r.headers["if-match"].strip('"'))
    except ValueError:
        raise ApiError(412, "version") from None


def _item(item):
    return reply(item, headers=[("etag", _item_tag(item))])


def _moment(r, name: str) -> datetime:
    try:
        found = datetime.fromisoformat(r.text(name, 40))
    except ValueError:
        raise ApiError(400, f"field.{name}") from None
    if found.tzinfo is None:
        raise ApiError(400, f"field.{name}")
    return found


async def _workspace(deps, r):
    """The one named, or the organisation's only one."""
    wanted = common.given(r, "workspace_id", required=False)
    if wanted is not None:
        return wanted
    found = await _need(deps, r, "org").list_workspaces(r.ctx, PageRequest(limit=2))
    if len(found.items) != 1:
        raise ApiError(400, "field.workspace_id")
    return found.items[0].id


def _states(r, kind: type) -> frozenset:
    return frozenset(
        common.chosen(kind, name, "state")
        for name in r.query.get("state", "").split(",") if name)


def _filter(r) -> InboxFilter:
    if r.query.get("private", "") not in ("true", "false", ""):
        raise ApiError(400, "field.private")
    account = common.given(r, "account_id", required=False)
    mine = r.query.get("mine") == "true"
    return InboxFilter(
        account_ids=(account,) if account else (), statuses=_states(r, InboxStatus),
        assignee=r.ctx.actor.id if mine else None, label=r.query.get("label") or None,
        private={"true": True, "false": False, "": None}[r.query.get("private", "")])


# --- the inbox ---------------------------------------------------------------


@route("GET", "inbox")
async def inbox(deps, r):
    service = _need(deps, r, "inbox")
    workspace = await _workspace(deps, r)
    return reply(await service.items(r.ctx, workspace, _filter(r), r.page()))


@route("GET", "inbox/{id}")
async def inbox_entry(deps, r):
    """The item, its exchange and what was drafted about it."""
    entry = await _need(deps, r, "inbox").item(r.ctx, r.id())
    return reply(entry, headers=[("etag", _item_tag(entry.item))])


@route("PATCH", "inbox/{id}", seen=True)
async def change_item(deps, r):
    """``status``: open, handled, ignored, or escalated with a ``reason``."""
    service = _need(deps, r, "inbox")
    status = common.chosen(InboxStatus, r.text("status", 20), "status")
    if status is InboxStatus.ESCALATED:
        return _item(await service.escalate(r.ctx, r.id(), r.text("reason", 500), _seen(r)))
    return _item(await service.set_status(r.ctx, r.id(), status, _seen(r)))


@route("POST", "inbox/{id}/assign", seen=True)
async def assign_item(deps, r):
    """``member_id`` null gives it back to the team."""
    service = _need(deps, r, "inbox")
    if "member_id" not in r.json():
        raise ApiError(400, "field.member_id")
    member = r.uuid_field("member_id", required=False)
    return _item(await service.assign(r.ctx, r.id(), member, _seen(r)))


@route("POST", "inbox/{id}/snooze", seen=True)
async def snooze_item(deps, r):
    service = _need(deps, r, "inbox")
    return _item(await service.snooze(r.ctx, r.id(), _moment(r, "until"), _seen(r)))


@route("POST", "inbox/{id}/close", seen=True)
async def close_item(deps, r):
    service = _need(deps, r, "inbox")
    return _item(await service.set_status(r.ctx, r.id(), InboxStatus.HANDLED, _seen(r)))


@route("PUT", "inbox/{id}/labels", seen=True)
async def label_item(deps, r):
    service = _need(deps, r, "inbox")
    labels = r.json().get("labels")
    if not isinstance(labels, list) or not all(isinstance(x, str) and len(x) <= 100 for x in labels):
        raise ApiError(400, "field.labels")
    return _item(await service.label(r.ctx, r.id(), tuple(labels), _seen(r)))


# --- mentions: ``{id}`` is the message itself --------------------------------


@route("GET", "mentions/{id}")
async def mention(deps, r):
    """The words a draft answers; gone words say why."""
    return reply(await _need(deps, r, "inbox").message(r.ctx, r.id()))


@route("POST", "mentions/{id}/dismiss", seen=True)
async def dismiss(deps, r):
    return _item(await _need(deps, r, "inbox").dismiss(r.ctx, r.id(), _seen(r)))


@route("POST", "mentions/{id}/reply")
async def draft_answer(deps, r):
    """A draft only: nothing is sent."""
    service = _need(deps, r, "inbox")
    found = await service.draft_reply(
        r.ctx, r.id(), text=r.text("text", 25000, required=False),
        language=r.text("language", 10, required=False) or "und")
    return reply({"draft_id": found}, 201)


@route("POST", "mentions/{id}/reply-now")
async def reply_now(deps, r):
    """The flow's reply, past the governor and approvals. An unknown outcome is not retried."""
    service = _need(deps, r, "flows")
    return reply(await service.reply_now(r.ctx, r.id(), r.uuid_field("draft_id")))


# --- private conversations ---------------------------------------------------


@route("GET", "dm-conversations")
async def conversations(deps, r):
    service = _need(deps, r, "threads")
    return reply(await service.list(r.ctx, common.given(r, "account_id"), r.page()))


@route("GET", "dm-conversations/{id}")
async def conversation(deps, r):
    return reply(await _need(deps, r, "threads").get(r.ctx, r.id()))


@route("GET", "dm-conversations/{conversation_id}/events")
async def conversation_messages(deps, r):
    """Opening the newest page marks the conversation read."""
    service = _need(deps, r, "threads")
    found, page = r.id("conversation_id"), r.page()
    messages = await service.read(r.ctx, found, page)
    if not page.cursor:
        await service.mark_read(r.ctx, found)
    return reply(messages)


@route("POST", "dm-conversations/{id}/close")
async def archive_conversation(deps, r):
    await _need(deps, r, "threads").archive(r.ctx, r.id())
    return reply()


@route("POST", "dm-conversations/{id}/go-on")
async def let_go_on(deps, r):
    """A person lets one conversation, public or private, pass the bound of answers again."""
    await _need(deps, r, "threads").allow_turns(r.ctx, r.id())
    return reply()


# --- drafts ------------------------------------------------------------------


@route("GET", "drafts")
async def drafts(deps, r):
    service = _need(deps, r, "drafts")
    return reply(await service.list(
        r.ctx, common.given(r, "account_id"), r.page(), states=_states(r, DraftState)))


@route("POST", "drafts")
async def add_draft(deps, r):
    """An answer to a message or a private conversation, or a new post of an account."""
    text = r.text("text", 25000, required=False)
    language = r.text("language", 10, required=False) or "und"
    interaction = r.uuid_field("interaction_id", required=False)
    conversation_id = r.uuid_field("conversation_id", required=False)
    if interaction is not None:
        found = await _need(deps, r, "inbox").draft_reply(
            r.ctx, interaction, text=text, language=language)
    elif conversation_id is not None:
        found = await _need(deps, r, "threads").draft_reply(
            r.ctx, conversation_id, text=text, language=language)
    else:
        service, now = _need(deps, r, "drafts"), datetime.now(timezone.utc)
        draft = Draft(
            id=DraftId(new_id()), account_id=r.uuid_field("account_id"),
            action=r.text("action", 100), state=DraftState.DRAFTING, created_at=now)
        first = DraftVersion(
            id=new_id(), draft_id=draft.id, number=1, text=text, language=language,
            written_at=now)
        found = (await service.create(r.ctx, draft, first)).id
    return reply({"id": found}, 201)


@route("POST", "drafts/{id}/submit")
async def submit_draft(deps, r):
    """Ask for approval. Asking again for the same words gives the request that waits."""
    service = _need(deps, r, "drafts")
    return reply({"approval_request_id": await service.submit(r.ctx, r.id())})


@route("DELETE", "drafts/{id}")
async def delete_draft(deps, r):
    await _need(deps, r, "drafts").delete(r.ctx, r.id())
    return reply()


@route("GET", "drafts/{draft_id}/versions")
async def draft_versions(deps, r):
    found = await _need(deps, r, "drafts").versions(r.ctx, r.id("draft_id"))
    return common.paged(r, found)


@route("GET", "drafts/{draft_id}/versions/{id}")
async def draft_version(deps, r):
    found = await _need(deps, r, "drafts").versions(r.ctx, r.id("draft_id"))
    return reply(common.one(found, r.id()))


# Its routes are declared with the rest; registered from here.
from kazsocial.api import additions  # noqa: E402,F401
