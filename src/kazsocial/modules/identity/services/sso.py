"""Single sign-on connections, group-to-role mapping, directory sync and SCIM."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.tenancy.ports import RoleStore
from kazsocial.modules.identity.ports import (
    AccessPolicyStore,
    DirectoryPort,
    ExternalIdentity,
    FederationPort,
    ProvisioningPort,
    ScimToken,
    SsoConnection,
    SsoConnectionId,
    SyncReport,
)
from kazsocial.modules.tenancy.ports import MemberStore


class SsoService:
    """Connects the organisation's identity providers and directories."""

    def __init__(
        self,
        policies: AccessPolicyStore,
        federation: Mapping[str, FederationPort],
        directories: Mapping[str, DirectoryPort],
        provisioning: ProvisioningPort,
        roles: RoleStore,
        members: MemberStore,
    ) -> None:
        self.policies = policies
        self.federation = federation
        self.directories = directories
        self.provisioning = provisioning
        self.roles = roles
        self.members = members

    async def add_connection(self, ctx: Context, connection: SsoConnection) -> SsoConnection:
        """Add an OIDC, SAML, LDAP, national or social connection."""
        not_wired("identity.sso.connections")

    async def test_connection(self, ctx: Context, connection_id: SsoConnectionId) -> tuple[str, ...]:
        """Try a connection and say what is wrong with it."""
        not_wired("identity.sso.test")

    async def provider_metadata(self, connection_id: SsoConnectionId) -> str:
        """What to give the identity provider (SAML SP metadata, redirect URIs). Public, before sign-in."""
        not_wired("identity.sso.metadata")

    async def rotate_provider_keys(self, ctx: Context, connection_id: SsoConnectionId) -> None:
        """Fetch the provider's new keys or certificates before the old ones expire."""
        not_wired("identity.sso.key_rotation")

    async def map_groups(
        self, ctx: Context, connection_id: SsoConnectionId, group_roles: Mapping[str, str]
    ) -> None:
        """Map the provider's groups to roles; applied at every sign-in and sync."""
        not_wired("identity.sso.group_mapping")

    async def provision_just_in_time(
        self, ctx: Context, connection_id: SsoConnectionId, identity: ExternalIdentity
    ) -> MemberId:
        """Create the member at their first sign-in, with the roles their groups map to."""
        not_wired("identity.sso.jit")

    async def sync_directory(self, ctx: Context, connection_id: SsoConnectionId) -> SyncReport:
        """Bring members and roles in line with the directory; a person gone from it is suspended."""
        not_wired("identity.directory.sync")

    async def issue_scim_token(self, ctx: Context, label: str) -> tuple[ScimToken, str]:
        """A token for the identity provider's SCIM client; shown once."""
        not_wired("identity.scim.tokens")
