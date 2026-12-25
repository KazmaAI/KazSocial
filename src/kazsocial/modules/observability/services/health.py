"""Is the installation alive, is it ready, and what is wrong in plain words in both languages."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.observability.ports import HealthState

_TIMEOUT_S = 5.0
_GOOD = B("Working.", "يعمل.")
_WORDS: dict[str, Bilingual] = {
    "database": B("The database does not answer.", "قاعدة البيانات لا تستجيب."),
    "migrations": B("The database is not up to date: run the migrate step.",
                    "قاعدة البيانات غير محدّثة: شغّل خطوة الترحيل."),
    "vault": B("The secrets vault does not answer.", "خزنة الأسرار لا تستجيب."),
    "worker": B("The worker stands still: start it, or see its log.",
                "العامل متوقف: شغّله أو راجع سجله."),
    "jobs": B("A periodic job keeps failing.", "إحدى المهام الدورية تفشل باستمرار."),
    "connections": B("A connected account needs signing in again.",
                     "أحد الحسابات المربوطة يحتاج إلى تسجيل الدخول من جديد."),
    "outbox": B("Messages are waiting too long to be sent.", "رسائل تنتظر الإرسال منذ مدة طويلة."),
    "clock": B("The server's clock differs from the database's.",
               "ساعة الخادم تختلف عن ساعة قاعدة البيانات."),
}
_UNKNOWN = B("A check failed.", "فشل أحد الفحوص.")
_ORDER = (HealthState.OK, HealthState.DEGRADED, HealthState.FAILING)

Check = Callable[[], Awaitable[HealthState]]


class HealthService:
    """Runs the checks it is given. A check that raises or hangs is failing."""

    def __init__(self, checks: Mapping[str, Check]) -> None:
        self._checks = dict(checks)

    async def _run(self) -> list[tuple[str, HealthState]]:
        async def one(check: Check) -> HealthState:
            try:
                return await asyncio.wait_for(check(), _TIMEOUT_S)
            except Exception:  # noqa: BLE001 - what failed is not for this answer
                return HealthState.FAILING

        states = await asyncio.gather(*(one(check) for check in self._checks.values()))
        return list(zip(self._checks, states))

    def alive(self) -> dict[str, str]:
        """The process answers. Nothing else is asked."""
        return {"status": HealthState.OK.value}

    async def open_answer(self) -> dict[str, str]:
        """Ready or not, for anyone: one word, no names and no reasons."""
        states = [state for _, state in await self._run()]
        return {"status": max(states, key=_ORDER.index, default=HealthState.OK).value}

    async def details(self, ctx: Context) -> list[tuple[str, HealthState, Bilingual]]:
        """Each check in plain words, for a member who may see health."""
        ctx.require("health.view")
        return [
            (name, state, _GOOD if state is HealthState.OK else _WORDS.get(name, _UNKNOWN))
            for name, state in await self._run()
        ]
