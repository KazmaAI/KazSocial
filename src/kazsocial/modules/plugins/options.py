"""Options of the plugins module.

Moved from ``kazsocial/options/areas/platform.py``. The ids keep the ``plugins.`` prefix.
Discovery and wiring stay in ``kazsocial.plugins``; this module owns the installation record.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "plugins"

OPTIONS: tuple[Option, ...] = (
    Option(
        "plugins.allowlist", _M, B("Allowed plugins", "الإضافات المسموح بها"),
        "py:kazsocial.plugins.manifest:is_allowed",
    ),
    Option(
        "plugins.compatibility", _M, B("Version compatibility", "توافق الإصدارات"),
        "py:kazsocial.plugins.compatibility:is_compatible",
    ),
    Option(
        "plugins.entry_points", _M,
        B("Plugin discovery by entry points", "اكتشاف الإضافات عبر نقاط الدخول"),
        "py:kazsocial.plugins.entry_points:discover",
        status=Status.WIRED,
    ),
    Option(
        "plugins.installations", _M, B("Plugin installation records", "سجلات تثبيت الإضافات"),
        "table:plugin_installations",
    ),
    Option(
        "plugins.manifest", _M, B("Plugin manifest", "بيان الإضافة"),
        "py:kazsocial.modules.plugins.ports:PluginManifest",
        status=Status.WIRED,
    ),
    Option(
        "plugins.manifest.load", _M, B("Read a plugin's manifest", "قراءة بيان الإضافة"),
        "py:kazsocial.plugins.manifest:load_manifest",
    ),
    Option(
        "plugins.options", _M, B("Options declared by plugins", "خيارات تعلنها الإضافات"),
        "py:kazsocial.plugins.entry_points:plugin_options",
    ),
    Option(
        "plugins.registry.postgres", _M,
        B("Plugin installations in Postgres", "سجل تثبيت الإضافات في بوستغريس"),
        "py:kazsocial.modules.plugins.adapters.postgres:PostgresPluginRegistry",
        requires=("storage.postgres",),
    ),
    Option(
        "plugins.signatures", _M, B("Signed plugins", "إضافات موقّعة"),
        "py:kazsocial.plugins.manifest:verify_signature",
    ),
    Option(
        "plugins.wiring", _M, B("Option to adapter wiring", "ربط الخيارات بالمحوّلات"),
        "py:kazsocial.plugins.wiring:adapter_class",
        status=Status.WIRED,
    ),
    Option(
        "plugins.wiring.build", _M, B("Build a configured adapter", "إنشاء محوّل مُعدّ"),
        "py:kazsocial.plugins.wiring:build_adapter",
        status=Status.WIRED,
    ),
)
