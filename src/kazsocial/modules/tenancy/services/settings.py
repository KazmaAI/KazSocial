"""Organisation and workspace settings, feature switches and members' preferences."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.modules.tenancy.ports import FeatureFlag, FeatureFlagPort, MemberPreferences, SettingsStore


class SettingsService:
    """Reads and changes settings; validation belongs to the configuration area."""

    def __init__(self, settings: SettingsStore, flags: FeatureFlagPort) -> None:
        self.settings = settings
        self.flags = flags

    async def tenant_settings(self, ctx: Context) -> Mapping[str, object]:
        """The organisation's settings, secrets shown as references only."""
        not_wired("tenancy.settings.tenant")

    async def update_tenant_settings(self, ctx: Context, changes: Mapping[str, object]) -> None:
        """Change organisation settings in one step; every change is audited."""
        not_wired("tenancy.settings.tenant")

    async def workspace_settings(self, ctx: Context, workspace_id: WorkspaceId) -> Mapping[str, object]:
        """A workspace's settings, with the organisation's as defaults."""
        not_wired("tenancy.settings.workspace")

    async def update_workspace_settings(
        self, ctx: Context, workspace_id: WorkspaceId, changes: Mapping[str, object]
    ) -> None:
        """Change a workspace's settings."""
        not_wired("tenancy.settings.workspace")

    async def export_settings(self, ctx: Context) -> Mapping[str, object]:
        """Every setting, for moving an organisation to another install (no secrets)."""
        not_wired("tenancy.settings.export")

    async def import_settings(self, ctx: Context, data: Mapping[str, object]) -> int:
        """Restore exported settings; secret references must be set again."""
        not_wired("tenancy.settings.import")

    async def feature_enabled(self, ctx: Context, key: str, member_id: MemberId | None = None) -> bool:
        """Whether a feature is on here."""
        not_wired("tenancy.flags.check")

    async def set_feature(self, ctx: Context, flag: FeatureFlag) -> None:
        """Turn a feature on or off, for everyone or a share of members."""
        not_wired("tenancy.flags.set")

    async def preferences(self, ctx: Context, member_id: MemberId) -> MemberPreferences:
        """A member's language, theme, digits, calendar and time zone."""
        not_wired("tenancy.preferences")

    async def update_preferences(
        self, ctx: Context, member_id: MemberId, preferences: MemberPreferences
    ) -> None:
        """Save a member's preferences; only the member or an admin may."""
        not_wired("tenancy.preferences")
