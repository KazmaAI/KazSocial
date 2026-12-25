"""The conversation rows the Personal path reads and writes.

The adapter class stays the option. These functions are the statements.
A method the path does not call stays on the class and raises NotWired.
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
import json
import logging
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from uuid import UUID

from kazsocial.kernel.errors import ConfigError, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.paging import PageOf
from kazsocial.kernel.registry import RegistryKind, require
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.kinds import require_stored_action
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    Conversation,
    ConversationId,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    EventEffect,
    is_opt_out_request,
    names_handle,
    without_leading_mentions,
    IntakeBatch,
    IntakeClaim,
    IntakeCursor,
    IntakeReceive,
    IntakeWorkStatus,
    Interaction,
    InteractionId,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    PlatformEvent,
    Publication,
    PublicationId,
    PublicationState,
    NO_REPLY_TOKEN,
    REPLY_TOKEN_MAX_AGE,
    ReplyToken,
    ReplyTokenState,
    ReplyWindow,
    SealedReplyToken,
    ThreadStatus,
    Visibility,
)
from kazsocial.modules.effects.ports import EffectStatus


def _db(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _missing(what: str) -> ConfigError:
    return ConfigError(f"The {what} is not stored. غير مخزن: {what}.")


logger = logging.getLogger(__name__)

#: The most attempts one intake work row gets before it stays failed.
_INTAKE_MAX_ATTEMPTS = 8
_INTAKE_RETRY_MAX_S = 3600.0


def _intake_retry_delay(attempts: int) -> float:
    """1, 2, 4, ... seconds for the first, second, third failed attempt, up to an hour."""
    return min(2.0 ** max(attempts - 1, 0), _INTAKE_RETRY_MAX_S)


# What the network reports is outside text, and one value Postgres cannot store
# would fail its whole batch at every fetch, so the account would never move on.
# NUL is removed from every received string. An item with a value that still
# cannot be kept is recorded without its text, its work failed, and the rest of
# the batch and the cursor go on.

#: The longest message kept, in characters.
_TEXT_MAX = 200_000
#: The longest identifier or name kept, in UTF-8 bytes: an indexed value has a limit.
_NAME_MAX_BYTES = 1024
_EARLIEST = datetime(1900, 1, 1, tzinfo=timezone.utc)
_LATEST = datetime(9999, 1, 1, tzinfo=timezone.utc)


def _clean(value: str) -> str:
    """*value* without NUL, a lone surrogate replaced."""
    return value.replace("\x00", "").encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _identifier(value: object) -> tuple[str, bool]:
    """The identifier to store, and whether it is not the one reported.

    One that is too long, has a lone surrogate, is nothing but NUL or is not
    text is stored as its digest, so the same report is still the same row.
    This is the one form an id is stored and compared in; the database's
    ``kazsocial_platform_id`` (0049) gives the same for one that is too long.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if isinstance(value, str):
        kept = value.replace("\x00", "")
        try:
            encoded = kept.encode("utf-8")
            if len(encoded) <= _NAME_MAX_BYTES:
                if kept or not value:
                    return kept, False
            else:
                return f"unreadable:{hashlib.sha256(encoded).hexdigest()}", True
        except UnicodeEncodeError:
            pass
    digest = hashlib.sha256(repr(value).encode("utf-8", "surrogatepass")).hexdigest()
    return f"unreadable:{digest}", True


def _label(value: object) -> str:
    """A handle or a name: cleaned and cut to length."""
    if not isinstance(value, str):
        return ""
    return _clean(value).encode("utf-8")[:_NAME_MAX_BYTES].decode("utf-8", "ignore")


