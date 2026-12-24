"""Who holds a platform account on this installation, and what reaches an account
for a report that names none."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.adapters import store_sql
from kazsocial.modules.conversations.ports import ConnectedAccountId, ReceivedInteraction


async def holds_account(adapter, ctx: Context, network: str, external_id: str) -> bool:
    async def work(session):
        return await session.fetch_value(
            "select 1 from conv_account_holders where tenant_id = %s "
            "and account_key = kazsocial_account_key(%s, %s) and not contested",
            (ctx.tenant_id, network, external_id),
        ) is not None

    return await store_sql._db(adapter).transaction(ctx, work)


async def contested_accounts(adapter) -> int:
    async def work(session):
        return int(await session.fetch_value("select kazsocial_contested_accounts()", ()))

    return await store_sql._db(adapter).dispatcher_transaction(work)


async def record_stop(
    adapter, ctx: Context, account_id: ConnectedAccountId,
    reports: tuple[ReceivedInteraction, ...],
) -> None:
    """Only that the sender asks to be left alone, by the common words.

    The organisation's own words are not read: whether one matched would tell it
    what was said to an account that may not be its own. No name, handle, edit
    id or row about a message is kept.
    """

    async def work(session):
        network = await session.fetch_value(
            "select network from conv_accounts where tenant_id = %s and id = %s for share",
            (ctx.tenant_id, account_id),
        )
        if network is None:
            raise store_sql._missing("account")
        private_kinds = {
            row["kind"] for row in await session.fetch_all(
                "select kind from conv_private_kinds", (),
            )
        }
        asked, _early = await store_sql._asked_to_stop(
            session, ctx, account_id, reports, (), private_kinds)
        senders = sorted(
            {store_sql._identifier(report.external_user_id)[0] for report in asked} - {""})
        for external in senders:
            await session.execute(
                "insert into conv_people (id, tenant_id, account_id, network, "
                "external_user_id, handle, display_name, first_seen, last_seen) "
                "values (%s, %s, %s, %s, %s, %s, '', now(), now()) "
                "on conflict (tenant_id, account_id, external_user_id) do nothing",
                (new_id(), ctx.tenant_id, account_id, str(network), external, external),
            )
            await session.execute(
                "update conv_people set tags = array_append(tags, %s) "
                "where tenant_id = %s and account_id = %s and external_user_id = %s "
                "and not (%s = any (tags))",
                (store_sql._OPTED_OUT, ctx.tenant_id, account_id, external,
                 store_sql._OPTED_OUT),
            )

    await store_sql._db(adapter).transaction(ctx, work)
