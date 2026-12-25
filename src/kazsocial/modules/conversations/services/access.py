"""Who may see and change what, and the audit line: one place for the staff's services."""

from __future__ import annotations

from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, NotWired, RefusedBeforeEffect

#: The member's right on the account row ``a``. Parameters: the member, the permission.
MAY = (
    "kazsocial_member_may(a.tenant_id, %s, %s, a.workspace_id, a.id, "
    "kazsocial_workspace_org_unit(a.tenant_id, a.workspace_id))"
)


def database_of(database, option_id: str):
    if database is None:
        raise NotWired(option_id)
    return database


def member_of(ctx: Context, permission: str) -> UUID:
    """The signed-in member. Nobody else reads or changes the staff's inbox."""
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted(permission)
    return ctx.actor.id


def missing(what: str) -> ConfigError:
    """The same words for a row that is not there and one the member may not see."""
    return ConfigError(f"The {what} is not stored. غير مخزن: {what}.")


def refused(reason: str, en: str, ar: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason=reason)


def changed() -> RefusedBeforeEffect:
    return refused(
        "changed", "Somebody else changed this first. Read it again.",
        "غيّره عضو آخر قبلك. اقرأه من جديد.",
    )


async def require(
    session, ctx: Context, account_id, what: str, see: tuple[str, ...],
    need: tuple[str, ...] = (),
) -> UUID | None:
    """The account's workspace, when the member holds *see* and *need* on it.

    Without *see*, or from another workspace, the row does not exist for them.
    """
    member = member_of(ctx, (need or see)[0])
    asked = (*see, *need)
    columns = ", ".join(f"{MAY} as p{index}" for index in range(len(asked)))
    params: list = []
    for permission in asked:
        params += [member, permission]
    row = await session.fetch_one(
        f"select a.workspace_id, {columns} from conv_accounts a "
        "where a.tenant_id = %s and a.id = %s",
        (*params, ctx.tenant_id, account_id),
    )
    if row is None or not all(row[f"p{index}"] is True for index in range(len(see))):
        raise missing(what)
    workspace = row["workspace_id"]
    if ctx.workspace_id is not None and workspace != ctx.workspace_id:
        raise missing(what)
    for index, permission in enumerate(need, start=len(see)):
        if row[f"p{index}"] is not True:
            raise NotPermitted(permission)
    return workspace


async def audit(
    session, ctx: Context, workspace_id, action: str, target_type: str, target_id,
) -> None:
    """One audit line in the caller's transaction: who, what and which row. No words."""
    await session.execute(
        "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
        (ctx.tenant_id, "member", ctx.actor.id, workspace_id, action, target_type,
         str(target_id), "{}", ctx.trace_id),
    )