def _language(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return _clean(value)[:64] or None


def _time(value: object) -> datetime | None:
    """A storable time, one without a zone read as UTC, or None."""
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value if _EARLIEST <= value <= _LATEST else None


def _message(value: object) -> tuple[str, bool]:
    """The text to store, and whether it had to be dropped."""
    if value is None:
        return "", False
    if not isinstance(value, str) or len(value) > _TEXT_MAX:
        return "", True
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return "", True
    return value.replace("\x00", ""), False


def _clean_person(person: NetworkPerson) -> tuple[NetworkPerson, bool]:
    external, bad = _identifier(person.external_user_id)
    now = datetime.now(timezone.utc)
    followers = person.followers
    if not isinstance(followers, int) or not 0 <= followers < 2**31:
        followers = None
    return replace(
        person, external_user_id=external, handle=_label(person.handle),
        display_name=_label(person.display_name), language=_language(person.language),
        followers=followers, first_seen=_time(person.first_seen) or now,
        last_seen=_time(person.last_seen) or now,
    ), bad


def _clean_conversation(conversation: Conversation) -> tuple[Conversation, bool]:
    external, bad = _identifier(conversation.external_id)
    now = datetime.now(timezone.utc)
    ends = conversation.reply_window_ends_at
    return replace(
        conversation, external_id=external,
        started_at=_time(conversation.started_at) or now,
        last_activity_at=_time(conversation.last_activity_at) or now,
        # A window end that cannot be read is no reported end.
        reply_window_ends_at=None if ends is None else _time(ends),
    ), bad


def _clean_interaction(item: Interaction) -> tuple[Interaction, bool]:
    external, bad_id = _identifier(item.external_id)
    reply_to, bad_reply = item.in_reply_to_external_id, False
    if reply_to is not None:
        reply_to, bad_reply = _identifier(reply_to)
    occurred = _time(item.occurred_at)
    text, bad_text = _message(item.text)
    bad = bad_id or bad_reply or bad_text or occurred is None
    expires = item.text_expires_at
    return replace(
        item, external_id=external, in_reply_to_external_id=reply_to,
        occurred_at=occurred or item.received_at, language=_language(item.language),
        text="" if bad else text,
        text_expires_at=None if expires is None else _time(expires),
        edited_at=None if item.edited_at is None else _time(item.edited_at),
    ), bad


def _account(row: dict) -> ConnectedAccount:
    return ConnectedAccount(
        id=ConnectedAccountId(row["id"]),
        workspace_id=row["workspace_id"],
        network=NetworkId(str(row["network"])),
        external_id=str(row["external_id"]),
        handle=str(row["handle"]),
        status=AccountStatus(str(row["status"])),
        connected_at=row["connected_at"],
        display_name=str(row["display_name"] or ""),
        reply_window=ReplyWindow(str(row["reply_window"])),
        webhook_secret_ref=row["webhook_secret_ref"],
        webhook_challenge_ref=row["webhook_challenge_ref"],
        address_shared=bool(row["webhook_shared"]),
        first_connection_id=row["first_connection_id"],
        # A withdrawal note stops the account from the moment it is written,
        # before the row itself is closed.
        closed=row["withdrawn_at"] is not None or bool(row.get("noted")),
    )


async def accounts(adapter, ctx, workspace_id, network, viewer) -> tuple[ConnectedAccount, ...]:
    async def work(session):
        return await session.fetch_all(
            "select * from conv_accounts where tenant_id = %s "
            "and (cast(%s as uuid) is null or workspace_id = cast(%s as uuid)) "
            "and (cast(%s as text) is null or network = %s) "
            "and (cast(%s as uuid) is null or kazsocial_member_may("
            "tenant_id, cast(%s as uuid), 'network_account.view', workspace_id)) "
            "order by connected_at, id",
            (ctx.tenant_id, workspace_id, workspace_id,
             None if network is None else str(network), None if network is None else str(network),
             viewer, viewer),
        )

    return tuple(_account(row) for row in await adapter._database().transaction(ctx, work))


def _person(row: dict) -> NetworkPerson:
    tags = row["tags"] or ()
    return NetworkPerson(
        id=NetworkPersonId(row["id"]),
        account_id=ConnectedAccountId(row["account_id"]),
        network=NetworkId(str(row["network"])),
        external_user_id=str(row["external_user_id"]),
        handle=str(row["handle"]),
        first_seen=row["first_seen"],
        last_seen=row["last_seen"],
        display_name=str(row["display_name"] or ""),
        language=row["language"],
        verified=bool(row["verified"]),
        suspected_bot=bool(row["suspected_bot"]),
        followers=row["followers"],
        tags=tuple(tags),
        restricted=bool(row["restricted"]),
        subject_key_hash=row["subject_key_hash"],
        deleted_on_network_at=row["deleted_on_network_at"],
        blocked_us=bool(row["blocked_us"]),
    )


def _interaction(row: dict) -> Interaction:
    return Interaction(
        id=InteractionId(row["id"]),
        account_id=ConnectedAccountId(row["account_id"]),
        network=NetworkId(str(row["network"])),
        kind=str(row["kind"]),
        external_id=str(row["external_id"]),
        visibility=Visibility(str(row["visibility"])),
        occurred_at=row["occurred_at"],
        received_at=row["received_at"],
        person_id=NetworkPersonId(row["person_id"]) if row["person_id"] else None,
        conversation_id=row["conversation_id"],
        text=str(row["text"] or ""),
        consent_record_id=row["consent_record_id"],
        text_expires_at=row["text_expires_at"],
        language=row["language"],
        in_reply_to_external_id=row["in_reply_to_external_id"],
        deleted_on_network_at=row["deleted_on_network_at"],
        edited_at=row["edited_at"], revision=int(row["revision"]),
        unreadable=bool(row["unreadable"]), has_attachment=bool(row.get("has_attachment")),
    )


def _draft(row: dict) -> Draft:
    return Draft(
        id=DraftId(row["id"]),
        account_id=ConnectedAccountId(row["account_id"]),
        action=str(row["action"]),
        state=DraftState(str(row["state"])),
        created_at=row["created_at"],
        current_version=int(row["current_version"]),
        in_reply_to=InteractionId(row["in_reply_to_id"]) if row["in_reply_to_id"] else None,
        conversation_id=row["conversation_id"],
        created_by=row["created_by"],
    )


def _version(row: dict) -> DraftVersion:
    extras = row["extras"] if isinstance(row["extras"], dict) else {}
    return DraftVersion(
        id=row["id"],
        draft_id=DraftId(row["draft_id"]),
        number=int(row["number"]),
        text=str(row["text"]),
        language=str(row["language"]),
        written_at=row["written_at"],
        written_by=row["written_by"],
        by_agent=bool(row["by_agent"]),
        extras=extras,
        note=str(row["note"] or ""),
        source_revision=row["source_revision"],
        needs_person=bool(row["needs_person"]),
        person_reason=str(row["person_reason"] or ""),
    )


def _publication(row: dict) -> Publication:
    return Publication(
        id=PublicationId(row["id"]),
        account_id=ConnectedAccountId(row["account_id"]),
        action=str(row["action"]),
        state=PublicationState(str(row["state"])),
        created_at=row["created_at"],
        draft_id=DraftId(row["draft_id"]) if row["draft_id"] else None,
        external_id=row["external_id"],
        effect_id=row["effect_id"],
        permit_id=row["permit_id"],
        published_at=row["published_at"],
        detail=str(row["detail"] or ""),
    )


_CLOSED = (
    "The consent of this account was withdrawn. It is closed for good: connect it again. "
    "سُحبت موافقة هذا الحساب وأُغلق نهائيا. اربطه من جديد."
)


async def save_account(adapter, ctx, account: ConnectedAccount) -> ConnectedAccountId:
    async def work(session):
        # First of all (0049): one connection of a platform account is made,
        # closed or renewed at a time.
        await session.execute(
            "select kazsocial_hold_platform(%s, %s, %s)",
            (ctx.tenant_id, str(account.network), account.external_id),
        )
        # A withdrawal still noted on the open row is applied before it is used.
        noted = await session.fetch_value(
            "select id from conv_accounts where tenant_id = %s and network = %s "
            "and external_id = %s and withdrawn_at is null "
            "and kazsocial_platform_noted(tenant_id, id, null)",
            (ctx.tenant_id, str(account.network), account.external_id),
        )
        if noted is not None:
            await _apply_withdrawn(session, ctx, noted)
        # A copy of a closed row saves nothing: not over it, and not over the
        # row that connected the platform account again. Returned, not raised:
        # raising here would roll back the closing just applied.
        if await session.fetch_value(
            "select withdrawn_at from conv_accounts where tenant_id = %s and id = %s "
            "for no key update",
            (ctx.tenant_id, account.id),
        ) is not None:
            return None
        row = await session.fetch_one(
            "insert into conv_accounts (id, tenant_id, workspace_id, network, reply_window, "
            "external_id, handle, display_name, status, connected_at, webhook_secret_ref, "
            "webhook_challenge_ref) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, network, external_id) where withdrawn_at is null "
            "do update set "
            # A copy read earlier renames nothing, and a timed window is never
            # taken back.
            "handle = case when excluded.connected_at >= conv_accounts.connected_at "
            "then excluded.handle else conv_accounts.handle end, "
            "display_name = case when excluded.connected_at >= conv_accounts.connected_at "
            "then excluded.display_name else conv_accounts.display_name end, "
            "reply_window = case when conv_accounts.reply_window = 'timed' "
            "or excluded.connected_at < conv_accounts.connected_at "
            # Nor is an unknown one loosened by a copy of the same connection time.
            "or (excluded.connected_at = conv_accounts.connected_at "
            "and conv_accounts.reply_window = 'unknown' and excluded.reply_window = 'none') "
            "then conv_accounts.reply_window else excluded.reply_window end, "
            # A copy read earlier changes no status, and one of the same
            # connection time cannot connect the account again.
            "status = case when excluded.connected_at < conv_accounts.connected_at "
            "or (excluded.status = 'connected' and conv_accounts.status <> 'connected' "
            "and excluded.connected_at = conv_accounts.connected_at) "
            "then conv_accounts.status else excluded.status end, "
            "webhook_secret_ref = case when conv_accounts.webhook_secret_ref is null "
            "or excluded.connected_at > conv_accounts.connected_at "
            "then coalesce(excluded.webhook_secret_ref, conv_accounts.webhook_secret_ref) "
            "else conv_accounts.webhook_secret_ref end, "
            "webhook_challenge_ref = case when conv_accounts.webhook_challenge_ref is null "
            "or excluded.connected_at > conv_accounts.connected_at "
            "then coalesce(excluded.webhook_challenge_ref, conv_accounts.webhook_challenge_ref) "
            "else conv_accounts.webhook_challenge_ref end, "
            "connected_at = greatest(conv_accounts.connected_at, excluded.connected_at) "
            "returning id",
            (
                account.id, ctx.tenant_id, account.workspace_id, str(account.network),
                account.reply_window.value, account.external_id, account.handle,
                account.display_name, account.status.value, account.connected_at,
                account.webhook_secret_ref, account.webhook_challenge_ref,
            ),
        )
        return ConnectedAccountId(row["id"])

    saved = await _db(adapter).transaction(ctx, work)
    if saved is None:
        raise PolicyRefused(_CLOSED, policy_id="conversations.account.closed")
    return saved


_SIGN_IN_REFUSED = (
    "The platform refused the sign-in of this account. "
    "Sign in again: its messages and replies wait.",
    "رفضت المنصة تسجيل دخول هذا الحساب. سجّل الدخول من جديد: رسائله وردوده تنتظر.",
)
_CONSENT_WITHDRAWN = (
    "The owner withdrew consent. The account is disconnected and what its "
    "people wrote is erased.",
    "سحب المالك موافقته. فُصل الحساب ويُمحى ما كتبه أصحابه.",
)


async def require_sign_in(
    adapter, ctx, account_id, connected_at: datetime, *, withdrawn: bool = False,
) -> bool:
    if not withdrawn:
        async def work(session):
            # Only the sign-in that was refused: a later one stands.
            row = await session.fetch_one(
                "update conv_accounts set status = 'needs_reauth' "
                "where tenant_id = %s and id = %s and status = 'connected' "
                "and connected_at <= %s returning id",
                (ctx.tenant_id, account_id, connected_at),
            )
            if row is None:
                return False
            await _status_event(
                session, ctx, account_id, AccountStatus.NEEDS_REAUTH, _SIGN_IN_REFUSED)
            return True

        return await _db(adapter).transaction(ctx, work)

    await note_platform_said(adapter, ctx, account_id)

    async def close(session):
        return await _apply_withdrawn(session, ctx, account_id)

    changed = await _db(adapter).transaction(ctx, close)
    # Also when this call changed nothing: the one that closed it may have
    # stopped before it erased.
    try:
        await _finish_erasing(adapter, ctx, account_id)
    except Exception as exc:  # recorded: the scheduled run finishes it
        logger.warning("An account is not erased yet: %s", type(exc).__name__)
    return changed


#: A note is tried this many times before the send it came from is left unfinished.
_NOTE_TRIES = 3
_NOTE_PAUSE_S = 0.2


async def note_platform_said(adapter, ctx, account_id, interaction_id=None) -> None:
    """The permanent note (0049): consent withdrawn, or one message gone.

    Alone in its own short transaction. Idempotent, ids only. It names no row
    that is not stored, and raises when it could not be written.
    """
    async def work(session):
        if interaction_id is None:
            await session.execute(
                "insert into conv_platform_notes (tenant_id, account_id, said) "
                "select tenant_id, id, 'withdrawn' from conv_accounts "
                "where tenant_id = %s and id = %s on conflict do nothing",
                (ctx.tenant_id, account_id),
            )
        else:
            await session.execute(
                "insert into conv_platform_notes (tenant_id, account_id, interaction_id, said) "
                "select tenant_id, account_id, id, 'gone' from conv_interactions "
                "where tenant_id = %s and account_id = %s and id = %s on conflict do nothing",
                (ctx.tenant_id, account_id, interaction_id),
            )

    for left in reversed(range(_NOTE_TRIES)):
        try:
            return await _db(adapter).transaction(ctx, work)
        except Exception:
            if not left:
                raise
            await asyncio.sleep(_NOTE_PAUSE_S)


async def _applied_note(session, ctx, account_id, interaction_id) -> None:
    """In the transaction that had the effect. Nothing else sets it."""
    await session.execute(
        "update conv_platform_notes set applied_at = now() where tenant_id = %s "
        "and account_id = %s and interaction_id is not distinct from %s::uuid "
        "and applied_at is null",
        (ctx.tenant_id, account_id, interaction_id),
    )


async def _apply_withdrawn(session, ctx, account_id) -> bool:
    await _hold_platform(session, ctx, account_id)
    await _lock_account(session, ctx, account_id)
    changed = await _close(session, ctx, account_id)
    await _applied_note(session, ctx, account_id, None)
    return changed


async def apply_platform_notes(adapter, ctx, account_id=None) -> int:
    """Apply what is noted and open, the longest untried first. It never raises.

    Each in its own transaction with its own time, so one never starves the
    rest. What fails stays open for the next run. How many were applied.
    """
    async def work(session):
        return await session.fetch_all(
            "select id, account_id, interaction_id, said_at from conv_platform_notes "
            "where tenant_id = %s and applied_at is null "
            "and (%s::uuid is null or account_id = %s) order by updated_at, id limit 100",
            (ctx.tenant_id, account_id, account_id),
        )

    async def apply(note) -> None:
        async def tried(session):
            await session.execute(
                "update conv_platform_notes set said = said where tenant_id = %s and id = %s",
                (ctx.tenant_id, note["id"]),
            )

        async def effect(session):
            account, interaction = note["account_id"], note["interaction_id"]
            if interaction is None:
                await _apply_withdrawn(session, ctx, account)
                return
            await _lock_account(session, ctx, account, "share")
            external = await session.fetch_value(
                "select external_id from conv_interactions where tenant_id = %s and id = %s",
                (ctx.tenant_id, interaction),
            )
            if external is not None:
                await _hold_ids(session, ctx, account, (external,), deleted=(external,))
                await _tombstone(session, ctx, account, external, note["said_at"])
            await _applied_note(session, ctx, account, interaction)

        await _db(adapter).transaction(ctx, tried)
        await _db(adapter).transaction(ctx, effect)

    done = 0
    try:
        open_notes = await _db(adapter).transaction(ctx, work)
    except Exception as exc:
        logger.warning("The platform's notes were not read: %s", type(exc).__name__)
        return done
    for note in open_notes:
        try:
            await asyncio.wait_for(apply(note), _ERASE_ITEM_S)
            done += 1
        except Exception as exc:  # it stays open
            logger.warning("A platform's note is not applied yet: %s", type(exc).__name__)
    return done


async def _hold_platform(session, ctx, account_id) -> None:
    """The platform account's lock, taken before the account row to close it."""
    await session.execute(
        "select kazsocial_hold_platform_of(%s, %s)", (ctx.tenant_id, account_id))


async def _status_event(session, ctx, account_id, status, said) -> None:
    await session.execute(
        "select kazsocial_append_event(%s, %s, %s, %s, %s, %s::jsonb)",
        (
            ctx.tenant_id, new_id(), "conversations.account_status_changed",
            "connected_account", str(account_id),
            json.dumps({
                "account_id": str(account_id),
                "status": status.value,
                "reason_en": said[0],
                "reason_ar": said[1],
            }, ensure_ascii=False),
        ),
    )


async def _lock_account(session, ctx, account_id, mode: str = "no key update") -> None:
    """The account row, before any advisory lock or row (0049 states the order).

    To close or erase it, ``no key update``: one such writer at a time, after
    every intake. It lets a row that names the account be added meanwhile.
    """
    await session.execute(
        f"select 1 from conv_accounts where tenant_id = %s and id = %s for {mode}",
        (ctx.tenant_id, account_id),
    )


async def _close(session, ctx, account_id) -> bool:
    """Close this connection for good, in the caller's transaction. False when it was.

    Whatever its status is by now. The row never opens again (0049).
    """
    row = await session.fetch_one(
        "update conv_accounts set status = 'disconnected', "
        "withdrawn_at = clock_timestamp(), erase_due_at = clock_timestamp() "
        "where tenant_id = %s and id = %s and withdrawn_at is null returning id",
        (ctx.tenant_id, account_id),
    )
    if row is None:
        return False
    await _status_event(
        session, ctx, account_id, AccountStatus.DISCONNECTED, _CONSENT_WITHDRAWN)
    return True


#: People or messages looked up at a time. Each is erased in its own transaction.
_ERASE_BATCH = 100
#: The longest the erasing of one person or message may take.
_ERASE_ITEM_S = 5.0
#: The longest one account has of a scheduled run before the next has its turn.
_ERASE_TURN_S = 10.0


async def erase_account(adapter, ctx, account_id) -> int:
    async def work(session):
        await _lock_account(session, ctx, account_id)
        return await session.fetch_one(
            "update conv_accounts set erase_due_at = clock_timestamp() "
            "where tenant_id = %s and id = %s returning id",
            (ctx.tenant_id, account_id),
        )

    if await _db(adapter).transaction(ctx, work) is None:
        raise _missing("account")
    return await _finish_erasing(adapter, ctx, account_id)


async def erase_due(adapter, ctx) -> int:
    # What a platform said and is still open (0049): a closing is erased below.
    await apply_platform_notes(adapter, ctx)

    async def work(session):
        rows = await session.fetch_all(
            "select id from conv_accounts where tenant_id = %s and erase_due_at is not null "
            "order by updated_at, id",
            (ctx.tenant_id,),
        )
        return [row["id"] for row in rows]

    async def turn(account_id) -> int:
        async def touch(session):
            # Puts it behind the others for the next run, also after a restart.
            return await session.execute(
                "update conv_accounts set erase_due_at = erase_due_at "
                "where id in (select id from conv_accounts where tenant_id = %s "
                "and id = %s for no key update skip locked)",
                (ctx.tenant_id, account_id),
            )

        # One that another writer holds is not waited for, and keeps its turn.
        if not await _db(adapter).transaction(ctx, touch):
            return 0
        return await _finish_erasing(adapter, ctx, account_id, _ERASE_TURN_S)

    done, failed = 0, None
    for account_id in await _db(adapter).transaction(ctx, work):
        try:
            # The turn bounds itself; this is for a database that does not answer.
            done += await asyncio.wait_for(turn(account_id), 2 * _ERASE_TURN_S)
        except Exception as exc:  # one account never holds up the others
            failed = exc
    if failed is not None:
        raise failed
    return done


#: Who is still to be erased: stored by the cutoff and holding anything. One who
#: wrote after it keeps their new message, so their person is not deleted.
_PEOPLE_LEFT = (
    "select p.external_user_id as name from conv_people p "
    "where p.tenant_id = %(tenant)s and p.account_id = %(account)s "
    "and p.created_at <= %(due)s and p.external_user_id <> '' "
    "and (%(after)s::text is null or p.external_user_id > %(after)s) "
    "and (%(one)s::text is null or p.external_user_id = %(one)s) "
    "and not exists (select 1 from conv_interactions n where n.tenant_id = p.tenant_id "
    "and n.person_id = p.id and n.created_at > %(due)s) "
    # One already erased, with nothing since, is not erased again.
    "and (p.deleted_on_network_at is null or exists ("
    "select 1 from conv_interactions i where i.tenant_id = p.tenant_id "
    "and i.person_id = p.id and i.deleted_on_network_at is null)) and not exists ("
    "select 1 from conv_network_deletions d where d.tenant_id = p.tenant_id "
    "and d.account_id = p.account_id and d.external_id = p.external_user_id "
    "and d.subject = 'person' and d.kind = 'deleted' and d.network_at >= %(due)s) "
    "order by p.external_user_id limit %(limit)s"
)
#: Every message with no content tombstone, also one already marked deleted with
#: its person: a module's copy is cleared by the tombstone for its id.
_MESSAGES_LEFT = (
    "select i.external_id as name from conv_interactions i "
    "where i.tenant_id = %(tenant)s and i.account_id = %(account)s "
    "and i.created_at <= %(due)s "
    "and (%(after)s::text is null or i.external_id > %(after)s) "
    "and (%(one)s::text is null or i.external_id = %(one)s) "
    "and (i.deleted_on_network_at is null or not exists ("
    "select 1 from conv_network_deletions d where d.tenant_id = i.tenant_id "
    "and d.account_id = i.account_id and d.external_id = i.external_id "
    "and d.subject = 'content' and d.kind = 'deleted')) "
    "order by i.external_id limit %(limit)s"
)


async def _left(session, ctx, account_id, due, sql, after=None, one=None) -> list[str]:
    rows = await session.fetch_all(sql, {
        "tenant": ctx.tenant_id, "account": account_id, "due": due,
        "after": after, "one": one, "limit": _ERASE_BATCH,
    })
    return [str(row["name"]) for row in rows]


async def _erase_after(session, ctx, account_id, column: str, name: str | None) -> None:
    """Where the next turn goes on from. *column* is one of the two cursors."""
    await session.execute(
        f"update conv_accounts set {column} = %s where tenant_id = %s and id = %s",
        (name, ctx.tenant_id, account_id),
    )


async def _erase_due_at(session, ctx, account_id):
    return await session.fetch_value(
        "select erase_due_at from conv_accounts where tenant_id = %s and id = %s "
        "for no key update",
        (ctx.tenant_id, account_id),
    )


async def _erase_person_one(session, ctx, account_id, name: str) -> bool:
    """As a person the network reported deleted, so the row that keeps a request
    to stop, or a block, stays as it does then."""
    due = await _erase_due_at(session, ctx, account_id)
    if due is None:
        return False
    await _hold_ids(session, ctx, account_id, (), people=(name,))
    if not await _left(session, ctx, account_id, due, _PEOPLE_LEFT, one=name):
        return False
    await _delete_people(session, ctx, account_id, (PlatformEvent(
        effect=EventEffect.DELETES_PERSON, external_id="", occurred_at=due,
        external_user_id=_StoredId(name),
    ),))
    return True


async def _erase_message_one(session, ctx, account_id, external: str) -> bool:
    due = await _erase_due_at(session, ctx, account_id)
    if due is None:
        return False
    await _hold_ids(session, ctx, account_id, (external,), deleted=(external,))
    if not await _left(session, ctx, account_id, due, _MESSAGES_LEFT, one=external):
        return False
    await _tombstone(session, ctx, account_id, external, due, erasure=True)
    # An older tombstone for the id changes nothing: the row is marked too.
    await session.execute(
        "update conv_interactions set text = '', deleted_on_network_at = %s "
        "where tenant_id = %s and account_id = %s and external_id = %s "
        "and deleted_on_network_at is null",
        (due, ctx.tenant_id, account_id, external),
    )
    return True


async def _finish_erasing(adapter, ctx, account_id, budget: float | None = None) -> int:
    """People, then messages, each committed by itself: a run that is cut short
    keeps what it did, and one that fails does not stop the next.

    With a *budget* each of the two has half of it, and the next run goes on
    after the last one tried, so no slow one takes every turn. The account stays
    due until nothing stored by ``erase_due_at`` holds anything.
    """
    database = _db(adapter)
    due = await database.transaction(
        ctx, lambda session: _erase_due_at(session, ctx, account_id))
    if due is None:
        return 0
    total, failed, whole = 0, None, True
    for column, sql, erase in (
        ("erase_after_person", _PEOPLE_LEFT, _erase_person_one),
        ("erase_after_message", _MESSAGES_LEFT, _erase_message_one),
    ):
        loop = asyncio.get_running_loop()
        deadline = None if budget is None else loop.time() + budget / 2
        start = await database.transaction(
            ctx, lambda session: session.fetch_value(
                f"select {column} from conv_accounts where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id),
            ))
        after, wrapped, stopped = start, start is None, False
        while not stopped:
            names = await database.transaction(
                ctx, lambda session: _left(session, ctx, account_id, due, sql, after))
            if not names:
                if wrapped:
                    break
                after, wrapped = None, True  # round again, up to where it began
                continue
            for name in names:
                if wrapped and start is not None and name > start:
                    stopped = True
                    break
                after = name
                await database.transaction(
                    ctx, lambda session: _erase_after(session, ctx, account_id, column, name))
                try:
                    total += await asyncio.wait_for(database.transaction(
                        ctx, lambda session: erase(session, ctx, account_id, name),
                    ), _ERASE_ITEM_S)
                except Exception as exc:  # the next one is still erased
                    logger.warning("One item was not erased: %s", type(exc).__name__)
                    failed = exc
                if deadline is not None and loop.time() >= deadline:
                    stopped, whole = True, False
                    break
        if whole:
            await database.transaction(
                ctx, lambda session: _erase_after(session, ctx, account_id, column, None))
    if not whole:
        # The rest has the next turn: the account is still due.
        if failed is not None:
            raise failed
        return total

    async def finish(session):
        await _lock_account(session, ctx, account_id)
        if failed is None and (
            await _left(session, ctx, account_id, due, _PEOPLE_LEFT)
            or await _left(session, ctx, account_id, due, _MESSAGES_LEFT)
        ):
            return False
        if failed is not None:
            return True
        # A name no reported deletion can reach, such as one kept under an empty
        # id. One who wrote after the cutoff keeps what was seen of them since.
        await session.execute(
            "delete from conv_handles h using conv_people p "
            "where h.tenant_id = %s and p.tenant_id = h.tenant_id and p.id = h.person_id "
            # By its own time: writing again keeps no earlier handle.
            "and p.account_id = %s and h.created_at <= %s",
            (ctx.tenant_id, account_id, due),
        )
        await session.execute(
            "update conv_people p set handle = '', display_name = '' "
            "where p.tenant_id = %s and p.account_id = %s and p.created_at <= %s "
            "and (p.handle <> '' or p.display_name <> '') and not exists ("
            "select 1 from conv_interactions n where n.tenant_id = p.tenant_id "
            "and n.person_id = p.id and n.created_at > %s)",
            (ctx.tenant_id, account_id, due, due),
        )
        # A platform's words about a send it could not deliver.
        await session.execute(
            "update conv_delivery_reports set reason = '' "
            "where tenant_id = %s and account_id = %s and created_at <= %s and reason <> ''",
            (ctx.tenant_id, account_id, due),
        )
        await session.execute(
            "update conv_accounts set erase_due_at = null "
            "where tenant_id = %s and id = %s and erase_due_at = %s",
            (ctx.tenant_id, account_id, due),
        )
        return True

    if not await database.transaction(ctx, finish):
        raise ConfigError("An erasure made no progress. المحو لا يتقدم.")
    if failed is not None:
        raise failed
    return total


async def clear_content_older_than(adapter, ctx, network: str, age: timedelta) -> int:
    total = 0
    while True:
        async def work(session):
            # The accounts first: an erasing holds one while it takes messages.
            await session.execute(
                "select 1 from conv_accounts where tenant_id = %s and network = %s "
                "order by id for share",
                (ctx.tenant_id, network),
            )
            return int(await session.fetch_value(
                "select kazsocial_clear_old_content(%s, %s, %s::interval, %s)",
                (ctx.tenant_id, network, f"{age.total_seconds()} seconds", _ERASE_BATCH),
            ) or 0)

        done = await _db(adapter).transaction(ctx, work)
        total += done
        if done < _ERASE_BATCH:
            return total


async def get_account(adapter, ctx, account_id: ConnectedAccountId) -> ConnectedAccount:
    async def work(session):
        row = await session.fetch_one(
            "select *, kazsocial_platform_noted(tenant_id, id, null) as noted "
            "from conv_accounts where id = %s", (account_id,),
        )
        if row is None:
            raise _missing("account")
        return _account(row)

    return await _db(adapter).transaction(ctx, work)


async def find_person(adapter, ctx, account_id, external_user_id: str):
    external_user_id = _identifier(external_user_id)[0]

    async def work(session):
        row = await session.fetch_one(
            "select * from conv_people where account_id = %s and external_user_id = %s",
            (account_id, external_user_id),
        )
        return None if row is None else _person(row)

    return await _db(adapter).transaction(ctx, work)


async def _record_handle(session, ctx, person_id, seen_from) -> None:
    """History comes from the stored identity: a tombstoned person has no handle."""
    await session.execute(
        "insert into conv_handles (id, tenant_id, person_id, handle, seen_from) "
        "select %s, %s, p.id, p.handle, %s from conv_people p "
        "where p.tenant_id = %s and p.id = %s and p.handle <> '' and not exists ("
        "select 1 from conv_handles h where h.person_id = p.id and h.handle = p.handle "
        "and h.seen_to is null)",
        (new_id(), ctx.tenant_id, seen_from, ctx.tenant_id, person_id),
    )


def _stale(ctx, account_id, external_user_id: str, seen: datetime | None):
    """SQL, and its values: was this seen no later than the person was deleted?

    A lifted deletion counts too. An observation with no time counts as old.
    """
    return (
        "exists (select 1 from conv_network_deletions d where d.tenant_id = %s "
        "and d.account_id = %s and d.external_id = %s and d.subject = 'person' "
        "and d.kind = 'deleted' "
        "and coalesce(%s::timestamptz <= d.network_at, true))",
        (ctx.tenant_id, account_id, external_user_id, seen),
    )


#: A deleted person who had opted out keeps the row and the network id only.
#: Any other deleted row has given up that id by the time its deletion is lifted.
_NAMELESS = (
    "(conv_people.deleted_on_network_at is not null "
    "and 'never_reply' = any (conv_people.tags))"
)


async def upsert_person(adapter, ctx, person: NetworkPerson) -> NetworkPersonId:
    seen = _time(person.last_seen)
    person = _clean_person(person)[0]

    stale, about = _stale(ctx, person.account_id, person.external_user_id, seen)
    # A copy read before the person was last seen does not rename them. Nor does
    # one no newer than their deletion, and an opted-out deleted row takes none.
    renames = (
        "excluded.last_seen >= conv_people.last_seen "
        f"and not {_NAMELESS} and not {stale}"
    )

    async def work(session):
        row = await session.fetch_one(
            "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
            "handle, display_name, language, verified, suspected_bot, followers, tags, "
            "restricted, subject_key_hash, first_seen, last_seen, deleted_on_network_at) "
            "values (%s, %s, %s, %s, %s, "
            f"case when {stale} then '' else %s end, case when {stale} then '' else %s end, "
            "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, external_user_id) do update set "
            f"handle = case when {renames} then excluded.handle else conv_people.handle end, "
            f"display_name = case when {renames} "
            "then excluded.display_name else conv_people.display_name end, "
            "language = case when excluded.last_seen >= conv_people.last_seen "
            "then excluded.language else conv_people.language end, "
            "tags = excluded.tags, restricted = excluded.restricted, "
            "last_seen = greatest(conv_people.last_seen, excluded.last_seen), "
            "deleted_on_network_at = excluded.deleted_on_network_at "
            f"returning id, {stale} as old",
            (
                person.id, ctx.tenant_id, person.account_id, str(person.network),
                person.external_user_id, *about, person.handle, *about, person.display_name,
                person.language,
                person.verified, person.suspected_bot, person.followers, list(person.tags),
                person.restricted, person.subject_key_hash, person.first_seen, person.last_seen,
                person.deleted_on_network_at,
                *about, *about, *about,
            ),
        )
        found = row["id"]
        if not row["old"]:
            await _record_handle(session, ctx, found, person.last_seen)
        return NetworkPersonId(found)

    return await _db(adapter).transaction(ctx, work)


async def _observe_person(
    session, ctx, person: NetworkPerson, seen: datetime | None,
) -> NetworkPersonId:
    """Observe one person in the caller's transaction. Shared by the one write and intake.

    *seen* is the platform's time of the observation, None when it gave none.
    """
    person = _clean_person(person)[0]
    stale, about = _stale(ctx, person.account_id, person.external_user_id, seen)
    keeps = f"{_NAMELESS} or {stale}"
    row = await session.fetch_one(
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
        "handle, display_name, language, verified, suspected_bot, followers, tags, "
        "restricted, subject_key_hash, first_seen, last_seen, deleted_on_network_at) "
        "values (%s, %s, %s, %s, %s, "
        f"case when {stale} then '' else %s end, case when {stale} then '' else %s end, "
        "%s, %s, %s, %s, '{}'::text[], false, null, %s, %s, %s) "
        "on conflict (tenant_id, account_id, external_user_id) do update set "
        f"handle = case when {keeps} then conv_people.handle else excluded.handle end, "
        f"display_name = case when {keeps} "
        "then conv_people.display_name else excluded.display_name end, "
        "language = excluded.language, verified = excluded.verified, "
        "suspected_bot = conv_people.suspected_bot or excluded.suspected_bot, "
        "followers = excluded.followers, "
        "last_seen = excluded.last_seen, "
        "deleted_on_network_at = excluded.deleted_on_network_at "
        f"returning id, {stale} as old",
        (
            person.id, ctx.tenant_id, person.account_id, str(person.network),
            person.external_user_id, *about, person.handle, *about, person.display_name,
            person.language,
            person.verified, person.suspected_bot, person.followers,
            person.first_seen, person.last_seen, person.deleted_on_network_at,
            *about, *about, *about,
        ),
    )
    found = row["id"]
    if not row["old"]:
        await _record_handle(session, ctx, found, person.last_seen)
    return NetworkPersonId(found)


async def observe_person(adapter, ctx, person: NetworkPerson) -> NetworkPersonId:
    """Network-observed identity only. Tags, restriction and consent stay as stored."""

    async def work(session):
        return await _observe_person(session, ctx, person, _time(person.last_seen))

    return await _db(adapter).transaction(ctx, work)


async def get_person(adapter, ctx, person_id: NetworkPersonId) -> NetworkPerson:
    async def work(session):
        row = await session.fetch_one("select * from conv_people where id = %s", (person_id,))
        if row is None:
            raise _missing("person")
        return _person(row)

    return await _db(adapter).transaction(ctx, work)


async def stop_pending(adapter, ctx, person_id: NetworkPersonId) -> bool:
    """Whether a post that was on its way may still turn out to be the one this
    person answered with a request to stop."""

    async def work(session):
        return bool(await session.fetch_value(
            "select exists (select 1 from conv_opt_out_reports r join conv_people p "
            "on p.tenant_id = r.tenant_id "
            "and p.account_id in (select kazsocial_connections(r.tenant_id, r.account_id)) "
            "and p.external_user_id = r.external_user_id "
            "join conv_publications o on o.tenant_id = r.tenant_id "
            "and o.account_id in (select kazsocial_connections(r.tenant_id, r.account_id)) "
            "and o.id = any (r.candidates) "
            "where p.tenant_id = %s and p.id = %s "
            "and r.reported_at >= now() - %s::interval "
            "and o.external_id is null and o.state in " + _UNSETTLED + ")",
            (ctx.tenant_id, person_id, _REPORT_KEPT),
        ))

    return await _db(adapter).transaction(ctx, work)


async def person_interactions(adapter, ctx, person_id, kinds: frozenset[str]) -> int:
    async def work(session):
        if kinds:
            found = await session.fetch_value(
                "select count(*) from conv_interactions where person_id = %s and kind = any(%s)",
                (person_id, list(kinds)),
            )
        else:
            found = await session.fetch_value(
                "select count(*) from conv_interactions where person_id = %s", (person_id,),
            )
        return int(found or 0)

    return await _db(adapter).transaction(ctx, work)


async def mark_consent_asked(adapter, ctx, interaction_id: InteractionId) -> None:
    async def work(session):
        await session.execute(
            "update conv_interactions set consent_asked_at = now() "
            "where id = %s and consent_asked_at is null",
            (interaction_id,),
        )

    await _db(adapter).transaction(ctx, work)


async def consent_question_sent(adapter, ctx, person_id):
    async def work(session):
        row = await session.fetch_one(
            "select d.id, v.text from conv_interactions i "
            "join conv_drafts d on d.tenant_id = i.tenant_id and d.in_reply_to_id = i.id "
            "join conv_draft_versions v on v.tenant_id = d.tenant_id and v.draft_id = d.id "
            "and v.number = d.current_version "
            "where i.person_id = %s and i.consent_asked_at is not null and d.state = 'published' "
            "order by d.created_at desc, d.id limit 1",
            (person_id,),
        )
        return None if row is None else (DraftId(row["id"]), str(row["text"]))

    return await _db(adapter).transaction(ctx, work)


async def get_interaction(adapter, ctx, interaction_id: InteractionId) -> Interaction:
    async def work(session):
        await session.execute(
            "select kazsocial_read_interaction_text(%s, %s)",
            (ctx.tenant_id, interaction_id),
        )
        row = await session.fetch_one(
            "select * from conv_interactions where id = %s", (interaction_id,),
        )
        if row is None:
            raise _missing("interaction")
        return _interaction(row)

    return await _db(adapter).transaction(ctx, work)


#: The most interactions one page holds, whatever the request asks for.
_MOST_PER_PAGE = 200


def _position(cursor: str) -> tuple[datetime, UUID]:
    """Where the page after *cursor* starts."""
    try:
        at, found = cursor.split("|")
        return datetime.fromisoformat(at), UUID(found)
    except ValueError:
        raise ConfigError("That page cursor is not one. مؤشر الصفحة غير صالح.") from None


async def _read_interactions(session, ctx, ids: list) -> list[Interaction]:
    """These interactions, each without words whose time has passed, newest first."""
    if not ids:
        return []
    await session.execute(
        "select kazsocial_read_interaction_text(%s, found) from unnest(%s::uuid[]) as found",
        (ctx.tenant_id, ids),
    )
    rows = await session.fetch_all(
        "select * from conv_interactions where tenant_id = %s and id = any(%s) "
        "order by occurred_at desc, id desc",
        (ctx.tenant_id, ids),
    )
    return [_interaction(row) for row in rows]


async def interactions(adapter, ctx, account_id, page, kinds: frozenset[str]):
    size = max(1, min(int(page.limit), _MOST_PER_PAGE))
    where = ["tenant_id = %s", "account_id = %s"]
    values: list = [ctx.tenant_id, account_id]
    if kinds:
        where.append("kind = any(%s)")
        values.append(sorted(kinds))
    if page.cursor is not None:
        where.append("(occurred_at, id) < (%s, %s)")
        values.extend(_position(page.cursor))

    async def work(session):
        found = await session.fetch_all(
            "select id from conv_interactions where " + " and ".join(where)
            + " order by occurred_at desc, id desc limit %s",
            (*values, size + 1),
        )
        return await _read_interactions(
            session, ctx, [row["id"] for row in found[:size]]), len(found) > size

    items, more = await _db(adapter).transaction(ctx, work)
    after = f"{items[-1].occurred_at.isoformat()}|{items[-1].id}" if more and items else None
    return PageOf(items=tuple(items), next_cursor=after)


async def interaction_by_external_id(adapter, ctx, account_id, external_id: str):
    external_id = _identifier(external_id)[0]

    async def work(session):
        found = await session.fetch_value(
            "select id from conv_interactions "
            "where tenant_id = %s and account_id = %s and external_id = %s",
            (ctx.tenant_id, account_id, external_id),
        )
        items = await _read_interactions(session, ctx, [] if found is None else [found])
        return items[0] if items else None

    return await _db(adapter).transaction(ctx, work)


async def create_draft(adapter, ctx, draft: Draft, first: DraftVersion) -> DraftId:
    require_stored_action(adapter.registries, draft)

    async def work(session):
        await session.execute(
            "insert into conv_drafts (id, tenant_id, account_id, action, state, current_version, "
            "in_reply_to_id, conversation_id, created_by, created_at) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                draft.id, ctx.tenant_id, draft.account_id, draft.action, draft.state.value,
                first.number, draft.in_reply_to, draft.conversation_id, draft.created_by,
                draft.created_at,
            ),
        )
        await _insert_version(session, ctx, first)
        return draft.id

    return await _db(adapter).transaction(ctx, work)


