"""What an account's X API plan allows: probed, or declared by the organisation."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XApiPlan, XAppId, XCapability, XCapabilityPort, XCapabilityReport, XCapabilityState,
)


class XCapabilityProbe(Adapter, XCapabilityPort):
    """Capabilities measured by probing X. Stub: every method raises NotWired.

    Each capability is probed with the cheapest call that proves it (403: forbidden,
    429: limited). Port design from Kazma's ``x_api/capabilities.py`` and
    ``x_api/entitlement.py``.
    """

    option_id = "x.api.capability.probe"

    # -- XCapabilityPort ---------------------------------------------------

    async def probe(self, ctx: Context, account_id: XAccountId) -> XCapabilityReport:
        self._not_wired()

    async def probe_operation(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
    ) -> XCapabilityState:
        self._not_wired()

    async def capability_report(
        self, ctx: Context, account_id: XAccountId,
    ) -> XCapabilityReport | None:
        self._not_wired()

    async def allows(
        self, ctx: Context, account_id: XAccountId, capability: XCapability,
    ) -> XCapabilityState:
        self._not_wired()

    async def declare_plan(self, ctx: Context, app_id: XAppId, plan: XApiPlan) -> None:
        self._not_wired()

    async def api_plan(self, ctx: Context, app_id: XAppId) -> XApiPlan:
        self._not_wired()

    async def max_post_length(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()


class DeclaredXPlan(Adapter, XCapabilityPort):
    """Capabilities from the declared plan. Stub: every method raises NotWired.

    No call to X: for installs that must not spend reads on probing.
    """

    option_id = "x.api.capability.declared"

    # -- XCapabilityPort ---------------------------------------------------

    async def probe(self, ctx: Context, account_id: XAccountId) -> XCapabilityReport:
        self._not_wired()

    async def probe_operation(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
    ) -> XCapabilityState:
        self._not_wired()

    async def capability_report(
        self, ctx: Context, account_id: XAccountId,
    ) -> XCapabilityReport | None:
        self._not_wired()

    async def allows(
        self, ctx: Context, account_id: XAccountId, capability: XCapability,
    ) -> XCapabilityState:
        self._not_wired()

    async def declare_plan(self, ctx: Context, app_id: XAppId, plan: XApiPlan) -> None:
        self._not_wired()

    async def api_plan(self, ctx: Context, app_id: XAppId) -> XApiPlan:
        self._not_wired()

    async def max_post_length(self, ctx: Context, account_id: XAccountId) -> int:
        self._not_wired()
