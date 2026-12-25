"""One exchange as staff see it: what came in, what went out, what was taken away."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.modules.conversations.ports import ThreadMessage

#: The most messages of one exchange read at once.
MOST = 200


def gone(row) -> str:
    """Why an interaction has no words, or "" when it has them.

    Empty words are never shown as empty: what a deletion, an erasure, a
    consent or a retention limit took is named.
    """
    if row["deleted_on_network_at"] is not None:
        return "deleted_on_network"
    if row["text"]:
        return ""
    if row["source_erased_at"] is not None:
        return "erased"
    expires = row["text_expires_at"]
    if expires is not None and expires <= datetime.now(timezone.utc):
        return "expired"
    return "removed"


def position(cursor: str) -> tuple[datetime, str]:
    """A page cursor ``time|id``."""
    at, _, found = cursor.partition("|")
    return datetime.fromisoformat(at), found


async def inbound(session, ctx: Context, ids: list) -> list[ThreadMessage]:
    """These interactions as messages, after private words past their time are cleared."""
    if not ids:
        return []
    await session.execute(
        "select kazsocial_read_interaction_text(%s, found) from unnest(%s::uuid[]) as found",
        (ctx.tenant_id, ids),
    )
    rows = await session.fetch_all(
        "select id, external_id, visibility, text, occurred_at, text_expires_at, "
        "deleted_on_network_at, source_erased_at from conv_interactions "
        "where tenant_id = %s and id = any(%s)",
        (ctx.tenant_id, ids),
    )
    out = []
    for row in rows:
        why = gone(row)
        out.append(ThreadMessage(
            row["id"], row["external_id"], True, "" if why else row["text"],
            row["occurred_at"], why,
        ))
    return out


async def outbound(
    session, ctx: Context, conversation_id, ids: list, before: tuple | None = None,
    limit: int = MOST,
) -> list[ThreadMessage]:
    """What the organisation published in the conversation or in reply to *ids*."""
    cut = "" if before is None else "and (coalesce(p.published_at, p.created_at), p.id) < (%s, %s) "
    rows = await session.fetch_all(
        "select p.id, p.external_id, p.state, "
        "coalesce(p.published_at, p.created_at) as at, v.text, d.source_erased_at "
        "from conv_publications p "
        "join conv_drafts d on d.tenant_id = p.tenant_id and d.id = p.draft_id "
        "join conv_draft_versions v on v.tenant_id = d.tenant_id and v.draft_id = d.id "
        "and v.number = d.current_version "
        "where p.tenant_id = %s and p.state in ('published', 'deleted') "
        "and (d.conversation_id = %s or d.in_reply_to_id = any(%s::uuid[])) " + cut
        + "order by at desc, p.id desc limit %s",
        (ctx.tenant_id, conversation_id, ids, *(before or ()), limit),
    )
    out = []
    for row in rows:
        if row["state"] == "deleted":
            why = "deleted_on_network"
        elif row["text"]:
            why = ""
        else:
            why = "erased" if row["source_erased_at"] is not None else "removed"
        out.append(ThreadMessage(
            row["id"], row["external_id"] or "", False, "" if why else row["text"],
            row["at"], why,
        ))
    return out