async def _insert_version(session, ctx, version: DraftVersion) -> None:
    await session.execute(
        "insert into conv_draft_versions (id, tenant_id, draft_id, number, text, language, "
        "written_at, written_by, by_agent, extras, note, source_revision, needs_person, person_reason) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)",
        (
            version.id, ctx.tenant_id, version.draft_id, version.number, version.text,
            version.language, version.written_at, version.written_by, version.by_agent,
            json.dumps(dict(version.extras)), version.note, version.source_revision,
            version.needs_person, version.person_reason,
        ),
    )


async def add_version(adapter, ctx, version: DraftVersion) -> int:
    async def work(session):
        await _insert_version(session, ctx, version)
        await session.execute(
            "update conv_drafts set current_version = %s where id = %s",
            (version.number, version.draft_id),
        )
        return version.number

    return await _db(adapter).transaction(ctx, work)


async def get_draft(adapter, ctx, draft_id: DraftId) -> Draft:
    async def work(session):
        row = await session.fetch_one("select * from conv_drafts where id = %s", (draft_id,))
        if row is None:
            raise _missing("draft")
        return _draft(row)

    return await _db(adapter).transaction(ctx, work)


async def versions(adapter, ctx, draft_id: DraftId) -> tuple[DraftVersion, ...]:
    async def work(session):
        rows = await session.fetch_all(
            "select * from conv_draft_versions where draft_id = %s order by number",
            (draft_id,),
        )
        return tuple(_version(row) for row in rows)

    return await _db(adapter).transaction(ctx, work)


