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

from kazmax.kernel.base import Adapter
from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.loader import ModuleInfo
from kazmax.kernel.registry import RegistryKind
from kazmax.modules.profiles.ports import SettingReader, SettingRefused, SettingValue
from kazmax.modules.profiles.services.profiles import setting_refusal

# Tenancy owns the table and offers this function. It runs as the caller, so the
# organisation's row security applies to what it returns.
_READ = (
    "select (item -> 'value')::text "
    "from jsonb_array_elements(kazmax_tenant_settings_json(%s)) as item "
    "where item ->> 'key' = %s"
)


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
