"""Rows the module check puts in this module's tables and stand-in database."""

from __future__ import annotations

from datetime import datetime, timezone

_AT = datetime.fromtimestamp(1700000000, timezone.utc)
_REF = "00000000-0000-7000-8000-0000000000aa"

ROWS = {
    "youtube_tokens": {"refresh_ref": _REF, "purge": False},
    "youtube_comments": {
        "external_id": "in_reply_to_external_id-harbour", "version": _AT, "checked_at": _AT,
    },
    "youtube_sends": {"external_id": "in_reply_to_external_id-harbour", "digest": _REF},
    "youtube_oauth": {
        "workspace_id": _REF, "redirect_ref": _REF,
        "expires_at": datetime(2030, 1, 1, tzinfo=timezone.utc),
    },
}