def _publication_id(external_id) -> str | None:
    """A publication's platform id, in the form it is compared in."""
    return None if external_id is None else _identifier(external_id)[0]


async def record_publication(adapter, ctx, publication: Publication) -> PublicationId:
    require_stored_action(adapter.registries, publication)

    async def work(session):
        # The account before the draft, as an erasing takes them.
        await _lock_account(session, ctx, publication.account_id, "share")
        # The last step before a network call: a draft whose source is gone is
        # not sent, whatever route brought it here.
        if publication.draft_id is not None and await session.fetch_value(
            "select source_erased_at from conv_drafts where id = %s for share",
            (publication.draft_id,),
        ) is not None:
            raise RefusedBeforeEffect(
                "The source of this draft was erased. مُحي مصدر هذه المسودة.",
                reason="source_erased",
            )
        await session.execute(
            "insert into conv_publications (id, tenant_id, account_id, action, state, draft_id, "
            "external_id, effect_id, permit_id, published_at, detail, created_at) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                publication.id, ctx.tenant_id, publication.account_id, publication.action,
                publication.state.value, publication.draft_id,
                _publication_id(publication.external_id),
                publication.effect_id, publication.permit_id, publication.published_at,
                publication.detail, publication.created_at,
            ),
        )
        return publication.id

    try:
        return await _db(adapter).transaction(ctx, work)
    except Exception as exc:
        # The database writes no send for a closed account.
        if getattr(getattr(exc, "diag", None), "constraint_name", None) != "conv_account_closed":
            raise
        raise RefusedBeforeEffect(_CLOSED, reason="account_closed") from None


async def set_publication_state(
    adapter, ctx, publication_id, state: PublicationState, external_id, detail: str,
) -> None:
    published = datetime.now(timezone.utc) if state is PublicationState.PUBLISHED else None
    external_id = _publication_id(external_id)

    async def work(session):
        count = await session.execute(
            "update conv_publications set state = %s, external_id = coalesce(%s, external_id), "
            "detail = %s, published_at = coalesce(%s, published_at) where id = %s "
            "and kazsocial_hold_publication(tenant_id, account_id, %s::text, %s)",
            (state.value, external_id, detail, published, publication_id,
             external_id, published is not None),
        )
        if count == 0:
            raise _missing("publication")

    await _db(adapter).transaction(ctx, work)


_UNSETTLED = "('pending', 'outcome_unknown')"
# What each settled journal status says. 'pending', 'running' and 'unknown'
# say nothing yet.
_TOLD = {
    EffectStatus.DONE: PublicationState.PUBLISHED,
    EffectStatus.RECONCILED_DONE: PublicationState.PUBLISHED,
    EffectStatus.REFUSED: PublicationState.FAILED,
    EffectStatus.RECONCILED_ABSENT: PublicationState.FAILED,
    EffectStatus.ABANDONED: PublicationState.OUTCOME_UNKNOWN,
}


async def _unsettled(session, ctx, limit: int) -> list[dict]:
    """The publications looked at longest ago, marked as looked at now.

    One whose effect has no answer yet must not keep the others from their turn.
    """
    # Materialised: a LIMIT inside "id in (...)" can be run again for each row
    # and mark more than it says.
    return await session.fetch_all(
        "with due as materialized (select id from conv_publications "
        "where tenant_id = %s and state in " + _UNSETTLED + " and effect_id is not null "
        "order by updated_at, id limit %s for update skip locked) "
        "update conv_publications p set state = p.state from due "
        "where p.tenant_id = %s and p.id = due.id returning p.id, p.effect_id",
        (ctx.tenant_id, limit, ctx.tenant_id),
    )


async def _settle_publication(session, ctx, publication_id, record) -> bool:
    """Write the journal's answer on one publication, unless another has."""
    published = _TOLD[record.status] is PublicationState.PUBLISHED
    said = _publication_id(record.external_id)
    row = await session.fetch_one(
        "select account_id, effect_id, state, created_at from conv_publications "
        "where tenant_id = %s and id = %s and state in " + _UNSETTLED
        + " and kazsocial_hold_publication(tenant_id, account_id, %s::text, %s) for update",
        (ctx.tenant_id, publication_id, said if published else None, published),
    )
    if row is None:
        return False
    # A later attempt under the same effect exists only when this one provably
    # did nothing. Read after the journal: a later one is recorded before its
    # send, so before any answer the journal could give for it.
    later = await session.fetch_value(
        "select 1 from conv_publications where tenant_id = %s and effect_id = %s "
        "and (created_at, id) > (%s, %s) limit 1",
        (ctx.tenant_id, row["effect_id"], row["created_at"], publication_id),
    )
    state = PublicationState.FAILED if later else _TOLD[record.status]
    if state.value == row["state"]:
        return False
    published = state is PublicationState.PUBLISHED
    external = said if published else None
    if external is not None and await session.fetch_value(
        "select 1 from conv_publications where tenant_id = %s and account_id = %s "
        "and external_id = %s and id <> %s",
        (ctx.tenant_id, row["account_id"], external, publication_id),
    ) is not None:
        external = None  # another publication holds the id; the state still stands
    await session.execute(
        "update conv_publications set state = %s, external_id = coalesce(%s, external_id), "
        "published_at = case when %s then coalesce(published_at, %s, clock_timestamp()) "
        "else published_at end where tenant_id = %s and id = %s",
        (state.value, external, published, record.finished_at, ctx.tenant_id, publication_id),
    )
    return True


async def settle_publications(adapter, ctx, journal, limit: int) -> int:
    changed = 0
    try:
        found = await _db(adapter).transaction(
            ctx, lambda session: _unsettled(session, ctx, limit))
    except Exception as exc:  # beside reconciliation: the next pass tries again
        logger.warning("Publications were not repaired: %s", type(exc).__name__)
        return 0
    for row in found:
        try:
            record = await journal(ctx, row["effect_id"])
            if record is None or record.status not in _TOLD:
                continue
            changed += await _db(adapter).transaction(
                ctx, lambda session: _settle_publication(session, ctx, row["id"], record))
        except Exception as exc:  # one publication never stops the rest
            logger.warning("A publication was not repaired: %s", type(exc).__name__)
    return changed


async def get_publication(adapter, ctx, publication_id: PublicationId) -> Publication:
    async def work(session):
        row = await session.fetch_one(
            "select * from conv_publications where id = %s", (publication_id,),
        )
        if row is None:
            raise _missing("publication")
        return _publication(row)

    return await _db(adapter).transaction(ctx, work)


async def publication_by_external_id(adapter, ctx, account_id, external_id: str):
    external_id = _identifier(external_id)[0]

    async def work(session):
        row = await session.fetch_one(
            # Of any connection of the platform account, this one's first.
            "select * from conv_publications where tenant_id = %s "
            "and account_id in (select kazsocial_connections(%s, %s)) "
            "and external_id = %s order by (account_id = %s) desc, created_at desc limit 1",
            (ctx.tenant_id, ctx.tenant_id, account_id, external_id, account_id),
        )
        return None if row is None else _publication(row)

    return await _db(adapter).transaction(ctx, work)


_OPTED_OUT = "never_reply"


async def _opt_out_words(session, ctx) -> list[str]:
    rows = await session.fetch_all(
        "select word from conv_opt_out_words where tenant_id = %s", (ctx.tenant_id,),
    )
    return [str(row["word"]) for row in rows]


async def _asked_to_stop(session, ctx, account_id, reports, words, private_kinds):
    """The one classifier of opt-outs, for every path that takes a report in.

    Returns the reports that ask the account to stop, and the public answers
    that say stop to a post the account is not yet known to have published.

    A private report, or one of a registered private kind however it was
    reported, is read as a private message. A public one counts only when it is
    addressed to the account: a reply to something it published, a mention of
    it, or a text that names its handle.
    """
    asked, early, handle = [], [], None
    for report in reports:
        if not isinstance(report.text, str):
            continue
        # A private message may open with the account's handle too.
        if (
            report.visibility is not Visibility.PUBLIC or report.kind in private_kinds
        ) and any(
            is_opt_out_request(said, words)
            for said in (report.text, without_leading_mentions(report.text))
        ):
            asked.append(report)
            continue
        if report.visibility is Visibility.PRIVATE:
            continue
        said = without_leading_mentions(report.text)
        if not said or not is_opt_out_request(said, words):
            continue
        addressed = report.kind == "conversations.mention"
        if not addressed:
            if handle is None:
                handle = str(await session.fetch_value(
                    "select handle from conv_accounts where tenant_id = %s and id = %s",
                    (ctx.tenant_id, account_id),
                ) or "")
            addressed = names_handle(report.text, handle)
        if not addressed and report.in_reply_to_external_id:
            addressed = await session.fetch_value(
                "select 1 from conv_publications where tenant_id = %s "
                "and account_id in (select kazsocial_connections(%s, %s)) "
                "and external_id = %s limit 1",
                (ctx.tenant_id, ctx.tenant_id, account_id,
                 _identifier(report.in_reply_to_external_id)[0]),
            ) is not None
        if addressed:
            asked.append(report)
        elif report.in_reply_to_external_id:
            early.append(report)
    return asked, early


def _answered(reports) -> list[str]:
    """The ids the public reports answer.

    Held, shared, so that a publication cannot take one of these ids between
    the look for it and the keeping of a request to stop.
    """
    found = [
        _identifier(report.in_reply_to_external_id)[0] for report in reports
        if report.visibility is not Visibility.PRIVATE and report.in_reply_to_external_id
    ]
    # The empty id stands for the posts that went out without one.
    return [*found, ""] if found else found


async def _keep_early_stop(session, ctx, account_id, parent: str, external: str) -> None:
    """A request to stop that answers an id no publication holds yet.

    No word of it is kept: who asked, what they answered, and the posts then on
    their way. The database's trigger applies it when one of them takes the id.
    """
    await session.execute(
        "delete from conv_opt_out_reports where tenant_id = %s and account_id = %s "
        "and reported_at < now() - %s::interval",
        (ctx.tenant_id, account_id, _REPORT_KEPT),
    )
    await session.execute(
        "insert into conv_opt_out_reports "
        "(id, tenant_id, account_id, external_id, external_user_id, candidates) "
        "values (%s, %s, %s, %s, %s, array(select id from conv_publications "
        "where tenant_id = %s and account_id in (select kazsocial_connections(%s, %s)) "
        "and external_id is null and state in " + _UNSETTLED + ")) "
        "on conflict (tenant_id, account_id, external_id, external_user_id) do nothing",
        (new_id(), ctx.tenant_id, account_id, parent, external,
         ctx.tenant_id, ctx.tenant_id, account_id),
    )


async def _record_opt_outs(
    session, ctx, account_id, reports, private_kinds, author, person_of,
) -> list:
    """Mark each person who asks the account to stop; keep an early request.

    *author* gives a report's platform user id and *person_of* the stored
    person. The database's triggers then erase what was made for that person.

    Returns the reports that ask to stop and name no author.
    """
    reports = [report for report in reports if report.text]
    if not reports:
        return []
    asked, early = await _asked_to_stop(
        session, ctx, account_id, reports, await _opt_out_words(session, ctx), private_kinds,
    )
    if early and await session.fetch_value(
        "select 1 from conv_publications where tenant_id = %s "
        "and account_id in (select kazsocial_connections(%s, %s)) "
        "and external_id is null and state = 'published' limit 1",
        (ctx.tenant_id, ctx.tenant_id, account_id),
    ) is not None:
        # A post of ours went out with no id, so this may answer it. Nothing
        # will ever say: the request is honoured now.
        asked, early = asked + early, []
    nameless = []
    for report in early:
        external = author(report)
        if external:
            await _keep_early_stop(
                session, ctx, account_id,
                _identifier(report.in_reply_to_external_id)[0], external,
            )
        else:
            nameless.append(report)
    people = set()
    # By author, so that two batches lock the same people in one order.
    for report in sorted(asked, key=lambda item: str(author(item))):
        person = await person_of(report)
        if person is None:
            nameless.append(report)
        people.add(person)
    for person in sorted(people - {None}, key=str):
        await session.execute(
            "update conv_people set tags = array_append(tags, %s) "
            "where tenant_id = %s and id = %s and not (%s = any (tags))",
            (_OPTED_OUT, ctx.tenant_id, person, _OPTED_OUT),
        )
    return nameless


