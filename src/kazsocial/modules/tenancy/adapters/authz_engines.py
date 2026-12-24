"""Decision engines: the built-in role check, or an outside policy engine."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.tenancy.ports import AccessDecision, AccessRequest, PolicyEnginePort, Principal, Scope
from kazsocial.kernel.base import Adapter


class BuiltinRbacEngine(Adapter, PolicyEnginePort):
    """Role-based decisions with scopes and conditions, computed in-process from the role store.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.engine.builtin"

    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        self._not_wired()

    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        self._not_wired()

    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        self._not_wired()

    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        self._not_wired()

    async def reload(self, ctx: Context) -> None:
        self._not_wired()


class OpaEngine(Adapter, PolicyEnginePort):
    """Open Policy Agent: Rego policies, asked through OPA's REST Data API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.engine.opa"

    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        self._not_wired()

    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        self._not_wired()

    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        self._not_wired()

    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        self._not_wired()

    async def reload(self, ctx: Context) -> None:
        self._not_wired()


class CedarEngine(Adapter, PolicyEnginePort):
    """Cedar policies, evaluated in-process (cedarpy).

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.engine.cedar"

    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        self._not_wired()

    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        self._not_wired()

    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        self._not_wired()

    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        self._not_wired()

    async def reload(self, ctx: Context) -> None:
        self._not_wired()


class OpenFgaEngine(Adapter, PolicyEnginePort):
    """OpenFGA relationship-based checks (Zanzibar-style), through its HTTP API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.engine.openfga"

    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        self._not_wired()

    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        self._not_wired()

    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        self._not_wired()

    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        self._not_wired()

    async def reload(self, ctx: Context) -> None:
        self._not_wired()


class SpiceDbEngine(Adapter, PolicyEnginePort):
    """SpiceDB relationship-based checks, through its gRPC API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "authz.engine.spicedb"

    async def decide(self, ctx: Context, request: AccessRequest) -> AccessDecision:
        self._not_wired()

    async def decide_many(
        self, ctx: Context, requests: tuple[AccessRequest, ...]
    ) -> tuple[AccessDecision, ...]:
        self._not_wired()

    async def permissions_of(self, ctx: Context, principal: Principal, scope: Scope) -> frozenset[str]:
        self._not_wired()

    async def explain(self, ctx: Context, request: AccessRequest) -> tuple[str, ...]:
        self._not_wired()

    async def reload(self, ctx: Context) -> None:
        self._not_wired()
