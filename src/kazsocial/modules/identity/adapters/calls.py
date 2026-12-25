"""One database call of the identity stores, with the database's refusals said plainly."""

from __future__ import annotations

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused

_REFUSALS = {
    "KZ002": (
        "identity.not_found",
        "What was named does not exist, or cannot be used. المطلوب غير موجود أو لا يمكن استخدامه.",
    ),
    "KZ003": ("identity.already_there", "That is already there. هذا موجود بالفعل."),
}


def missing() -> PolicyRefused:
    return PolicyRefused(_REFUSALS["KZ002"][1], policy_id=_REFUSALS["KZ002"][0])


def acting_member(ctx: Context, permission: str):
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted(permission)
    return ctx.actor.id


def database_of(adapter):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The store has no database. المخزن بلا قاعدة بيانات.")
    return found


async def run(adapter, sql: str, params: tuple, *, ctx: Context | None = None, many: bool = False):
    """One statement: rows when *many*, else the first row or None.

    With *ctx* the transaction is bound to its organisation; without, to none.
    A refusal carries no statement and no value.
    """

    async def work(session):
        if many:
            return await session.fetch_all(sql, params)
        return await session.fetch_one(sql, params)

    database = database_of(adapter)
    try:
        if ctx is None:
            return await database.dispatcher_transaction(work)
        return await database.transaction(ctx, work)
    except Exception as exc:
        state = getattr(exc, "sqlstate", None)
        if state == "42501":
            named = getattr(getattr(exc, "diag", None), "message_detail", None)
            raise NotPermitted(named or "identity") from None
        if state in _REFUSALS:
            raise PolicyRefused(_REFUSALS[state][1], policy_id=_REFUSALS[state][0]) from None
        raise


async def value(adapter, sql: str, params: tuple, *, ctx: Context | None = None):
    """The first column of the first row, or None."""
    row = await run(adapter, sql, params, ctx=ctx)
    return None if not row else next(iter(row.values()))
