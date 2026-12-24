"""KazSocial as a SCIM 2.0 service provider (RFC 7643, RFC 7644), with bearer tokens kept as digests in
scim_tokens."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import ProvisioningPort, ScimToken, ScimTokenId


class Scim2Provisioning(Adapter, ProvisioningPort):
    """KazSocial as a SCIM 2.0 service provider (RFC 7643, RFC 7644), with bearer tokens kept as digests in
    scim_tokens.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.scim"

    async def authenticate(self, bearer_token: str) -> TenantId | None:
        self._not_wired()

    async def service_provider_config(self, ctx: Context) -> Mapping[str, object]:
        self._not_wired()

    async def list_resources(
        self, ctx: Context, resource_type: str, scim_filter: str | None, start_index: int, count: int
    ) -> Mapping[str, object]:
        self._not_wired()

    async def get_resource(self, ctx: Context, resource_type: str, resource_id: str) -> Mapping[str, object]:
        self._not_wired()

    async def create_resource(
        self, ctx: Context, resource_type: str, body: Mapping[str, object]
    ) -> Mapping[str, object]:
        self._not_wired()

    async def replace_resource(
        self, ctx: Context, resource_type: str, resource_id: str, body: Mapping[str, object]
    ) -> Mapping[str, object]:
        self._not_wired()

    async def patch_resource(
        self, ctx: Context, resource_type: str, resource_id: str, operations: tuple[Mapping[str, object], ...]
    ) -> Mapping[str, object]:
        self._not_wired()

    async def delete_resource(self, ctx: Context, resource_type: str, resource_id: str) -> None:
        self._not_wired()

    async def bulk(self, ctx: Context, operations: tuple[Mapping[str, object], ...]) -> Mapping[str, object]:
        self._not_wired()

    async def issue_token(self, ctx: Context, label: str) -> tuple[ScimToken, str]:
        self._not_wired()

    async def list_tokens(self, ctx: Context) -> tuple[ScimToken, ...]:
        self._not_wired()

    async def revoke_token(self, ctx: Context, token_id: ScimTokenId) -> None:
        self._not_wired()
