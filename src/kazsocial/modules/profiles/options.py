"""Options of the profiles module."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "profiles"
_LOAD = "py:kazsocial.modules.profiles.services.profiles:load_profile"
_CHECK = "py:kazsocial.modules.profiles.services.profiles:problems"
_APPLY = "py:kazsocial.modules.profiles.services.profiles:apply_profile"

OPTIONS: tuple[Option, ...] = (
    Option(_M + ".load", _M, B("Load a profile", "تحميل ملف تعريف"), _LOAD, status=Status.WIRED),
    Option(
        _M + ".validate", _M, B("Check a profile", "التحقق من ملف تعريف"), _CHECK,
        status=Status.WIRED,
    ),
    Option(_M + ".apply", _M, B("Apply a profile", "تطبيق ملف تعريف"), _APPLY, status=Status.WIRED),
    Option(
        _M + ".add_module", _M,
        B("Add a module to an organisation", "إضافة وحدة إلى جهة"),
        "py:kazsocial.modules.profiles.services.profiles:add_module",
        status=Status.WIRED,
    ),
    Option(
        _M + ".remove_module", _M,
        B("Remove a module from an organisation", "إزالة وحدة من جهة"),
        "py:kazsocial.modules.profiles.services.profiles:remove_module",
        status=Status.WIRED,
    ),
    Option(
        _M + ".rules.install", _M,
        B("Install the rules at start", "تثبيت القواعد عند البدء"),
        "py:kazsocial.modules.profiles.services.profiles:install_rules_at_start",
        status=Status.WIRED,
        requires=("storage.migrations.runner",),
    ),
    Option(
        _M + ".settings.read", _M,
        B("Read an organisation's setting", "قراءة إعداد الجهة"),
        "py:kazsocial.modules.profiles.adapters.settings:OrganisationSettings",
        status=Status.WIRED,
    ),
    Option(
        _M + ".settings.change", _M,
        B("Change an organisation's setting", "تعديل إعداد الجهة"),
        "py:kazsocial.modules.profiles.adapters.settings:OrganisationSettingsChange",
        status=Status.WIRED,
    ),
    Option(
        _M + ".table.profile_installs", _M,
        B("Table: profile installs", "جدول: تطبيقات الملفات"),
        "table:profile_installs",
    ),
    Option(
        _M + ".table.profile_modules", _M,
        B("Table: enabled modules", "جدول: الوحدات المفعّلة"),
        "table:profile_modules",
    ),
    Option(
        _M + ".table.profile_options", _M,
        B("Table: enabled options", "جدول: الخيارات المفعّلة"),
        "table:profile_options",
    ),
    Option(
        _M + ".table.profile_locks", _M,
        B("Table: locked options", "جدول: الخيارات المقفلة"),
        "table:profile_locks",
    ),
    Option(
        _M + ".table.profile_module_requires", _M,
        B("Table: module requirements", "جدول: متطلبات الوحدات"),
        "table:profile_module_requires",
    ),
    Option(
        _M + ".table.profile_module_catalog", _M,
        B("Table: module catalogue", "جدول: فهرس الوحدات"),
        "table:profile_module_catalog",
    ),
    Option(
        _M + ".table.setting_bounds", _M,
        B("Table: setting floors", "جدول: حدود الإعدادات"),
        "table:setting_bounds",
    ),
    Option(
        _M + ".table.profile_resets", _M,
        B("Table: profile resets", "جدول: إعادات ضبط الملفات"),
        "table:profile_resets",
    ),
    Option(
        _M + ".table.public_actions", _M,
        B("Table: public actions", "جدول: الأفعال العلنية"),
        "table:public_actions",
    ),
    Option(
        _M + ".table.profile_rule_installs", _M,
        B("Table: installed rules", "جدول: القواعد المثبّتة"),
        "table:profile_rule_installs",
    ),
)
