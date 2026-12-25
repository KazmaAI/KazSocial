"""Whether a person's memory may be used, as the database says."""

from __future__ import annotations

from kazsocial.kernel.context import Context


class MemoryConsent:
    """The consent the agent and the recall tool ask before they read memory."""

    def __init__(self, database) -> None:
        self._database = database

    async def granted(self, ctx: Context, person_id) -> bool:
        """True only for a grant in force for a person not forgotten."""

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_memory_may_use(%s, %s, false)", (ctx.tenant_id, person_id))

        return await self._database.transaction(ctx, work) is True
