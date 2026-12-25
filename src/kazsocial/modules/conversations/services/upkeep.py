"""What the inbox does on its own: take in what arrived and bring back what was put off."""

from __future__ import annotations

from kazsocial.kernel.context import Context

#: An assigned item nobody changed for this long returns to the open queue.
OVERDUE_HOURS = 24
#: Interactions received longer ago than this are not added to the inbox.
_TAKE_DAYS = 30
_AT_ONCE = 500


class InboxUpkeep:
    """The periodic job's work, for one organisation. No member's rights are involved."""

    def __init__(self, database) -> None:
        self._database = database

    async def run_due(self, ctx: Context) -> int:
        """How many items were added or came back."""

        async def work(session):
            added = await session.execute(
                "insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, "
                "status, received_at) "
                "select gen_random_uuid(), i.tenant_id, i.account_id, i.id, 'open', i.received_at "
                "from conv_interactions i where i.tenant_id = %s "
                "and i.received_at > now() - make_interval(days => %s) "
                "and i.deleted_on_network_at is null and i.source_erased_at is null "
                "and not exists (select 1 from conv_inbox_items n "
                "where n.tenant_id = i.tenant_id and n.interaction_id = i.id) "
                "order by i.received_at limit %s "
                "on conflict (tenant_id, interaction_id) do nothing",
                (ctx.tenant_id, _TAKE_DAYS, _AT_ONCE),
            )
            woken = await session.execute(
                "update conv_inbox_items set snoozed_until = null, "
                "status = case when assignee_id is null then 'open' else 'assigned' end "
                "where tenant_id = %s and status = 'snoozed' and snoozed_until <= now()",
                (ctx.tenant_id,),
            )
            overdue = await session.execute(
                "update conv_inbox_items set status = 'open' where tenant_id = %s "
                "and status = 'assigned' and updated_at < now() - make_interval(hours => %s)",
                (ctx.tenant_id, OVERDUE_HOURS),
            )
            return (added or 0) + (woken or 0) + (overdue or 0)

        return await self._database.transaction(ctx, work)
