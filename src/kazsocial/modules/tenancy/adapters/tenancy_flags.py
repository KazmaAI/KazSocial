"""Feature switches: kept by KazSocial, or read from an outside flag service."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tenancy.ports import FeatureFlag, FeatureFlagPort


class BuiltinFeatureFlags(Adapter, FeatureFlagPort):
    """Feature switches kept in feature_flags.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.builtin"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()


class OpenFeatureFlags(Adapter, FeatureFlagPort):
    """Any OpenFeature provider, through the OpenFeature Python SDK.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.openfeature"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()


class UnleashFlags(Adapter, FeatureFlagPort):
    """Unleash (self-hostable), through its client API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.unleash"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()


class FlagsmithFlags(Adapter, FeatureFlagPort):
    """Flagsmith (self-hostable), through its API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.flagsmith"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()


class GrowthBookFlags(Adapter, FeatureFlagPort):
    """GrowthBook (self-hostable), through its SDK API.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.growthbook"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()


class LaunchDarklyFlags(Adapter, FeatureFlagPort):
    """LaunchDarkly, through its server-side SDK.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.flags.launchdarkly"

    async def is_enabled(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> bool:
        self._not_wired()

    async def variant(self, ctx: Context, key: str, *, member_id: MemberId | None = None) -> str:
        self._not_wired()

    async def list_flags(self, ctx: Context) -> tuple[FeatureFlag, ...]:
        self._not_wired()

    async def set_flag(self, ctx: Context, flag: FeatureFlag) -> None:
        self._not_wired()

    async def remove_flag(self, ctx: Context, key: str, workspace_id: WorkspaceId | None = None) -> None:
        self._not_wired()
