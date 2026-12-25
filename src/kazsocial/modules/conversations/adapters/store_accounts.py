"""What an account names beyond its row's identity: the webhook address it is served by."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.modules.conversations.adapters import store_sql
from kazsocial.modules.conversations.ports import ConnectedAccount, ConnectedAccountId
from kazsocial.modules.storage.ports import RouteKind

_KIND = RouteKind.NETWORK_WEBHOOK.value


async def set_webhook_address(
    adapter, ctx: Context, account_id: ConnectedAccountId, digest: bytes | None,
) -> bytes | None:
    async def work(session):
        async def read(lock: str):
            row = await session.fetch_one(
                "select network, webhook_path_hash from conv_accounts "
                "where tenant_id = %s and id = %s" + lock,
                (ctx.tenant_id, account_id),
            )
            if row is None:
                raise store_sql._missing("account")
            found = row["webhook_path_hash"]
            return row, None if found is None else bytes(found)

        _seen, held = await read("")
        # One change of one address at a time, taken in one order, and before
        # the account's row: a join marks the other rows of an address it holds.
        for value in sorted({item for item in (held, digest) if item is not None}):
            await session.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"kazsocial-webhook:{ctx.tenant_id}:{value.hex()}",),
            )
        row, before = await read(" for update")
        if before != held:
            raise PolicyRefused(
                "The account's address changed meanwhile. Try again. "
                "تغيّر عنوان الحساب أثناء ذلك. أعد المحاولة.",
                policy_id="runtime.intake",
            )
        if digest is not None and digest != before:
            if not await session.fetch_value(
                "select kazsocial_tenant_route_exists(%s, %s, %s)",
                (ctx.tenant_id, _KIND, digest.hex()),
            ) or await session.fetch_value(
                "select 1 from conv_accounts where tenant_id = %s and webhook_path_hash = %s "
                "and network <> %s limit 1",
                (ctx.tenant_id, digest, row["network"]),
            ):
                raise PolicyRefused(
                    "That address does not serve this organisation's accounts of this "
                    "platform. هذا العنوان لا يخدم حسابات جهتك على هذه المنصة.",
                    policy_id="runtime.intake",
                )
        await session.execute(
            "update conv_accounts set webhook_path_hash = %s where tenant_id = %s and id = %s",
            (digest, ctx.tenant_id, account_id),
        )
        if before is not None and before != digest and not await session.fetch_value(
            "select 1 from conv_accounts where tenant_id = %s and webhook_path_hash = %s limit 1",
            (ctx.tenant_id, before),
        ):
            await session.execute(
                "select kazsocial_drop_tenant_route(%s, %s, %s)",
                (ctx.tenant_id, _KIND, before.hex()),
            )
        return before

    return await store_sql._db(adapter).transaction(ctx, work)


async def accounts_at_webhook(adapter, ctx: Context, digest: bytes) -> tuple[ConnectedAccount, ...]:
    async def work(session):
        rows = await session.fetch_all(
            # One row for a platform account: a closed one only while nothing
            # later is connected, for the deletions and stops it still honours.
            "select * from conv_accounts a where a.tenant_id = %s "
            "and a.webhook_path_hash = %s and (a.withdrawn_at is null or not exists ("
            "select 1 from conv_accounts o where o.tenant_id = a.tenant_id "
            "and o.network = a.network and o.external_id = a.external_id "
            "and (o.withdrawn_at is null or o.withdrawn_at > a.withdrawn_at))) "
            "order by a.connected_at, a.id",
            (ctx.tenant_id, digest),
        )
        return tuple(store_sql._account(row) for row in rows)

    return await store_sql._db(adapter).transaction(ctx, work)