async def _supersede(session, ctx, interaction_id) -> None:
    """Whatever was drafted for the old words is never sent."""
    await session.execute(
        "update conv_drafts set superseded_at = now(), "
        "state = case when state in ('published', 'rejected', 'discarded') then state "
        "else 'discarded' end "
        "where tenant_id = %s and in_reply_to_id = %s and superseded_at is null",
        (ctx.tenant_id, interaction_id),
    )


async def _stored_message(session, ctx, account_id, external_id: str):
    return await session.fetch_one(
        "select id, text, text_digest, kind, visibility, edited_at, person_id, deleted_on_network_at, "
        "received_at, consent_record_id, unreadable from conv_interactions "
        "where tenant_id = %s and account_id = %s and external_id = %s for update",
        (ctx.tenant_id, account_id, external_id),
    )


def _word_digest(text: str, salt: bytes | None = None) -> bytes | None:
    """A salted digest of *text*: the salt, then the SHA-256. None for no words."""
    if not text:
        return None
    salt = secrets.token_bytes(16) if salt is None else salt
    return salt + hashlib.sha256(salt + text.encode("utf-8", "surrogatepass")).digest()


def _same_words(row, text: str) -> bool:
    """Whether *text* is what the message last said, also once its words are gone."""
    stored = row["text_digest"]
    if stored is None:
        return text == row["text"]
    stored = bytes(stored)
    return _word_digest(text, stored[:16]) == stored


def _same_message(row, item: Interaction) -> bool:
    """Whether a report is of the stored message: the same kind, seen by the same people.

    An id a platform used for a public and a private message, or an edit that
    moves a message between them, is not that message.
    """
    return item.kind == row["kind"] and item.visibility.value == row["visibility"]


async def _withdraw(session, ctx, interaction_id, edited_at) -> None:
    """The stored words go, and what was drafted and waiting for them. None come in."""
    await session.execute(
        "select kazsocial_withdraw_words(%s, %s, %s)",
        (ctx.tenant_id, interaction_id, edited_at),
    )


_UNREADABLE = "the message cannot be read"
_UNNAMED_STOP = "a request to stop that names no author"


async def _mark_unreadable(session, ctx, interaction_id) -> None:
    await session.execute(
        "update conv_interactions set unreadable = true where tenant_id = %s and id = %s",
        (ctx.tenant_id, interaction_id),
    )


def _newer_edit(row, edited_at) -> bool:
    """Whether this edit changes a message that is still there."""
    return row["deleted_on_network_at"] is None and (
        row["edited_at"] is None or edited_at > row["edited_at"]
    )


async def _keep_edit(
    session, ctx, account_id, edit: str, external: str, author: str, at: datetime | None,
) -> None:
    """The one write of an edit's record (0049): ids, the author, the time. No word."""
    await session.execute(
        "select kazsocial_keep_edit(%s, %s, %s, %s, %s, %s, now())",
        (ctx.tenant_id, account_id, edit, external, author, at),
    )


async def _apply_edit(session, ctx, item: Interaction, bad: bool, token, immediate):
    """Replace the stored words with an edit. None when the message is not stored.

    The answer to the old words is superseded and the work is queued again. A
    claimed row runs again when its claim ends. An older edit, one by another
    person and one of a deleted message change nothing.
    """
    row = await _stored_message(session, ctx, item.account_id, item.external_id)
    if row is None:
        return None
    found = InteractionId(row["id"])
    if not _newer_edit(row, item.edited_at):
        return found
    if row["person_id"] is None:
        # Nobody can be shown to be its author: the old words go, none come in.
        await _keep_edit(
            session, ctx, item.account_id, "", item.external_id, "", item.edited_at)
        await _withdraw(session, ctx, found, item.edited_at)
        return found
    if item.person_id != row["person_id"]:
        logger.warning("An edit by another person was not applied.")
        return found
    # Kept for a stored message too: a later connection gets the message anew.
    author = await session.fetch_value(
        "select external_user_id from conv_people where tenant_id = %s and id = %s",
        (ctx.tenant_id, row["person_id"]),
    )
    await _keep_edit(
        session, ctx, item.account_id, "", item.external_id, str(author), item.edited_at)
    if not _same_message(row, item):
        logger.warning("An edit of another kind or visibility kept no words.")
        await _withdraw(session, ctx, found, item.edited_at)
        return found
    if item.unreadable:
        await _withdraw(session, ctx, found, item.edited_at)
        await _mark_unreadable(session, ctx, found)
        return found
    # An unreadable message has no words to be the same as: it is read now.
    if not bad and not row["unreadable"] and _same_words(row, item.text):
        await session.execute(
            "update conv_interactions set edited_at = %s where tenant_id = %s and id = %s",
            (item.edited_at, ctx.tenant_id, found),
        )
        return found
    private = row["visibility"] == Visibility.PRIVATE.value
    text, expires, _immediate = await _retained_private(session, ctx, replace(
        item, received_at=row["received_at"], consent_record_id=row["consent_record_id"],
        visibility=Visibility(str(row["visibility"])),
    ), immediate)
    # An old private message may be past the time its words can be kept.
    if private and text and row["consent_record_id"] is None and not await session.fetch_value(
        "select %s::timestamptz > now()", (expires,),
    ):
        text, expires = "", None
    await session.execute(
        "update conv_interactions set text = %s, text_expires_at = %s, language = %s, "
        "edited_at = %s, revision = revision + 1, source_erased_at = null, "
        "unreadable = false, text_digest = %s, has_attachment = has_attachment or %s "
        "where tenant_id = %s and id = %s",
        (text, expires, item.language, item.edited_at, _word_digest(text),
         item.has_attachment, ctx.tenant_id, found),
    )
    await _supersede(session, ctx, found)
    if token is not None:
        await session.execute(
            "delete from conv_reply_tokens where tenant_id = %s and interaction_id = %s",
            (ctx.tenant_id, found),
        )
        await _keep_reply_token(session, ctx, item.account_id, found, token)
    if text and not bad:
        await session.execute(
            "update conv_intake_work set "
            "again = (status = 'claimed'), "
            "status = case when status = 'claimed' then status else 'pending' end, "
            "attempts = 0, unread_tries = 0, next_attempt_at = null, last_error = '' "
            "where tenant_id = %s and interaction_id = %s",
            (ctx.tenant_id, found),
        )
    else:
        await session.execute(
            "update conv_intake_work set status = 'cancelled', claimed_at = null, "
            "claim_token = null, claim_expires_at = null, next_attempt_at = null, "
            "last_error = 'the edited words are not kept' "
            "where tenant_id = %s and interaction_id = %s and status <> 'done'",
            (ctx.tenant_id, found),
        )
    return found


def _edit_ids(reports) -> list[str]:
    """Each edit among *reports*: its own id and its message's, held together."""
    edits = [report for report in reports if report.edited_at is not None]
    return [_identifier(report.external_id)[0] for report in edits] + [
        _identifier(report.edit_external_id)[0]
        for report in edits if report.edit_external_id
    ]


async def _note_withdrawn(session, ctx, account_id, external: str, report) -> bool:
    """An edit whose message is not stored: when it was made and by whom. No word.

    The message, or an older edit, that comes later is stored without its words
    (0048). False when the report does not say who or when.
    """
    reporter = _identifier(report.external_user_id)[0]
    edited_at = _time(report.edited_at)
    if not external or not reporter or edited_at is None:
        return False
    edit = _identifier(report.edit_external_id or "")[0]
    await _keep_edit(
        session, ctx, account_id, "" if edit == external else edit, external, reporter,
        edited_at)
    return True


async def _applied(session, ctx, account_id, reports, private_kinds, retracted) -> int:
    """How many *reports* changed something: asked to stop, or withdrew words."""
    said = [report for report in reports if report.text]
    applied = set(retracted)
    if said:
        asked, early = await _asked_to_stop(
            session, ctx, account_id, said, await _opt_out_words(session, ctx), private_kinds,
        )
        applied.update(
            id(report) for report in (*asked, *early)
            if _identifier(report.external_user_id)[0])
    return len(applied)


async def _retract(session, ctx, account_id, report) -> bool:
    """An edit that is not taken in: the old words go, and their answer with them.

    True when the edit is now in force here.
    """
    external = _identifier(report.external_id)[0]
    await _hold_ids(session, ctx, account_id, (external,))
    await _note_edit_id(
        session, ctx, account_id, external, report.edit_external_id,
        _identifier(report.external_user_id)[0],
    )
    row = await _stored_message(session, ctx, account_id, external)
    edited_at = _time(report.edited_at)
    if row is None:
        return await _note_withdrawn(session, ctx, account_id, external, report)
    if edited_at is None:
        return False
    author = await session.fetch_value(
        "select external_user_id from conv_people where tenant_id = %s and id = %s",
        (ctx.tenant_id, row["person_id"]),
    )
    if author is not None and author != _identifier(report.external_user_id)[0]:
        return False
    await _keep_edit(session, ctx, account_id, "", external, author or "", edited_at)
    if not _newer_edit(row, edited_at):
        return True
    text, bad = _message(report.text)
    if report.unreadable:
        await _withdraw(session, ctx, row["id"], edited_at)
        await _mark_unreadable(session, ctx, row["id"])
        return True
    if (
        not bad and text and report.kind == row["kind"]
        and getattr(report.visibility, "value", None) == row["visibility"]
        and _same_words(row, text)
    ):
        await session.execute(
            "update conv_interactions set edited_at = %s where tenant_id = %s and id = %s",
            (edited_at, ctx.tenant_id, row["id"]),
        )
        return True
    await _withdraw(session, ctx, row["id"], edited_at)
    return True


async def honour_reports(adapter, ctx, account_id, reports) -> int:
    async def work(session):
        network = await session.fetch_value(
            "select network from conv_accounts where tenant_id = %s and id = %s for share",
            (ctx.tenant_id, account_id),
        )
        if network is None:
            raise _missing("account")
        now = datetime.now(timezone.utc)
        # The people who wrote are held alone, so that none is moved aside as a
        # returning person between the look for them and the tag.
        await _hold_ids(
            session, ctx, account_id, _edit_ids(reports), shared=_answered(reports),
            people=[_identifier(report.external_user_id)[0] for report in reports],
        )

        def author(report):
            return _identifier(report.external_user_id)[0]

        async def person_of(report):
            external = author(report)
            if not external:
                return None
            # A person not seen before is stored, so the opt-out is not lost.
            stale, about = _stale(ctx, account_id, external, _time(report.occurred_at))
            return await session.fetch_value(
                "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
                "handle, display_name, first_seen, last_seen) "
                "values (%s, %s, %s, %s, %s, "
                f"case when {stale} then '' else %s end, case when {stale} then '' else %s end, "
                "%s, %s) "
                # One statement, which locks the row: nothing moves or removes the
                # person between here and the tag.
                "on conflict (tenant_id, account_id, external_user_id) do update "
                "set last_seen = conv_people.last_seen returning id",
                (new_id(), ctx.tenant_id, account_id, str(network), external,
                 *about, _label(report.handle) or external,
                 *about, _label(report.display_name), now, now),
            )

        private_kinds = {
            row["kind"] for row in await session.fetch_all(
                "select kind from conv_private_kinds", (),
            )
        }
        await _record_opt_outs(
            session, ctx, account_id, reports, private_kinds, author, person_of,
        )
        retracted = []
        for report in sorted(
            (item for item in reports if item.edited_at is not None),
            key=lambda item: str(item.external_id),
        ):
            if await _retract(session, ctx, account_id, report):
                retracted.append(id(report))
        return await _applied(
            session, ctx, account_id, reports, private_kinds, retracted)

    return await _db(adapter).transaction(ctx, work)


async def opt_out_words(adapter, ctx) -> tuple[str, ...]:
    async def work(session):
        return tuple(sorted(await _opt_out_words(session, ctx)))

    return await _db(adapter).transaction(ctx, work)


async def add_opt_out_words(adapter, ctx, words: tuple[str, ...]) -> None:
    async def work(session):
        for word in words:
            word = _clean(word).strip()
            if not fold(word):
                continue
            if len(word) > 100:
                raise ConfigError(
                    "An opt-out word is at most 100 characters. "
                    "كلمة الإيقاف لا تزيد على 100 محرف.")
            await session.execute(
                "insert into conv_opt_out_words (id, tenant_id, word, folded) "
                "values (%s, %s, %s, %s) on conflict (tenant_id, folded) do nothing",
                (new_id(), ctx.tenant_id, word, fold(word)),
            )

    await _db(adapter).transaction(ctx, work)


async def remove_opt_out_words(adapter, ctx, words: tuple[str, ...]) -> None:
    async def work(session):
        for word in words:
            await session.execute(
                "delete from conv_opt_out_words where tenant_id = %s and folded = %s",
                (ctx.tenant_id, fold(_clean(word).strip())),
            )

    await _db(adapter).transaction(ctx, work)


def _conversation(row: dict) -> Conversation:
    return Conversation(
        id=ConversationId(row["id"]),
        account_id=ConnectedAccountId(row["account_id"]),
        network=NetworkId(str(row["network"])),
        external_id=str(row["external_id"]),
        visibility=Visibility(str(row["visibility"])),
        started_at=row["started_at"],
        last_activity_at=row["last_activity_at"],
        status=ThreadStatus(str(row["status"])),
        reply_window_ends_at=row["reply_window_ends_at"],
    )


async def _upsert_conversation(session, ctx, conversation: Conversation) -> ConversationId:
    """Upsert one thread in the caller's transaction. Shared by the one write and intake."""
    row = await session.fetch_one(
        "insert into conv_threads (id, tenant_id, account_id, network, external_id, "
        "visibility, status, started_at, last_activity_at, reply_window_ends_at) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "on conflict (tenant_id, account_id, external_id) do update set "
        "last_activity_at = greatest(conv_threads.last_activity_at, excluded.last_activity_at), "
        # Only a later report moves a stored window: an older message delivered
        # late, or the same one again, leaves it as it is.
        "reply_window_ends_at = case "
        "when conv_threads.reply_window_ends_at is null "
        "or excluded.last_activity_at > conv_threads.last_activity_at "
        "then coalesce(excluded.reply_window_ends_at, conv_threads.reply_window_ends_at) "
        "else conv_threads.reply_window_ends_at end "
        "returning id",
        (
            conversation.id, ctx.tenant_id, conversation.account_id,
            str(conversation.network), conversation.external_id,
            conversation.visibility.value, conversation.status.value,
            conversation.started_at, conversation.last_activity_at,
            conversation.reply_window_ends_at,
        ),
    )
    return ConversationId(row["id"])


async def upsert_conversation(adapter, ctx, conversation: Conversation) -> ConversationId:
    """One thread per account and external id. A second insert keeps the first row.

    Status and visibility stay as stored. Intake must not unblock a thread or
    change who can see it. A later activity time is recorded. A reported window
    end is recorded when the report is later than the stored activity, or when
    none was stored.
    """

    async def work(session):
        return await _upsert_conversation(session, ctx, conversation)

    return await _db(adapter).transaction(ctx, work)


