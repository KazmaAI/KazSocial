"""The supervisor of background work."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import SupervisorPort, TaskInfo


class AsyncioSupervisor(Adapter, SupervisorPort):
    """Background task supervisor. Stub: every method raises NotWired.

    asyncio TaskGroup: named tasks, deadlines, restarts with backoff, bounded cancellation; a task that
    dies raises an alert instead of vanishing.
    """

    option_id = "jobs.supervisor.asyncio"

    async def spawn(
        self, ctx: Context, name: str, work: Callable[[], Awaitable[None]], *, deadline_s: float | None = None
    ) -> str:
        self._not_wired()

    async def spawn_system(
        self, name: str, work: Callable[[], Awaitable[None]], *, restart: bool = True
    ) -> str:
        self._not_wired()

    async def running(self) -> list[TaskInfo]:
        self._not_wired()

    async def cancel(self, task_id: str, *, wait_s: float = 10.0) -> bool:
        self._not_wired()

    async def shutdown(self, *, wait_s: float = 30.0) -> None:
        self._not_wired()
