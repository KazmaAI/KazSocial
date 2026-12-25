"""One round of watching: open what is wrong, tell once, and say when it is over."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence

from kazsocial.kernel.context import Context
from kazsocial.modules.observability.ports import ALERT_CATALOGUE, AlertPort

_LOG = logging.getLogger("kazsocial.alerts")
#: Only a person ends these: a chain that once broke stays broken.
_STICKY = frozenset({"audit.chain_broken"})


class AlertWatch:
    """*checks* are ``(alert_ids, check)``: the check gives ``(alert_id, fingerprint)`` of what is wrong.

    *tell* is ``(ctx, definition, firing, over)``. A firing that was open already is not told again,
    and a check that fails resolves nothing.
    """

    def __init__(self, alerts: AlertPort, checks: Sequence[tuple], tell: Callable[..., Awaitable] | None):
        self._alerts = alerts
        self._checks = tuple(checks)
        self._tell = tell

    async def _say(self, ctx: Context, firing, over: bool) -> bool:
        if self._tell is None:
            return True
        try:
            await self._tell(ctx, ALERT_CATALOGUE[firing.alert_id], firing, over)
        except Exception as exc:  # noqa: BLE001 - tried again next round
            _LOG.warning("An alert could not be told: %s (%s).", firing.alert_id, type(exc).__name__)
            return False
        return True

    async def round(self, ctx: Context) -> None:
        for ids, check in self._checks:
            try:
                found = set(await check(ctx))
                open_now = {(f.alert_id, f.fingerprint): f for f in await self._alerts.firing(ctx)}
                for alert_id, fingerprint in sorted(found - set(open_now)):
                    firing = await self._alerts.fire(ctx, alert_id, fingerprint=fingerprint)
                    if not await self._say(ctx, firing, False):
                        await self._alerts.resolve(ctx, alert_id, fingerprint=fingerprint)
                for key, firing in open_now.items():
                    if key[0] not in ids or key in found or key[0] in _STICKY:
                        continue
                    if await self._say(ctx, firing, True):
                        await self._alerts.resolve(ctx, key[0], fingerprint=key[1])
            except Exception as exc:  # noqa: BLE001 - the other checks still run
                _LOG.warning("A check could not run: %s (%s).", ",".join(ids), type(exc).__name__)
