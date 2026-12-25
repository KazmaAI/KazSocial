"""What the handlers of several screens share: versions, pages and finding one record."""

from __future__ import annotations

import hashlib
from uuid import UUID

from kazsocial.api.http import ApiError, Request, reply


def tag(record: object) -> str:
    """The version of a record that has no number: a digest of what is shown of it."""
    return f'"{hashlib.sha256(reply(record).body).hexdigest()[:32]}"'


def shown(record: object):
    """One record with its version, for a later ``If-Match``."""
    return reply(record, headers=[("etag", tag(record))])


def dated(record: object, when):
    """One record with the time of its last change as its version."""
    return reply(record, headers=[("etag", f'"{when.isoformat()}"')])


def paged(r: Request, items):
    """One page of a list the store gives whole; the cursor is the next position."""
    page = r.page()
    try:
        start = max(0, int(page.cursor or 0))
    except ValueError:
        raise ApiError(400, "field.cursor") from None
    end = start + page.limit
    cursor = str(end) if end < len(items) else None
    return reply({"items": list(items[start:end]), "next_cursor": cursor})


def one(items, record_id: UUID):
    found = next((item for item in items if item.id == record_id), None)
    if found is None:
        raise ApiError(404, "not_found")
    return found


def given(r: Request, name: str, *, required: bool = True):
    """A UUID from the query."""
    value = r.query.get(name, "")
    if not value and not required:
        return None
    try:
        return UUID(value)
    except ValueError:
        raise ApiError(400, f"field.{name}") from None


def chosen(kind: type, value: object, name: str):
    """An enum from text."""
    try:
        return kind(value)
    except ValueError:
        raise ApiError(400, f"field.{name}") from None
