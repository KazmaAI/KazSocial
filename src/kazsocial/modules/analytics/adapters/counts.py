"""Numbers counted in the database, asked of the modules that own the rows."""

from __future__ import annotations

from datetime import datetime

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.modules.analytics.ports import CountsPort, DayCount


class PostgresCounts(Adapter, CountsPort):
    """``config["database"]``; each module counts its own rows through its SQL function."""

    option_id = "analytics.counts.postgres"

    async def counts(
        self, ctx: Context, start: datetime, end: datetime, time_zone: str
    ) -> tuple[DayCount, ...]:
        asked = (ctx.tenant_id, start, end, time_zone)

        async def work(session):
            return (
                await session.fetch_all("select * from kazsocial_message_counts(%s, %s, %s, %s)", asked),
                await session.fetch_all("select * from kazsocial_refusal_counts(%s, %s, %s, %s)", asked),
                await session.fetch_all("select * from kazsocial_model_costs(%s, %s, %s, %s)", asked),
            )

        messages, refusals, costs = await self.config["database"].transaction(ctx, work)
        out = [DayCount(r["workspace_id"], r["day"], r["metric"], int(r["value"])) for r in messages]
        out += [DayCount(r["workspace_id"], r["day"], f"refused.{r['reason']}", int(r["value"]))
                for r in refusals]
        for r in costs:
            for metric, column in (("cost_micros", "cost_micros"), ("cost_unknown_calls", "unknown_calls")):
                out.append(DayCount(r["workspace_id"], r["day"], metric, int(r[column]), r["currency"]))
        return tuple(out)
