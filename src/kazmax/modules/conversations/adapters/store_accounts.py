"""What an account names beyond its row's identity: the webhook address it is served by."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.modules.conversations.adapters import store_sql
from kazmax.modules.conversations.ports import ConnectedAccount, ConnectedAccountId


async def set_webhook_address(
    adapter, ctx: Context, account_id: ConnectedAccountId, digest: bytes | None,
) -> bytes | None:
    async def work(session):
        row = await session.fetch_one(
            "select webhook_path_hash from conv_accounts "
            "where tenant_id = %s and id = %s for update",
            (ctx.tenant_id, account_id),
        )
        if row is None:
            raise store_sql._missing("account")
        await session.execute(
            "update conv_accounts set webhook_path_hash = %s where tenant_id = %s and id = %s",
            (digest, ctx.tenant_id, account_id),
        )
        before = row["webhook_path_hash"]
        return None if before is None else bytes(before)

    return await store_sql._db(adapter).transaction(ctx, work)


async def accounts_at_webhook(adapter, ctx: Context, digest: bytes) -> tuple[ConnectedAccount, ...]:
    async def work(session):
        rows = await session.fetch_all(
            "select * from conv_accounts where tenant_id = %s and webhook_path_hash = %s "
            "order by connected_at, id",
            (ctx.tenant_id, digest),
        )
        return tuple(store_sql._account(row) for row in rows)

    return await store_sql._db(adapter).transaction(ctx, work)
