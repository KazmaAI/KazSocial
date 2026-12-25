"""One transaction of the tenancy stores, with the database's refusals said plainly."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused

#: The refusals the functions of 0005_membership raise, as a policy id and a sentence.
_REFUSALS = {
    "KZ011": ("tenancy.version", "It changed since you read it. تغيّر بعد أن قرأته."),
    "KZ001": (
        "tenancy.last_administrator",
        "The last administrator stays. لا يمكن إزالة آخر مسؤول.",
    ),
    "KZ002": (
        "tenancy.not_found",
        "What was named does not exist, or cannot be used. المطلوب غير موجود أو لا يمكن استخدامه.",
    ),
    "KZ003": ("tenancy.already_there", "That is already there. هذا موجود بالفعل."),
    # 0012_lookalike_refusal: not the same as a taken name, which another name cures.
    "KZ004": (
        "tenancy.lookalike_address",
        "Another person has an address that reads like this one and is spelled differently. "
        "Use that person's address exactly as they spell it, or a different one. "
        "لشخص آخر عنوان يقرأ كهذا ويُكتب بشكل مختلف. "
        "استعمل عنوان ذلك الشخص كما يكتبه تماما، أو عنوانا آخر.",
    ),
    "KZ005": ("tenancy.builtin_role", "A built-in role is fixed. الدور المدمج ثابت."),
    "KZ006": ("tenancy.role_in_use", "That role is in use. هذا الدور مستخدم."),
    # 0014_organisation.
    "KZ007": ("tenancy.name_mismatch", "The name does not match. الاسم غير مطابق."),
    "KZ008": (
        "tenancy.still_holds",
        "Things are still there that must be removed first. ما زالت أشياء تلزم إزالتها أولًا.",
    ),
    "KZ009": (
        "tenancy.legal_hold",
        "A legal hold keeps this organisation. حجز قانوني يحفظ هذه الجهة.",
    ),
    "KZ010": ("tenancy.no_due_deletion", "No deletion is due. لا يوجد حذف حان موعده."),
}


def database_of(adapter):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The store has no database. المخزن بلا قاعدة بيانات.")
    return found


def acting_member(ctx: Context, permission: str):
    """The member making a change. Nothing else changes members, roles or grants."""
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted(permission)
    return ctx.actor.id


def refusal(exc: BaseException, permission: str) -> Exception | None:
    """The error to raise for a database refusal, or None for any other failure."""
    state = getattr(exc, "sqlstate", None)
    if state == "42501":
        named = getattr(getattr(exc, "diag", None), "message_detail", None)
        return NotPermitted(named or permission)
    found = _REFUSALS.get(state or "")
    if found is None:
        return None
    return PolicyRefused(found[1], policy_id=found[0])


async def change(adapter, ctx: Context, permission: str, work: Callable[..., Awaitable]):
    """Run *work* in one transaction. A refusal carries no statement and no value."""
    try:
        return await database_of(adapter).transaction(ctx, work)
    except Exception as exc:
        said = refusal(exc, permission)
        if said is None:
            raise
        raise said from None


async def read(adapter, ctx: Context, sql: str, params: tuple) -> list[dict[str, object]]:
    async def work(session):
        return await session.fetch_all(sql, params)

    return await database_of(adapter).transaction(ctx, work)


def missing() -> PolicyRefused:
    return PolicyRefused(_REFUSALS["KZ002"][1], policy_id=_REFUSALS["KZ002"][0])