async def get_conversation(adapter, ctx, conversation_id: ConversationId) -> Conversation:
    async def work(session):
        row = await session.fetch_one(
            "select * from conv_threads where id = %s", (conversation_id,),
        )
        if row is None:
            raise _missing("conversation")
        return _conversation(row)

    return await _db(adapter).transaction(ctx, work)


async def intake_cursor(adapter, ctx, account_id, stream: str):
    async def work(session):
        row = await session.fetch_one(
            "select * from conv_intake_cursors where account_id = %s and stream = %s",
            (account_id, stream),
        )
        if row is None:
            return None
        return IntakeCursor(
            id=row["id"],
            account_id=ConnectedAccountId(row["account_id"]),
            stream=str(row["stream"]),
            receive_via=IntakeReceive(str(row["receive_via"])),
            cursor=row["cursor"],
            last_polled_at=row["last_polled_at"],
            last_error_code=str(row["last_error_code"] or ""),
        )

    return await _db(adapter).transaction(ctx, work)


async def _retained_private(session, ctx, item: Interaction, immediate: bool | None):
    """How long private text without consent may stay.

    The cap is ``kazsocial_private_text_max_age``. Zero stores no text, so intake
    does not ask for a day the organisation refused. A missing expiry uses the
    cap. A longer request is shortened to it. A shorter request is kept.
    """
    if (
        item.visibility is not Visibility.PRIVATE
        or not item.text
        or item.consent_record_id is not None
    ):
        return item.text, item.text_expires_at, immediate
    if immediate is None:
        immediate = bool(await session.fetch_value(
            "select kazsocial_private_text_max_age(%s) <= interval '0'",
            (ctx.tenant_id,),
        ))
    if immediate:
        return "", None, immediate
    cap_end = await session.fetch_value(
        "select least(%s::timestamptz, now()) + kazsocial_private_text_max_age(%s) "
        "- interval '1 second'",
        (item.received_at, ctx.tenant_id),
    )
    expires = item.text_expires_at
    if expires is None or expires > cap_end:
        return item.text, cap_end, immediate
    return item.text, expires, immediate


def _check_interaction(registries, account_id, account_network: str, item: Interaction) -> None:
    """The storage side of the intake check: one account, its network, a known kind."""
    from kazsocial.kernel.errors import RefusedBeforeEffect

    if str(item.account_id) != str(account_id):
        raise RefusedBeforeEffect(
            "This interaction names another account. هذا التفاعل يخص حسابا آخر.",
            reason="interaction_account",
        )
    if str(item.network) != account_network:
        raise RefusedBeforeEffect(
            "This interaction names another network. هذا التفاعل يخص شبكة أخرى.",
            reason="interaction_network",
        )
    if not isinstance(item.visibility, Visibility):
        raise RefusedBeforeEffect(
            "This interaction has no valid visibility. هذا التفاعل بلا ظهور صالح.",
            reason="interaction_visibility",
        )
    require(
        registries, RegistryKind.INTERACTION_KINDS, item.kind,
        message="That interaction kind is not registered. نوع التفاعل غير مسجل.",
        reason="unregistered_interaction",
    )


async def _hold_ids(
    session, ctx, account_id, external_ids, shared=(), deleted=(), people=(), seen=(),
) -> None:
    """One writer at a time for each message id, until this transaction ends.

    Held under the platform account's first connection (``kazsocial_hold_ids``,
    0049), so every connection takes the same lock.

    A deletion and its message may arrive on two workers. Without this, each
    could miss the other's uncommitted row and the words would stay. Taken in
    one order, before any row is written. A name in *shared* only is held
    together with the other writers that share it: batches with the same
    people go on side by side, and a deletion of one of them waits for them.
    *deleted* are the ids a deletion names: the messages they stand for, as the
    ids of their edits, are looked up first, to be in that order too.

    *people* are held alone and *seen* people shared. Their locks have a prefix
    of their own, which no message id can write.
    """
    alone = set(external_ids)
    named = list(deleted)
    while named:
        # A message still awaited too: it may be coming in just now.
        named = [
            found for found in await _messages_of(session, ctx, account_id, named, waiting=True)
            if found not in alone
        ]
        alone.update(named)
    await session.execute(
        "select kazsocial_hold_ids(%s, %s, %s::text[], %s::text[], %s::text[], %s::text[])",
        (ctx.tenant_id, account_id, sorted(alone), list(people), list(shared), list(seen)),
    )


async def _messages_of(session, ctx, account_id, edit_ids, waiting=False) -> list[str]:
    """The messages that any of *edit_ids* stands for, in one order.

    A row with a reporter waits for its message: who wrote it is not yet known.
    It stands for nothing until then, unless *waiting* asks for it too.
    """
    rows = await session.fetch_all(
        "select distinct external_id from conv_edit_ids where tenant_id = %s "
        "and account_id = %s and edit_external_id = any(%s)"
        + ("" if waiting else " and external_user_id = ''"),
        (ctx.tenant_id, account_id, list(edit_ids)),
    )
    return sorted(str(row["external_id"]) for row in rows)


async def _note_deletion(
    session, ctx, account_id, external: str, subject: str, at: datetime,
    platform_at: datetime | None,
) -> None:
    """The one write of a deletion (0049): the later cutoff and platform time win.

    *platform_at* is None for this core's own erasing. A time is never later
    than the database's clock for content, which has no later cutoff.
    """
    clock = "least(%s::timestamptz, now())" if subject == "content" else "%s::timestamptz"
    # least() passes over a null, and an erasing has no platform time.
    said = "%s::timestamptz" if platform_at is None else clock
    await session.execute(
        f"select kazsocial_note_deletion(%s, %s, %s, %s, 'deleted', {clock}, {said})",
        (ctx.tenant_id, account_id, external, subject, at, platform_at),
    )


async def _tombstone(
    session, ctx, account_id, external_id: str, at: datetime | None, erasure: bool = False,
) -> int:
    """Record one content deletion; how many stored messages it cleared now.

    The database's triggers clear the words and close what quotes them. The
    time is the platform's, never later than the database's clock. The id of an
    edit stands for the message it changed. Each id is taken once: a sender who
    chooses ids can make two edits name each other.

    *erasure* marks this core's erasing of the account: it stays with this
    connection, where a deletion the platform said follows to the others.
    """
    seen, waiting, cleared = {external_id}, [external_id], 0
    while waiting:
        current = waiting.pop(0)
        if current != external_id:
            # A first report of that message may be coming in just now.
            await _hold_ids(session, ctx, account_id, (current,))
        cleared += int(await session.fetch_value(
            "select count(*) from conv_interactions where tenant_id = %s and account_id = %s "
            "and external_id = %s and deleted_on_network_at is null",
            (ctx.tenant_id, account_id, current),
        ) or 0)
        said = _time(at) or datetime.now(timezone.utc)
        await _note_deletion(
            session, ctx, account_id, current, "content", said, None if erasure else said)
        for found in await _messages_of(session, ctx, account_id, (current,)):
            if found not in seen:
                seen.add(found)
                waiting.append(found)
    return cleared


#: How long the id of an edit waits for a message that is not stored.
_EDIT_WAITS = "30 days"


async def _note_edit_id(session, ctx, account_id, report_id, edit_id, reporter: str) -> None:
    """Remember the id of an edit of *report_id*, and apply a deletion of it
    that arrived first. Ids only.

    *reporter* is who made the edit: another person's edit gives them no id to
    delete the message by. While the message is not stored its author is not
    known, so the row waits with the reporter's id until it is
    (``_meet_edit_ids``).
    """
    external = _identifier(report_id)[0]
    edit = _identifier(edit_id or "")[0]
    if not external or not edit or edit == external:
        return
    if await _stored_message(session, ctx, account_id, external) is None:
        if not reporter:
            return
        await session.execute(
            "delete from conv_edit_ids where tenant_id = %s and account_id = %s "
            "and external_user_id <> '' "
            "and not kazsocial_edit_kept(tenant_id, account_id, external_id, created_at)",
            (ctx.tenant_id, account_id),
        )
        await _keep_edit_id(session, ctx, account_id, edit, external, reporter)
        return
    author = await session.fetch_value(
        "select p.external_user_id from conv_interactions i join conv_people p "
        "on p.tenant_id = i.tenant_id and p.id = i.person_id "
        "where i.tenant_id = %s and i.account_id = %s and i.external_id = %s",
        (ctx.tenant_id, account_id, external),
    )
    if author is None or str(author) != reporter:
        return
    await _keep_edit_id(session, ctx, account_id, edit, external, "")
    await _apply_edit_deletion(session, ctx, account_id, edit, external)


async def _keep_edit_id(session, ctx, account_id, edit: str, external: str, reporter: str):
    await _keep_edit(session, ctx, account_id, edit, external, reporter, None)


async def _apply_edit_deletion(session, ctx, account_id, edit: str, external: str) -> None:
    """Delete the message where a deletion of its edit is already on record."""
    at = await session.fetch_value(
        "select network_at from conv_network_deletions where tenant_id = %s "
        "and account_id = %s and external_id = %s and subject = 'content'",
        (ctx.tenant_id, account_id, edit),
    )
    if at is not None:
        await _tombstone(session, ctx, account_id, external, at)


async def _meet_edit_ids(session, ctx, account_id, external: str, person_id) -> None:
    """The message is about to be stored: take the edit ids that waited for it.

    Those its own author reported now stand for it, and a deletion of one
    deletes it before its words are written. The others are dropped.
    """
    rows = await session.fetch_all(
        "select edit_external_id, external_user_id, "
        "created_at >= now() - %s::interval as fresh from conv_edit_ids "
        "where tenant_id = %s and account_id = %s and external_id = %s "
        "and external_user_id <> ''",
        (_EDIT_WAITS, ctx.tenant_id, account_id, external),
    )
    if not rows:
        return
    # A message with no person has no author to report an edit of it.
    author = "" if person_id is None else await session.fetch_value(
        "select external_user_id from conv_people where tenant_id = %s and id = %s",
        (ctx.tenant_id, person_id),
    )
    await session.execute(
        "delete from conv_edit_ids where tenant_id = %s and account_id = %s "
        # One that says when the words were withdrawn stays until it expires.
        "and external_id = %s and external_user_id <> '' and edited_at is null",
        (ctx.tenant_id, account_id, external),
    )
    edits = sorted({
        str(row["edit_external_id"]) for row in rows
        if row["edit_external_id"] and row["fresh"]
        and (author is None or str(row["external_user_id"]) == str(author))
    })
    for edit in edits:
        await _keep_edit_id(session, ctx, account_id, edit, external, "")
        await _apply_edit_deletion(session, ctx, account_id, edit, external)


async def _delete_reported(session, ctx, account_id, events) -> list[str]:
    """Write the reported deletions, in one order; the ids they name."""
    deletions = sorted(
        (_identifier(event.external_id)[0], event.occurred_at)
        for event in events if event.effect is EventEffect.DELETES
    )
    for external, at in deletions:
        await _tombstone(session, ctx, account_id, external, at)
    return [external for external, _at in deletions]


#: How long a failed-delivery report waits for a publication with its id.
_REPORT_KEPT = "30 days"


def _undelivered(events) -> list[tuple[str, str]]:
    """The ids reported undelivered, in one order, each with the platform's reason."""
    found: dict[str, str] = {}
    for event in events:
        if event.effect is EventEffect.DELIVERY_FAILED:
            external = _identifier(event.external_id)[0]
            if external:
                found.setdefault(external, _label(event.detail)[:500])
    return sorted(found.items())


async def _report_undelivered(session, ctx, account_id, events) -> None:
    """Keep each report; the database's triggers apply it to its publication.

    A repeat changes nothing. One for an id we never published is dropped
    after a while.
    """
    reports = _undelivered(events)
    if not reports:
        return
    await session.execute(
        "delete from conv_delivery_reports where tenant_id = %s and account_id = %s "
        "and reported_at < now() - %s::interval",
        (ctx.tenant_id, account_id, _REPORT_KEPT),
    )
    for external, reason in reports:
        await session.execute(
            "insert into conv_delivery_reports (id, tenant_id, account_id, external_id, reason) "
            "values (%s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, external_id) do nothing",
            (new_id(), ctx.tenant_id, account_id, external, reason),
        )


class _StoredId(str):
    """A person's id read from storage: used as it is, never cleaned again."""


def _deleted_by(events) -> list[str]:
    """The ids the reported deletions name."""
    return [
        _identifier(event.external_id)[0] for event in events
        if event.effect is EventEffect.DELETES
    ]


def _held_by(events) -> list[str]:
    """The ids an event names that another writer may be writing now."""
    return [
        _identifier(event.external_id)[0] for event in events
        if event.effect in (EventEffect.DELETES, EventEffect.DELIVERY_FAILED)
    ]


def _people_deleted(events) -> list[str]:
    """The people whose row a report changes: held alone."""
    changes = (EventEffect.DELETES_PERSON, EventEffect.BLOCKS, EventEffect.UNBLOCKS)
    return [
        _identifier(event.external_user_id)[0] for event in events
        if event.effect in changes
    ]


async def _delete_people(session, ctx, account_id, events) -> None:
    """Write the reported deletions of people; the database's triggers erase.

    A report no newer than one already recorded changes nothing: it is the one
    already honoured, delivered again. Its time is the platform's own, so that
    it compares with the times of the platform's messages.
    """
    people = []
    for event in events:
        if event.effect is not EventEffect.DELETES_PERSON:
            continue
        external = event.external_user_id
        # Only an erasing hands over a stored id: its tombstone is its own.
        erasure = isinstance(external, _StoredId)
        external = (
            str(external) if isinstance(external, _StoredId) else _identifier(external)[0]
        )
        if not external:
            logger.warning("A %s event named nobody.", event.effect.value)
            continue
        people.append(
            (external, _time(event.occurred_at) or datetime.now(timezone.utc), erasure))
    for external, at, erasure in sorted(people, key=lambda item: item[:2]):
        await _note_deletion(
            session, ctx, account_id, external, "person", at, None if erasure else at)


async def _welcome_back(session, ctx, account_id, people, interactions) -> None:
    """A deleted person who writes after the deletion is a new person.

    The deletion is lifted for what comes after it. The old row keeps no name
    and, unless the person had opted out, gives up their network id, so a new
    row is made. An opted-out row is kept as it is: the opt-out stands.

    A block and a restriction stand too, whenever they were made: the new row
    starts with the old one's restriction, block and block time, and only a
    newer unblock clears the block.
    """
    latest: dict[str, datetime] = {}
    written = {item.person_id: _time(item.occurred_at) for item in interactions}
    for person, _bad in people:
        at = written.get(person.id)
        if at is not None:
            latest[person.external_user_id] = max(at, latest.get(person.external_user_id, at))
    for external, at in sorted(latest.items()):
        # One statement: nothing is read into the process that a fault could leave unsaid.
        await session.execute(
            "with back as (update conv_network_deletions set lifted_at = now() "
            "where tenant_id = %s and account_id = %s and external_id = %s "
            "and subject = 'person' and kind = 'deleted' and lifted_at is null "
            "and network_at < %s returning external_id), "
            "moved as (update conv_people p set external_user_id = 'gone:' || p.id::text "
            "from back where p.tenant_id = %s and p.account_id = %s "
            "and p.external_user_id = back.external_id and not (%s = any (p.tags)) "
            "returning back.external_id, p.network, p.blocked_us, p.block_changed_at, "
            "p.restricted) "
            "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
            "handle, display_name, first_seen, last_seen, blocked_us, block_changed_at, "
            "restricted) "
            "select gen_random_uuid(), %s, %s, network, external_id, '', '', "
            "least(%s::timestamptz, now()), least(%s::timestamptz, now()), "
            "blocked_us, block_changed_at, restricted from moved "
            "where block_changed_at is not null or restricted",
            (ctx.tenant_id, account_id, external, at,
             ctx.tenant_id, account_id, _OPTED_OUT,
             ctx.tenant_id, account_id, at, at),
        )


