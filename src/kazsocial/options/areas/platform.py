"""Options of the platform: secrets and security, jobs, privacy, audit,
events, observability, metering, config and deployment. Storage, vectors, objects
and the cache moved to the storage module. Effects and plugins moved to their modules.

Each adapter option is anchored to its adapter class; every other option is anchored to the
service method, port method, value type, setting or table that is the capability.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.options.model import Area, Option, Status

OPTIONS: tuple[Option, ...] = (
    # --- config ---------------------------------------------------------------------------------------------
    Option(
        "config.defaults", Area.DEPLOYMENT, B("Shipped defaults", "القيم الافتراضية المضمّنة"),
        "py:kazsocial.config.settings:defaults",
        status=Status.WIRED,
    ),
    Option(
        "config.effective", Area.DEPLOYMENT,
        B("Effective settings in layers", "الإعدادات الفعلية حسب الطبقات"),
        "py:kazsocial.config.overrides:SettingsResolver.effective",
        notes="Defaults, then file, then environment, then organisation, then workspace.",
    ),
    Option(
        "config.env", Area.DEPLOYMENT,
        B("Settings from environment variables", "الإعدادات من متغيرات البيئة"),
        "py:kazsocial.config.sources:from_environment",
        notes="KAZSOCIAL_ prefix, __ between nested keys.",
    ),
    Option(
        "config.export", Area.DEPLOYMENT, B("Settings export and import", "تصدير الإعدادات واستيرادها"),
        "py:kazsocial.config.sources:export_settings",
        notes="Secrets travel as references, never values.",
    ),
    Option(
        "config.feature_flags", Area.DEPLOYMENT, B("Feature flags", "مفاتيح الميزات"),
        "py:kazsocial.config.flags:FeatureFlags.is_enabled",
    ),
    Option(
        "config.feature_flags.catalogue", Area.DEPLOYMENT,
        B("Catalogue of feature flags", "فهرس مفاتيح الميزات"),
        "py:kazsocial.config.flags:FLAGS",
        status=Status.WIRED,
    ),
    Option(
        "config.file.toml", Area.DEPLOYMENT, B("Settings file (TOML)", "ملف الإعدادات (TOML)"),
        "py:kazsocial.config.sources:from_toml",
    ),
    Option(
        "config.file.yaml", Area.DEPLOYMENT, B("Settings file (YAML)", "ملف الإعدادات (YAML)"),
        "py:kazsocial.config.sources:from_yaml",
    ),
    Option(
        "config.reload", Area.DEPLOYMENT,
        B("Apply changed settings without a restart", "تطبيق الإعدادات المعدّلة دون إعادة تشغيل"),
        "py:kazsocial.config.overrides:SettingsResolver.invalidate",
    ),
    Option(
        "config.schema", Area.DEPLOYMENT, B("Settings schema", "مخطط الإعدادات"),
        "py:kazsocial.config.settings:Settings",
        status=Status.WIRED,
    ),
    Option(
        "config.secret_refs_only", Area.DEPLOYMENT,
        B("Secrets only as vault references", "الأسرار مراجع للخزنة فقط"),
        "py:kazsocial.config.validation:literal_secrets",
        notes="A literal secret in settings is refused.",
    ),
    Option(
        "config.tenant_overrides", Area.DEPLOYMENT, B("Per-organisation settings", "إعدادات لكل جهة"),
        "py:kazsocial.config.overrides:SettingsResolver.for_tenant",
    ),
    Option(
        "config.validation", Area.DEPLOYMENT, B("Settings validation", "التحقق من صحة الإعدادات"),
        "py:kazsocial.config.validation:validate",
    ),
    Option(
        "config.workspace_overrides", Area.DEPLOYMENT, B("Per-workspace settings", "إعدادات لكل مساحة عمل"),
        "py:kazsocial.config.overrides:SettingsResolver.for_workspace",
    ),
    # --- deploy ---------------------------------------------------------------------------------------------
    Option(
        "deploy.backup.objects", Area.DEPLOYMENT, B("Object store backups", "النسخ الاحتياطي لمخزن الكائنات"),
        "py:kazsocial.modules.backups.services.backup:BackupRunner.copy_objects",
    ),
    Option(
        "deploy.backup.postgres", Area.DEPLOYMENT, B("Postgres backups", "النسخ الاحتياطي لبوستغريس"),
        "py:kazsocial.modules.backups.services.backup:BackupRunner.dump_postgres",
    ),
    Option(
        "deploy.backup.records", Area.DEPLOYMENT,
        B("Backup and drill records", "سجلات النسخ الاحتياطي وتمارين الاستعادة"),
        "table:backup_runs",
    ),
    Option(
        "deploy.backup.restic", Area.DEPLOYMENT,
        B("Encrypted offsite backups with restic", "نسخ احتياطية مشفرة خارج الموقع عبر restic"),
        "py:kazsocial.modules.backups.services.backup:BackupRunner.restic_snapshot",
    ),
    Option(
        "deploy.compose", Area.DEPLOYMENT, B("Docker Compose", "التشغيل عبر Docker Compose"),
        "py:kazsocial.config.deployment:DeploymentMode.COMPOSE",
    ),
    Option(
        "deploy.container_image", Area.DEPLOYMENT,
        B("Container image (non-root, Python 3.12)", "صورة حاوية (دون صلاحيات الجذر، Python 3.12)"),
        "py:kazsocial.config.deployment:main",
        status=Status.WIRED,
        notes="Installs itself with hash-pinned packages. Each process role is its own option.",
    ),
    Option(
        "deploy.graceful_shutdown", Area.DEPLOYMENT, B("Graceful shutdown", "إيقاف سلس"),
        "py:kazsocial.config.deployment:graceful_shutdown",
    ),
    Option(
        "deploy.ha", Area.DEPLOYMENT, B("Several app and worker replicas", "عدة نسخ من التطبيق والعمّال"),
        "py:kazsocial.config.deployment:HighAvailability",
        requires=("jobs.leader_election",),
    ),
    Option(
        "deploy.helm", Area.DEPLOYMENT, B("Kubernetes with Helm", "التشغيل على Kubernetes عبر Helm"),
        "py:kazsocial.config.deployment:DeploymentMode.KUBERNETES",
    ),
    Option(
        "deploy.offline", Area.DEPLOYMENT, B("Offline install bundle", "حزمة تثبيت دون اتصال بالإنترنت"),
        "py:kazsocial.config.deployment:check_offline_bundle",
        notes="Images, wheels and signatures in one archive; nothing downloads at runtime.",
    ),
    Option(
        "deploy.restore", Area.DEPLOYMENT, B("Restore", "الاستعادة"),
        "py:kazsocial.modules.backups.services.backup:BackupRunner.restore",
    ),
    Option(
        "deploy.restore_drill", Area.DEPLOYMENT, B("Restore drill", "تمرين الاستعادة"),
        "py:kazsocial.modules.backups.services.backup:BackupRunner.restore_drill",
        notes="Restores the latest backup into a scratch database and checks it, on a schedule.",
    ),
    Option(
        "deploy.roles.api", Area.DEPLOYMENT, B("API process", "عملية الواجهة البرمجية"),
        "py:kazsocial.config.deployment:ProcessRole.API", status=Status.WIRED,
    ),
    Option(
        "deploy.roles.dispatcher", Area.DEPLOYMENT, B("Event dispatcher process", "عملية موزّع الأحداث"),
        "py:kazsocial.config.deployment:ProcessRole.DISPATCHER",
    ),
    Option(
        "deploy.roles.migrate", Area.DEPLOYMENT, B("Migration step", "خطوة الترحيل"),
        "py:kazsocial.config.deployment:ProcessRole.MIGRATE",
        status=Status.WIRED,
        notes="The image's migrate role: the migrations, the rules, then the application's role.",
    ),
    Option(
        "deploy.roles.scheduler", Area.DEPLOYMENT, B("Scheduler process", "عملية المُجدوِل"),
        "py:kazsocial.config.deployment:ProcessRole.SCHEDULER",
    ),
    Option(
        "deploy.roles.worker", Area.DEPLOYMENT, B("Worker process", "عملية العامل"),
        "py:kazsocial.config.deployment:ProcessRole.WORKER", status=Status.WIRED,
    ),
    Option(
        "deploy.systemd", Area.DEPLOYMENT, B("Linux systemd services", "خدمات systemd على لينكس"),
        "py:kazsocial.config.deployment:DeploymentMode.SYSTEMD",
    ),
    Option(
        "deploy.upgrade.apply", Area.DEPLOYMENT, B("Rolling upgrade", "ترقية متدرجة"),
        "py:kazsocial.config.deployment:UpgradePlanner.apply",
        requires=("storage.migrations.runner",),
    ),
    Option(
        "deploy.upgrade.check", Area.DEPLOYMENT, B("Upgrade check", "فحص الترقية"),
        "py:kazsocial.config.deployment:UpgradePlanner.check",
    ),
    Option(
        "deploy.windows_service", Area.DEPLOYMENT, B("Windows service", "خدمة ويندوز"),
        "py:kazsocial.config.deployment:install_windows_service",
    ),
)
