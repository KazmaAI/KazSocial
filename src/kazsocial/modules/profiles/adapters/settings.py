"""Read one organisation's applied setting, for one module.

A profile stores an organisation's choices in ``tenant_settings``. This is the
one supported way for an adapter or a service to read them back. Nothing is
cached, so a change is seen by the next call.

Which ids a module may read:

* its own, that is, the ones its ``settings.py`` declares;
* one that another module declares with ``shared=True``, when the reading
  module requires that module, directly or through another.

The value is checked against the declaration on every read, by the same rule a
profile is checked with. A value outside it is refused, not clamped: moving a
number up to a minimum would loosen what the organisation chose.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.registry import RegistryKind
from kazsocial.modules.profiles.ports import (
    ProfileProblem,
    ProfileRefused,
    SettingChanger,
    SettingReader,
    SettingRefused,
    SettingValue,
)
from kazsocial.modules.profiles.services.profiles import (
    change_refusal,
    load_registered,
    setting_refusal,
)
from kazsocial.modules.tenancy.ports import SettingScope

# Tenancy owns the table and offers this function. It runs as the caller, so the
# organisation's row security applies to what it returns.
_READ = (
    "select (item -> 'value')::text "
    "from jsonb_array_elements(kazsocial_tenant_settings_json(%s)) as item "
    "where item ->> 'key' = %s"
)


class OrganisationSettingsChange(Adapter, SettingChanger):
    """Change one setting after a profile is applied, through the settings store.

    ``config`` holds ``database``, ``modules`` (the installed modules) and
    ``store`` (a ``SettingsStore``). ``registries`` are those of the start. The
    store asks who the member is, writes and audits in one transaction.
    """

    option_id = "profiles.settings.change"

    async def change(
        self, ctx: Context, setting_id: str, value: SettingValue, *, workspace_id=None
    ) -> None:
        """See :class:`SettingChanger`."""
        store = await self._allowed(ctx, {setting_id: value})
        scope = SettingScope.TENANT if workspace_id is None else SettingScope.WORKSPACE
        where = () if workspace_id is None else (workspace_id,)
        await store.set_setting(  # type: ignore[attr-defined]
            ctx, scope, setting_id, value, *where,
        )

    async def change_many(self, ctx: Context, changes: Mapping[str, SettingValue]) -> None:
        """See :class:`SettingChanger`. Every value is checked before any is written."""
        store = await self._allowed(ctx, changes)
        await store.set_settings(ctx, changes)  # type: ignore[attr-defined]

    async def _allowed(self, ctx: Context, changes: Mapping[str, SettingValue]):
        """The store to write to, once every one of *changes* is allowed."""
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("settings.manage")
        database, store = self.config.get("database"), self.config.get("store")
        if database is None or store is None or self.registries is None:
            raise ConfigError("Settings cannot be changed here. لا يمكن تعديل الإعدادات هنا.")

        async def work(session):
            return await session.fetch_value(
                "select profile_id from profile_installs where tenant_id = %s",
                (ctx.tenant_id,),
            )

        installed = await database.transaction(ctx, work)  # type: ignore[attr-defined]
        if installed is None:
            raise ProfileRefused(ProfileProblem("no_profile", B(
                "No profile is applied to this organisation.",
                "لم يُطبَّق ملف تعريف على هذه الجهة.",
            )))
        profiles = load_registered(self.config.get("modules") or ())  # type: ignore[arg-type]
        for setting_id, value in changes.items():
            refusal = change_refusal(
                str(installed), profiles, self.registries, setting_id, value,  # type: ignore[arg-type]
            )
            if refusal is not None:
                raise ProfileRefused(refusal)
        return store


class OrganisationSettings(Adapter, SettingReader):
    """The settings one module may read.

    ``config`` holds ``database``, ``modules`` (the installed modules) and
    ``module_id`` (the reader's module). ``registries`` are those of the start.
    A reader built without them refuses every id.
    """

    option_id = "profiles.settings.read"

    async def value(self, ctx: Context, setting_id: str) -> SettingValue:
        """The stored value, or the declared default. See :class:`SettingReader`."""
        declared = self._declared(setting_id)
        database = self.config.get("database")

        async def work(session):
            return await session.fetch_value(_READ, (ctx.tenant_id, setting_id))

        try:
            stored = await database.transaction(ctx, work)  # type: ignore[attr-defined]
            found = None if stored is None else json.loads(stored)
        except Exception as exc:
            raise SettingRefused(B(
                f"The setting '{setting_id}' could not be read.",
                f"تعذّرت قراءة الإعداد '{setting_id}'.",
            ), reason="setting_unreadable") from exc
        if stored is None:
            found = getattr(declared, "default", None)
            if found is None:
                return None
        if setting_refusal(self.registries, setting_id, found) is not None:
            raise SettingRefused(B(
                f"The value of '{setting_id}' is outside its declaration.",
                f"قيمة '{setting_id}' خارج ما صُرّح به.",
            ), reason="setting_outside_bounds")
        return found  # type: ignore[return-value]

    def _declared(self, setting_id: str) -> object:
        try:
            entry = self.registries.get(RegistryKind.SETTINGS, setting_id)  # type: ignore[union-attr]
        except (AttributeError, KeyError):
            raise SettingRefused(B(
                f"No setting '{setting_id}' is declared.",
                f"لا يوجد إعداد مصرّح به باسم '{setting_id}'.",
            ), reason="setting_unknown") from None
        mine = str(self.config.get("module_id", ""))
        required = _required(self.config.get("modules", ()), mine)  # type: ignore[arg-type]
        shared = getattr(entry.value, "shared", False) is True
        if entry.module != mine and not (shared and entry.module in required):
            raise SettingRefused(B(
                f"The module '{mine}' may not read '{setting_id}'.",
                f"لا يحق للوحدة '{mine}' قراءة '{setting_id}'.",
            ), reason="setting_other_module")
        return entry.value


def _required(modules: Sequence[ModuleInfo], module_id: str) -> frozenset[str]:
    """Every module ``module_id`` requires, directly or through another."""
    by_id = {module.id: module for module in modules}
    found: set[str] = set()
    waiting = [module_id]
    while waiting:
        module = by_id.get(waiting.pop())
        for needed in () if module is None else module.manifest.requires:
            if needed not in found:
                found.add(needed)
                waiting.append(needed)
    return frozenset(found)