def _blocking(events) -> list[tuple[str, bool, datetime, PlatformEvent]]:
    """The blocks and unblocks to apply, ordered by person.

    One that names nobody is dropped. A block with no readable time counts as
    now; an unblock with none clears nothing.
    """
    found = []
    for event in events:
        if event.effect not in (EventEffect.BLOCKS, EventEffect.UNBLOCKS):
            continue
        blocked = event.effect is EventEffect.BLOCKS
        external, unreadable = _identifier(event.external_user_id)
        at = _time(event.occurred_at)
        if at is None and blocked:
            at = datetime.now(timezone.utc)
        if not external or at is None or (unreadable and not blocked):
            logger.warning("A %s event could not be applied.", event.effect.value)
            continue
        found.append((external, blocked, at, event))
    return sorted(found, key=lambda item: (item[0], item[2], item[1]))


async def _apply_block(session, ctx, account_id, network: str, item) -> None:
    """One block or unblock. The newer time wins; a block wins a tie.

    A person not seen before is stored, so that a later message or an older
    event does not undo this one.
    """
    external, blocked, at, event = item
    stale, about = _stale(ctx, account_id, external, _time(event.occurred_at))
    await session.execute(
        "insert into conv_people (id, tenant_id, account_id, network, external_user_id, "
        "handle, display_name, first_seen, last_seen) "
        "values (%s, %s, %s, %s, %s, "
        f"case when {stale} then '' else %s end, case when {stale} then '' else %s end, "
        "least(%s::timestamptz, now()), least(%s::timestamptz, now())) "
        "on conflict (tenant_id, account_id, external_user_id) do nothing",
        (new_id(), ctx.tenant_id, account_id, network, external,
         *about, _label(event.handle) or external, *about, _label(event.display_name), at, at),
    )
    older = "<=" if blocked else "<"
    await session.execute(
        "update conv_people set blocked_us = %s, "
        "block_changed_at = least(%s::timestamptz, now()) "
        "where tenant_id = %s and account_id = %s and external_user_id = %s "
        f"and (block_changed_at is null or block_changed_at {older} "
        "least(%s::timestamptz, now()))",
        (blocked, at, ctx.tenant_id, account_id, external, at),
    )


async def apply_events(adapter, ctx, account_id, events: tuple[PlatformEvent, ...]) -> None:
    async def work(session):
        network = await session.fetch_value(
            "select network from conv_accounts where tenant_id = %s and id = %s for share",
            (ctx.tenant_id, account_id),
        )
        if network is None:
            raise _missing("account")
        await _hold_ids(
            session, ctx, account_id, _held_by(events), deleted=_deleted_by(events),
            people=_people_deleted(events))
        await _delete_reported(session, ctx, account_id, events)
        await _delete_people(session, ctx, account_id, events)
        await _report_undelivered(session, ctx, account_id, events)
        for item in _blocking(events):
            await _apply_block(session, ctx, account_id, str(network), item)

    await _db(adapter).transaction(ctx, work)


async def mark_content_deleted(adapter, ctx, account_id, external_id: str, at: datetime) -> int:
    external_id = _identifier(external_id)[0]

    async def work(session):
        await _lock_account(session, ctx, account_id, "share")
        await _hold_ids(session, ctx, account_id, (external_id,), deleted=(external_id,))
        return await _tombstone(session, ctx, account_id, external_id, at)

    return await _db(adapter).transaction(ctx, work)


async def _keep_reply_token(session, ctx, account_id, interaction_id, token) -> None:
    """The first token a message came with. A redelivery brings back no used one.

    One that arrived expired is kept empty, so that the send can say so.
    """
    ends = _time(token.expires_at)
    if ends is None:
        return
    await session.execute(
        "insert into conv_reply_tokens "
        "(id, tenant_id, account_id, interaction_id, state, sealed, expires_at) "
        "select %s, %s, %s, %s, "
        "case when %s::timestamptz > clock_timestamp() then 'held' else 'expired' end, "
        "case when %s::timestamptz > clock_timestamp() then %s::bytea end, "
        "least(%s::timestamptz, clock_timestamp() + %s::interval) "
        "on conflict (tenant_id, interaction_id) do nothing",
        (token.id, ctx.tenant_id, account_id, interaction_id, ends, ends, token.sealed,
         ends, REPLY_TOKEN_MAX_AGE),
    )


async def take_reply_token(adapter, ctx, account_id, interaction_id, opener) -> ReplyToken:
    async def work(session):
        row = await session.fetch_one(
            "select id, state, sealed, expires_at <= clock_timestamp() as ended "
            "from conv_reply_tokens where tenant_id = %s and account_id = %s "
            "and interaction_id = %s for update",
            (ctx.tenant_id, account_id, interaction_id),
        )
        if row is None:
            return NO_REPLY_TOKEN
        if row["state"] == "erased":
            return ReplyToken(ReplyTokenState.ERASED)
        if row["state"] == "used":
            return ReplyToken(ReplyTokenState.SPENT)
        if row["state"] == "held" and not row["ended"]:
            value = await opener(row["id"], bytes(row["sealed"]))
            after, found = "used", ReplyToken(ReplyTokenState.READY, value)
        else:
            after, found = "expired", ReplyToken(ReplyTokenState.EXPIRED)
        await session.execute(
            "update conv_reply_tokens set state = %s, sealed = null "
            "where tenant_id = %s and id = %s and state = 'held'",
            (after, ctx.tenant_id, row["id"]),
        )
        return found

    return await _db(adapter).transaction(ctx, work)


async def advance_intake(
    adapter, ctx, cursor: IntakeCursor, interactions: tuple[Interaction, ...],
    *, people: tuple[NetworkPerson, ...] = (), conversations: tuple[Conversation, ...] = (),
    events: tuple[PlatformEvent, ...] = (), reply_tokens: tuple[SealedReplyToken, ...] = (),
    edit_ids=None,
):
    """Store the events, people, threads, interactions, pending work and cursor.

    All of it is one transaction: a failure at any step stores none of it.
    Each interaction names the cursor's account, that account's network, the
    port's own visibility type and a registered kind. Anything else is
    refused before a row is written. People and threads are written in one
    fixed order (external id), so two workers holding the same batch in
    another order cannot deadlock.
    """

    edit_ids = edit_ids or {}

    async def work(session):
        account = await session.fetch_one(
            "select network, status, kazsocial_platform_noted(tenant_id, id, null) as noted "
            "from conv_accounts where tenant_id = %s and id = %s for share",
            (ctx.tenant_id, cursor.account_id),
        )
        if account is None:
            raise _missing("account")
        account_network = str(account["network"])
        # The same transaction that writes rechecks the account and its module
        # and option, under the account's lock: a removal that commits first wins.
        # One that needs signing in is still delivered to; its work waits.
        if account["noted"] or str(account["status"]) not in (
            AccountStatus.CONNECTED.value, AccountStatus.NEEDS_REAUTH.value,
        ):
            raise PolicyRefused(
                "The account is not connected. الحساب غير متصل.",
                policy_id="runtime.intake",
            )
        from kazsocial.modules.profiles.ports import module_of, operation_open_in

        module_id = module_of(getattr(adapter, "registries", None), account_network)
        if module_id is None or not await operation_open_in(
            session, ctx, module_id, account_network,
        ):
            raise PolicyRefused(
                "The network's module or option is off. وحدة الشبكة أو خيارها متوقف.",
                policy_id="runtime.intake",
            )
        for item in interactions:
            _check_interaction(
                getattr(adapter, "registries", None), cursor.account_id,
                account_network, item,
            )
        await _hold_ids(session, ctx, cursor.account_id, (
            *_held_by(events),
            *(_identifier(item.external_id)[0] for item in interactions),
            *(
                _identifier(edit_ids[item.id])[0] for item in interactions
                if item.id in edit_ids
            ),
        ), shared=_answered(interactions), deleted=_deleted_by(events),
            people=_people_deleted(events),
            seen=[_identifier(person.external_user_id)[0] for person in people])
        await _delete_reported(session, ctx, cursor.account_id, events)
        await _delete_people(session, ctx, cursor.account_id, events)
        await _report_undelivered(session, ctx, cursor.account_id, events)
        cleaned_people = [_clean_person(person) for person in people]
        # An empty id names nobody: no person, name or handle is stored for it.
        nobody = {person.id for person, _bad in cleaned_people if not person.external_user_id}
        cleaned_people = [pair for pair in cleaned_people if pair[0].id not in nobody]
        # The platform's own time, before a missing one is filled with now.
        seen = {person.id: _time(person.last_seen) for person in people}
        cleaned_threads = [_clean_conversation(thread) for thread in conversations]
        unreadable = {
            found.id for found, bad in (*cleaned_people, *cleaned_threads) if bad
        }
        await _welcome_back(session, ctx, cursor.account_id, cleaned_people, interactions)
        blocks = _blocking(events)
        person_ids = {}
        for external in sorted(
            {person.external_user_id for person, _bad in cleaned_people}
            | {item[0] for item in blocks}
        ):
            for person, _bad in cleaned_people:
                if person.external_user_id == external:
                    person_ids[person.id] = await _observe_person(
                        session, ctx, person, seen.get(person.id),
                    )
            for item in blocks:
                if item[0] == external:
                    await _apply_block(
                        session, ctx, cursor.account_id, account_network, item,
                    )
        # Before the messages are stored, on the words as they arrived.
        # Only a public report can be of the wrong visibility for its kind.
        private_kinds = set()
        if any(item.visibility is Visibility.PUBLIC for item in interactions):
            private_kinds = {
                row["kind"] for row in await session.fetch_all(
                    "select kind from conv_private_kinds", (),
                )
            }
        external_of = {person.id: person.external_user_id for person, _bad in cleaned_people}

        async def person_of(item):
            if item.person_id in nobody:
                return None
            return person_ids.get(item.person_id, item.person_id)

        # A request to stop with no author tags nobody. Its own message is kept
        # and gets no work, so it is not answered.
        unanswerable = {
            report.id for report in await _record_opt_outs(
                session, ctx, cursor.account_id, interactions, private_kinds,
                lambda item: external_of.get(item.person_id), person_of,
            )
        }
        # A thread keeps its visibility. A report of the other one is not stored
        # and moves nothing of the thread.
        conversation_ids, thread_visibility = {}, {}
        for thread, _bad in sorted(cleaned_threads, key=lambda pair: pair[0].external_id):
            row = await session.fetch_one(
                "select id, visibility from conv_threads "
                "where tenant_id = %s and account_id = %s and external_id = %s",
                (ctx.tenant_id, thread.account_id, thread.external_id),
            )
            if row is None or row["visibility"] == thread.visibility.value:
                found_id = await _upsert_conversation(session, ctx, thread)
                row = await session.fetch_one(
                    "select id, visibility from conv_threads "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, found_id),
                )
            conversation_ids[thread.id] = ConversationId(row["id"])
            thread_visibility[thread.id] = row["visibility"]
        refused = 0
        tokens = {token.interaction_id: token for token in reply_tokens}
        stored: list[InteractionId] = []
        immediate: bool | None = None
        for item in interactions:
            item, bad = _clean_interaction(item)
            thread_is = thread_visibility.get(item.conversation_id)
            if item.person_id in unreadable or item.conversation_id in unreadable:
                item, bad = replace(item, text=""), True
            item = replace(
                item,
                person_id=None if item.person_id in nobody else person_ids.get(
                    item.person_id, item.person_id),
                conversation_id=conversation_ids.get(
                    item.conversation_id, item.conversation_id,
                ),
            )
            if item.unreadable:
                item = replace(item, text="", language=None)
            if item.edited_at is not None:
                editor = external_of.get(item.person_id) or next(
                    (external_of.get(old) for old, new in person_ids.items()
                     if new == item.person_id), None,
                )
                await _note_edit_id(
                    session, ctx, item.account_id, item.external_id, edit_ids.get(item.id),
                    editor or "",
                )
                edited = await _apply_edit(
                    session, ctx, item, bad, tokens.get(item.id), immediate,
                )
                if edited is not None:
                    stored.append(edited)
                    if item.id in unanswerable:
                        await session.execute(
                            "update conv_intake_work set status = 'cancelled', "
                            "claimed_at = null, claim_token = null, claim_expires_at = null, "
                            "next_attempt_at = null, last_error = %s "
                            "where tenant_id = %s and interaction_id = %s "
                            "and status <> 'done' "
                            # Not where the edit itself was not taken.
                            "and exists (select 1 from conv_interactions "
                            "where tenant_id = %s and id = %s and edited_at = %s)",
                            (_UNNAMED_STOP, ctx.tenant_id, edited,
                             ctx.tenant_id, edited, item.edited_at),
                        )
                    continue
                # Not stored yet, and it may be refused below: when its words
                # changed is kept all the same, for the original.
                if editor:
                    await _keep_edit(
                        session, ctx, item.account_id, "", item.external_id, editor,
                        item.edited_at)
            # The database would refuse the whole batch for it, every time.
            if (thread_is is not None and thread_is != item.visibility.value) or (
                item.visibility is not Visibility.PRIVATE and item.kind in private_kinds
            ):
                refused += 1
                continue
            text, expires, immediate = await _retained_private(session, ctx, item, immediate)
            await _meet_edit_ids(
                session, ctx, item.account_id, item.external_id, item.person_id)
            await session.execute(
                "insert into conv_interactions (id, tenant_id, account_id, network, kind, "
                "external_id, visibility, occurred_at, received_at, person_id, conversation_id, "
                "text, consent_record_id, text_expires_at, language, in_reply_to_external_id, "
                "edited_at, text_digest, unreadable, has_attachment) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "%s, %s) "
                "on conflict (tenant_id, account_id, external_id) do nothing",
                (
                    item.id, ctx.tenant_id, item.account_id, str(item.network), item.kind,
                    item.external_id, item.visibility.value, item.occurred_at, item.received_at,
                    item.person_id, item.conversation_id, text, item.consent_record_id,
                    expires, item.language, item.in_reply_to_external_id, item.edited_at,
                    _word_digest(text), item.unreadable, item.has_attachment,
                ),
            )
            row = await session.fetch_one(
                "select id, deleted_on_network_at, kind, visibility from conv_interactions "
                "where tenant_id = %s and account_id = %s and external_id = %s",
                (ctx.tenant_id, item.account_id, item.external_id),
            )
            if row is None:
                raise _missing("interaction")
            found = InteractionId(row["id"])
            stored.append(found)
            # An unreadable item is on record and nothing is drafted from it;
            # nor from one the network deleted before it arrived.
            status, reason = ("failed", "unreadable_item") if bad else ("pending", "")
            if item.unreadable:
                # Nothing to answer: no flow runs and no model is given it.
                status, reason = "cancelled", _UNREADABLE
            if item.id in unanswerable:
                status, reason = "cancelled", _UNNAMED_STOP
            if row["deleted_on_network_at"] is not None:
                status, reason = "cancelled", "the content was deleted on its network"
            elif not bad and item.id in tokens and _same_message(row, item):
                await _keep_reply_token(session, ctx, item.account_id, found, tokens[item.id])
            await session.execute(
                "insert into conv_intake_work "
                "(id, tenant_id, account_id, interaction_id, status, queued_at, last_error) "
                "values (%s, %s, %s, %s, %s, clock_timestamp(), %s) "
                "on conflict (tenant_id, interaction_id) do nothing",
                (
                    new_id(), ctx.tenant_id, item.account_id, found, status, reason,
                ),
            )
        stored_cursor = (
            replace(cursor, last_error_code="thread_visibility") if refused else cursor
        )
        await session.execute(
            "insert into conv_intake_cursors (id, tenant_id, account_id, stream, cursor, "
            "last_polled_at, last_error_code, receive_via) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, stream) do update set "
            "cursor = excluded.cursor, last_polled_at = excluded.last_polled_at, "
            "last_error_code = excluded.last_error_code, receive_via = excluded.receive_via",
            (
                cursor.id, ctx.tenant_id, cursor.account_id, cursor.stream,
                None if cursor.cursor is None else _clean(str(cursor.cursor)),
                cursor.last_polled_at, stored_cursor.last_error_code, cursor.receive_via.value,
            ),
        )
        return IntakeBatch(
            cursor=stored_cursor, interaction_ids=tuple(stored), refused=refused,
        )

    return await _db(adapter).transaction(ctx, work)


