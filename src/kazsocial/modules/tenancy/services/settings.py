"""Organisation and workspace settings, feature switches and members' preferences."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import replace
from zoneinfo import ZoneInfo

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.modules.tenancy.ports import (
    FeatureFlag,
    FeatureFlagPort,
    MemberPreferences,
    SettingScope,
    SettingsStore,
)

_SECRET = re.compile(r"(?i)secret|token|password|passwd|api_?key|private_?key|credential")


def _member(ctx: Context) -> MemberId:
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted("member.active")
    return MemberId(ctx.actor.id)


def _own(ctx: Context, member_id: MemberId) -> None:
    if _member(ctx) != member_id:
        raise NotPermitted("member.active")


class SettingsService:
    """Reads and changes settings; validation belongs to the configuration area."""

    def __init__(
        self, settings: SettingsStore, flags: FeatureFlagPort, changer=None, notices=None
    ) -> None:
        """*changer* is ``profiles.settings.change``; *notices* keeps the notification
        preferences (the channels store). Both are above tenancy, so they are given."""
        self.settings = settings
        self.flags = flags
        self.changer = changer
        self.notices_store = notices

    async def _change(self, ctx: Context, changes: Mapping[str, object], **where) -> None:
        # One at a time: each is its own transaction, so a refusal leaves nothing half done.
        if len(changes) != 1:
            raise ConfigError("Change one setting at a time. غيّر إعدادًا واحدًا في كل مرة.")
        if self.changer is None:
            raise ConfigError("Settings cannot be changed here. لا يمكن تعديل الإعدادات هنا.")
        ((key, value),) = changes.items()
        await self.changer.change(ctx, key, value, **where)

    async def tenant_settings(self, ctx: Context) -> Mapping[str, object]:
        """The organisation's stored settings."""
        return await self.settings.get_settings(ctx, SettingScope.TENANT)

    async def update_tenant_settings(self, ctx: Context, changes: Mapping[str, object]) -> None:
        """Change one setting, within the profile's floors."""
        await self._change(ctx, changes)

    async def workspace_settings(self, ctx: Context, workspace_id: WorkspaceId) -> Mapping[str, object]:
        """A workspace's stored settings."""
        return await self.settings.get_settings(ctx, SettingScope.WORKSPACE, workspace_id)

    async def update_workspace_settings(
        self, ctx: Context, workspace_id: WorkspaceId, changes: Mapping[str, object]
    ) -> None:
        """Change one setting of a workspace, within the same floors."""
        await self._change(ctx, changes, workspace_id=workspace_id)

    async def export_settings(self, ctx: Context) -> Mapping[str, object]:
        """The organisation's settings, with no secret among them, and the version they are."""
        found = await self.settings.get_settings(ctx, SettingScope.TENANT)
        kept = {k: v for k, v in sorted(found.items()) if not _SECRET.search(k)}
        digest = hashlib.sha256(json.dumps(kept, sort_keys=True, default=str).encode()).hexdigest()
        return {"organisation": kept, "version": digest}

    async def import_settings(self, ctx: Context, data: Mapping[str, object], version: str) -> int:
        """Apply the settings that differ, all or none, each audited and held to the floors.

        *version* is the one :meth:`export_settings` gave of what is being replaced.
        """
        ctx.require("settings.manage")
        given = data.get("organisation") if isinstance(data, Mapping) else None
        if not isinstance(given, Mapping) or any(_SECRET.search(str(k)) for k in given):
            raise RefusedBeforeEffect(
                "That is not a settings file, or it holds a secret. "
                "هذا ليس ملف إعدادات، أو أنه يحمل سرًّا.", reason="settings_file")
        held = await self.export_settings(ctx)
        if version != held["version"]:
            raise RefusedBeforeEffect(
                "The settings changed since you read them. تغيّرت الإعدادات بعد أن قرأتها.",
                reason="version")
        changes = {
            key: value for key, value in given.items() if held["organisation"].get(key) != value}
        if changes:
            if self.changer is None:
                raise ConfigError("Settings cannot be changed here. لا يمكن تعديل الإعدادات هنا.")
            await self.changer.change_many(ctx, changes)
        return len(changes)

    async def feature_enabled(self, ctx: Context, key: str, member_id: MemberId | None = None) -> bool:
        """Whether a feature is on here."""
        not_wired("tenancy.flags.check")

    async def set_feature(self, ctx: Context, flag: FeatureFlag) -> None:
        """Turn a feature on or off, for everyone or a share of members."""
        not_wired("tenancy.flags.set")

    async def preferences(self, ctx: Context, member_id: MemberId) -> MemberPreferences:
        """A member's own preferences."""
        _own(ctx, member_id)
        return await self.settings.get_preferences(ctx, member_id)

    async def update_preferences(
        self, ctx: Context, member_id: MemberId, changes: Mapping[str, object]
    ) -> MemberPreferences:
        """Change one's own ``locale`` or ``time_zone``."""
        _own(ctx, member_id)
        if not changes or set(changes) - {"locale", "time_zone"}:
            raise ConfigError("Only language and time zone. اللغة والمنطقة الزمنية فقط.")
        new = dict(changes)
        try:
            if "locale" in new:
                new["locale"] = Locale(new["locale"])
            if "time_zone" in new:
                ZoneInfo(str(new["time_zone"]))
        except Exception:
            raise ConfigError("That value is not one. هذه القيمة غير صالحة.") from None
        saved = replace(await self.settings.get_preferences(ctx, member_id), **new)
        await self.settings.set_preferences(ctx, member_id, saved)
        return saved

    async def notices(self, ctx: Context):
        """The acting member's notification preferences."""
        return await self._notices().get_preferences(ctx, _member(ctx))

    async def update_notices(self, ctx: Context, muted_events: frozenset[str]):
        """Which notices the acting member does not want."""
        store, member = self._notices(), _member(ctx)
        saved = replace(
            await store.get_preferences(ctx, member), muted_events=frozenset(muted_events))
        await store.set_preferences(ctx, member, saved)
        return saved

    def _notices(self):
        if self.notices_store is None:
            raise ConfigError("Notices are not kept here. لا تُحفظ الإشعارات هنا.")
        return self.notices_store