async def claim_intake_work(
    adapter, ctx, account_id, skip: tuple[InteractionId, ...], *, lease_s: float = 60.0,
):
    """One due row, held under a new token until the lease ends. None when nothing is due."""

    async def work(session):
        token = new_id()
        sql = (
            "update conv_intake_work as work set status = 'claimed', "
            # Still held by the last holder: it ended without giving the work back.
            "cut_off = work.cut_off + (work.status = 'claimed')::int, "
            "claimed_at = clock_timestamp(), claim_token = %s, "
            "claim_expires_at = clock_timestamp() + make_interval(secs => %s), "
            "next_attempt_at = null, again = false, claimed_revision = ("
            "select i.revision from conv_interactions i "
            "where i.tenant_id = work.tenant_id and i.id = work.interaction_id) "
            "where work.id = ("
            "select id from conv_intake_work where tenant_id = %s and account_id = %s "
            "and ((status = 'pending' and (next_attempt_at is null "
            "or next_attempt_at <= clock_timestamp())) "
            "or (status = 'claimed' and claim_expires_at <= clock_timestamp())) "
        )
        params: list[object] = [token, lease_s, ctx.tenant_id, account_id]
        if skip:
            sql += "and not (interaction_id = any(%s)) "
            params.append([item for item in skip])
        sql += (
            "order by coalesce(next_attempt_at, queued_at), id "
            "for update skip locked limit 1) "
            "returning interaction_id, claim_token, claim_expires_at, attempts, cut_off"
        )
        row = await session.fetch_one(sql, tuple(params))
        if row is None:
            return None
        return IntakeClaim(
            interaction_id=InteractionId(row["interaction_id"]),
            token=row["claim_token"], expires_at=row["claim_expires_at"],
            attempts=int(row["attempts"]), cut_off=int(row["cut_off"]),
        )

    return await _db(adapter).transaction(ctx, work)


async def renew_intake_work(adapter, ctx, claim: IntakeClaim, *, lease_s: float = 60.0) -> bool:
    """Extend the lease of a claim this token still holds and that has not expired."""

    async def work(session):
        row = await session.fetch_one(
            "update conv_intake_work set claim_expires_at = "
            "clock_timestamp() + make_interval(secs => %s) "
            "where tenant_id = %s and interaction_id = %s and claim_token = %s "
            "and status = 'claimed' and claim_expires_at > clock_timestamp() returning id",
            (lease_s, ctx.tenant_id, claim.interaction_id, claim.token),
        )
        return row is not None

    return await _db(adapter).transaction(ctx, work)


async def finish_intake_work(adapter, ctx, claim: IntakeClaim) -> bool:
    """Mark the claimed row done, only while this token holds it, and release its text."""

    async def work(session):
        # The message first, then its work: the order an edit takes them in.
        await session.execute(
            "select 1 from conv_interactions where tenant_id = %s and id = %s for update",
            (ctx.tenant_id, claim.interaction_id),
        )
        row = await session.fetch_one(
            # Edited while it was claimed: it runs again, now that nothing runs.
            "update conv_intake_work set status = case when again then 'pending' "
            "else 'done' end, again = false, cut_off = 0, claimed_at = null, "
            "claim_token = null, claim_expires_at = null, next_attempt_at = null "
            "where tenant_id = %s and interaction_id = %s and claim_token = %s "
            "and status = 'claimed' returning id",
            (ctx.tenant_id, claim.interaction_id, claim.token),
        )
        if row is not None:
            # Kept when the words were edited meanwhile and are still to be answered.
            await session.execute(
                "select kazsocial_release_interaction_text(%s, %s)",
                (ctx.tenant_id, claim.interaction_id),
            )
        return row is not None

    return await _db(adapter).transaction(ctx, work)


async def release_intake_work(
    adapter, ctx, claim: IntakeClaim, *, retry: bool = True, error: str = "",
    keep: bool = False, not_before: datetime | None = None,
) -> IntakeWorkStatus | None:
    """Give the claimed row back, only while this token holds it.

    A retry waits 1, 2, 4, ... seconds and ends failed after the last attempt.
    Without a retry the row is pending at once and the attempt is not counted.
    With *keep* a read failed, so the attempts stay exactly as they were: the
    delay grows by a number of its own and never ends the work.
    """

    async def work(session):
        row = await session.fetch_one(
            "select attempts, unread_tries, again from conv_intake_work where tenant_id = %s "
            "and interaction_id = %s and claim_token = %s and status = 'claimed' for update",
            (ctx.tenant_id, claim.interaction_id, claim.token),
        )
        if row is None:
            return None
        attempts, unread = int(row["attempts"]), int(row["unread_tries"])
        if retry and keep:
            unread += 1
            # The bound keeps the power of two a number after a long outage.
            status, delay = IntakeWorkStatus.PENDING, _intake_retry_delay(min(unread, 32))
        elif retry:
            attempts, unread = attempts + 1, 0
            if attempts >= _INTAKE_MAX_ATTEMPTS:
                status, delay = IntakeWorkStatus.FAILED, None
            else:
                status, delay = IntakeWorkStatus.PENDING, _intake_retry_delay(attempts)
        else:
            status, delay = IntakeWorkStatus.PENDING, 0.0
        if row["again"]:
            # Edited while it was claimed: the new words start afresh, at once.
            status, attempts, unread, delay = IntakeWorkStatus.PENDING, 0, 0, None
        await session.execute(
            "update conv_intake_work set status = %s, attempts = %s, unread_tries = %s, "
            "again = false, cut_off = 0, claimed_at = null, "
            "claim_token = null, claim_expires_at = null, "
            "next_attempt_at = case when %s::float8 is null then null "
            "else greatest(clock_timestamp() + make_interval(secs => %s::float8), "
            "%s::timestamptz) end, "
            "last_error = %s where tenant_id = %s and interaction_id = %s "
            "and claim_token = %s and status = 'claimed'",
            (status.value, attempts, unread, delay, delay,
             not_before if keep and not row["again"] else None, error, ctx.tenant_id,
             claim.interaction_id, claim.token),
        )
        return status

    return await _db(adapter).transaction(ctx, work)


async def due_intake_accounts(adapter, ctx) -> tuple[ConnectedAccountId, ...]:
    """Accounts with pending work that is due now, or a claim whose lease ended."""

    async def work(session):
        rows = await session.fetch_all(
            "select distinct account_id from conv_intake_work where tenant_id = %s "
            "and ((status = 'pending' "
            "and coalesce(next_attempt_at, queued_at) <= clock_timestamp()) "
            "or (status = 'claimed' and claim_expires_at <= clock_timestamp()))",
            (ctx.tenant_id,),
        )
        return tuple(ConnectedAccountId(row["account_id"]) for row in rows)

    return await _db(adapter).transaction(ctx, work)


async def next_intake_work_at(adapter, ctx) -> datetime | None:
    """When the earliest stored retry or claim lease is due, or None."""

    async def work(session):
        return await session.fetch_value(
            "select min(case when status = 'pending' "
            "then coalesce(next_attempt_at, queued_at) else claim_expires_at end) "
            "from conv_intake_work where tenant_id = %s and status in ('pending', 'claimed')",
            (ctx.tenant_id,),
        )

    return await _db(adapter).transaction(ctx, work)


async def clear_expired_private_text(adapter, ctx) -> int:
    async def work(session):
        found = await session.fetch_value(
            "select kazsocial_clear_expired_private_text(%s)", (ctx.tenant_id,),
        )
        await session.execute(
            "update conv_reply_tokens set state = 'expired', sealed = null "
            "where tenant_id = %s and state = 'held' and expires_at <= clock_timestamp()",
            (ctx.tenant_id,),
        )
        await session.execute(
            "delete from conv_delivery_reports where tenant_id = %s "
            "and reported_at < now() - %s::interval",
            (ctx.tenant_id, _REPORT_KEPT),
        )
        await session.execute(
            "delete from conv_opt_out_reports where tenant_id = %s "
            "and reported_at < now() - %s::interval",
            (ctx.tenant_id, _REPORT_KEPT),
        )
        await session.execute(
            "delete from conv_edit_ids where tenant_id = %s "
            "and external_user_id <> '' "
            "and not kazsocial_edit_kept(tenant_id, account_id, external_id, created_at)",
            (ctx.tenant_id,),
        )
        return int(found or 0)

    return await _db(adapter).transaction(ctx, work)


async def release_interaction_text(adapter, ctx, interaction_id: InteractionId) -> None:
    async def work(session):
        await session.execute(
            "select kazsocial_release_interaction_text(%s, %s)",
            (ctx.tenant_id, interaction_id),
        )

    await _db(adapter).transaction(ctx, work)


async def claim_due_polls(
    store, ctx, intervals, lease_s: float, limit: int,
) -> tuple[tuple, float | None]:
    """Claim up to *limit* connected accounts whose poll is due, by the database's clock.

    *intervals* maps each polled network to its seconds between polls. A claim
    sets the next poll that far off before the platform is asked, so a worker
    that dies, or whose last write fails, does not have it asked sooner.
    ``finish_poll`` sets the real time.

    Returns ``(account_id, network, token, failures)`` for each, and the seconds
    until the next one is due, or None when the organisation has none.
    """
    wanted = [str(network) for network in intervals]

    async def work(session):
        unscheduled = await session.fetch_all(
            "select a.id from conv_accounts a where a.tenant_id = %s "
            "and a.status = 'connected' and a.network = any (%s) and not exists ("
            "select 1 from conv_poll_schedule s "
            "where s.tenant_id = a.tenant_id and s.account_id = a.id)",
            (ctx.tenant_id, wanted),
        )
        for row in unscheduled:
            await session.execute(
                "insert into conv_poll_schedule (id, tenant_id, account_id, next_poll_at) "
                "values (%s, %s, %s, clock_timestamp()) "
                "on conflict (tenant_id, account_id) do nothing",
                (new_id(), ctx.tenant_id, row["id"]),
            )
        due = await session.fetch_all(
            "select s.id, s.account_id, s.failures, a.network from conv_poll_schedule s "
            "join conv_accounts a on a.tenant_id = s.tenant_id and a.id = s.account_id "
            "where s.tenant_id = %s and a.status = 'connected' and a.network = any (%s) "
            "and s.next_poll_at <= clock_timestamp() "
            "and (s.claim_expires_at is null or s.claim_expires_at <= clock_timestamp()) "
            "order by s.next_poll_at, s.account_id limit %s for update of s skip locked",
            (ctx.tenant_id, wanted, int(limit)),
        )
        claimed = []
        for row in due:
            token = new_id()
            await session.execute(
                "update conv_poll_schedule set claim_id = %s, "
                "claim_expires_at = clock_timestamp() + %s * interval '1 second', "
                "next_poll_at = clock_timestamp() + %s * interval '1 second' "
                "where tenant_id = %s and id = %s",
                (token, float(lease_s), float(intervals[row["network"]]), ctx.tenant_id, row["id"]),
            )
            claimed.append((row["account_id"], row["network"], token, row["failures"]))
        due_in = await session.fetch_value(
            "select extract(epoch from min(greatest(s.next_poll_at, s.claim_expires_at)) "
            "- clock_timestamp()) from conv_poll_schedule s "
            "join conv_accounts a on a.tenant_id = s.tenant_id and a.id = s.account_id "
            "where s.tenant_id = %s and a.status = 'connected' and a.network = any (%s)",
            (ctx.tenant_id, wanted),
        )
        return tuple(claimed), None if due_in is None else float(due_in)

    return await _db(store).transaction(ctx, work)


async def renew_poll(store, ctx, account_id, token, lease_s: float) -> bool:
    """Keep a claim for a held connection. False when it is no longer this one."""

    async def work(session):
        return await session.fetch_value(
            "update conv_poll_schedule set "
            "claim_expires_at = clock_timestamp() + %s * interval '1 second' "
            "where tenant_id = %s and account_id = %s and claim_id = %s returning id",
            (float(lease_s), ctx.tenant_id, account_id, token),
        ) is not None

    return await _db(store).transaction(ctx, work)


async def finish_poll(store, ctx, account_id, token, delay_s: float, failed: bool) -> None:
    """Set the account's next poll and give the claim back, if it is still this one."""

    async def work(session):
        await session.execute(
            "update conv_poll_schedule set claim_id = null, claim_expires_at = null, "
            "next_poll_at = clock_timestamp() + %s * interval '1 second', "
            "failures = case when %s then least(failures + 1, 1000) else 0 end "
            "where tenant_id = %s and account_id = %s and claim_id = %s",
            (float(delay_s), failed, ctx.tenant_id, account_id, token),
        )

    await _db(store).transaction(ctx, work)
