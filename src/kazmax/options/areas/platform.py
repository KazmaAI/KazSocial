"""Options of the platform: secrets and security, jobs, scheduling, effects, privacy, audit,
events, observability, metering, config, deployment and plugins. Storage, vectors, objects
and the cache moved to the storage module (``kazmax.modules.storage.options``).

Each adapter option is anchored to its adapter class; every other option is anchored to the
service method, port method, value type, setting or table that is the capability.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.options.model import Area, Option, Status

OPTIONS: tuple[Option, ...] = (
    # --- schedule -------------------------------------------------------------------------------------------
    Option(
        "schedule.blackouts", Area.SCHEDULING,
        B("Respect blackouts, quiet hours and holidays", "احترام فترات الحظر وساعات الهدوء والعطل"),
        "py:kazmax.services.scheduling.service:SchedulingService.blocked_by",
    ),
    Option(
        "schedule.calendar.gregorian", Area.SCHEDULING, B("Gregorian calendar", "التقويم الميلادي"),
        "py:kazmax.adapters.jobs.calendars:GregorianCalendar",
    ),
    Option(
        "schedule.calendar.hijri_announced", Area.SCHEDULING,
        B("Hijri calendar as announced (moon sighting)", "التقويم الهجري المعلن (رؤية الهلال)"),
        "py:kazmax.adapters.jobs.calendars:AnnouncedHijriCalendar",
        requires=("schedule.calendar.umm_al_qura", "schedule.holidays.table"),
    ),
    Option(
        "schedule.calendar.hijri_civil", Area.SCHEDULING,
        B("Hijri calendar (arithmetic, civil epoch)", "التقويم الهجري الحسابي (الحقبة المدنية)"),
        "py:kazmax.adapters.jobs.calendars:CivilHijriCalendar",
    ),
    Option(
        "schedule.calendar.hijri_tabular", Area.SCHEDULING,
        B("Hijri calendar (arithmetic, astronomical epoch)", "التقويم الهجري الحسابي (الحقبة الفلكية)"),
        "py:kazmax.adapters.jobs.calendars:TabularHijriCalendar",
    ),
    Option(
        "schedule.calendar.umm_al_qura", Area.SCHEDULING,
        B("Hijri calendar (Umm al-Qura)", "التقويم الهجري (أم القرى)"),
        "py:kazmax.adapters.jobs.calendars:UmmAlQuraCalendar",
    ),
    Option(
        "schedule.calendars", Area.SCHEDULING, B("Holiday calendars", "تقويمات العطل"),
        "table:calendars",
    ),
    Option(
        "schedule.campaigns", Area.SCHEDULING, B("Campaigns", "الحملات"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.create",
    ),
    Option(
        "schedule.campaigns.cancel", Area.SCHEDULING, B("Cancel a campaign", "إلغاء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.cancel",
    ),
    Option(
        "schedule.campaigns.finish", Area.SCHEDULING, B("Finish a campaign", "إنهاء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.finish",
    ),
    Option(
        "schedule.campaigns.pause", Area.SCHEDULING, B("Pause a campaign", "إيقاف حملة مؤقتًا"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.pause",
    ),
    Option(
        "schedule.campaigns.resume", Area.SCHEDULING, B("Resume a campaign", "استئناف حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.resume",
    ),
    Option(
        "schedule.campaigns.start", Area.SCHEDULING, B("Start a campaign", "بدء حملة"),
        "py:kazmax.services.scheduling.campaigns:CampaignService.start",
    ),
    Option(
        "schedule.cancel", Area.SCHEDULING, B("Cancel a schedule", "إلغاء جدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.cancel",
    ),
    Option(
        "schedule.dual_calendar", Area.SCHEDULING,
        B("Dates in Hijri and Gregorian", "التواريخ بالهجري والميلادي"),
        "py:kazmax.services.scheduling.service:SchedulingService.describe_date",
        requires=("schedule.calendar.umm_al_qura",),
    ),
    Option(
        "schedule.holidays.ae", Area.SCHEDULING,
        B("United Arab Emirates holidays", "عطل الإمارات العربية المتحدة"),
        "py:kazmax.services.scheduling.holidays:UNITED_ARAB_EMIRATES",
    ),
    Option(
        "schedule.holidays.bh", Area.SCHEDULING, B("Bahrain holidays", "عطل البحرين"),
        "py:kazmax.services.scheduling.holidays:BAHRAIN",
    ),
    Option(
        "schedule.holidays.ics", Area.SCHEDULING,
        B("Holidays from an iCalendar feed", "العطل من موجز iCalendar"),
        "py:kazmax.adapters.jobs.holidays:IcsHolidaySource",
    ),
    Option(
        "schedule.holidays.kw", Area.SCHEDULING, B("Kuwait holidays", "عطل الكويت"),
        "py:kazmax.services.scheduling.holidays:KUWAIT",
    ),
    Option(
        "schedule.holidays.om", Area.SCHEDULING, B("Oman holidays", "عطل سلطنة عُمان"),
        "py:kazmax.services.scheduling.holidays:OMAN",
    ),
    Option(
        "schedule.holidays.python_holidays", Area.SCHEDULING,
        B("Holidays from the holidays package", "العطل من حزمة holidays"),
        "py:kazmax.adapters.jobs.holidays:PythonHolidaysSource",
        notes="Moon-sighted holidays move by a day or two: confirm them in the table source.",
    ),
    Option(
        "schedule.holidays.qa", Area.SCHEDULING, B("Qatar holidays", "عطل قطر"),
        "py:kazmax.services.scheduling.holidays:QATAR",
    ),
    Option(
        "schedule.holidays.sa", Area.SCHEDULING, B("Saudi Arabia holidays", "عطل المملكة العربية السعودية"),
        "py:kazmax.services.scheduling.holidays:SAUDI_ARABIA",
    ),
    Option(
        "schedule.holidays.table", Area.SCHEDULING,
        B("Holidays entered by the organisation", "عطل تُدخلها الجهة"),
        "py:kazmax.adapters.jobs.holidays:TableHolidaySource",
    ),
    Option(
        "schedule.next_allowed", Area.SCHEDULING, B("Next allowed posting time", "أقرب وقت مسموح فيه بالنشر"),
        "py:kazmax.services.scheduling.service:SchedulingService.next_allowed_time",
    ),
    Option(
        "schedule.once", Area.SCHEDULING, B("One-off scheduled posts", "منشورات مجدولة لمرة واحدة"),
        "py:kazmax.services.scheduling.service:SchedulingService.schedule_once",
    ),
    Option(
        "schedule.pause", Area.SCHEDULING, B("Pause a schedule", "إيقاف جدول مؤقتًا"),
        "py:kazmax.services.scheduling.service:SchedulingService.pause",
    ),
    Option(
        "schedule.recurrence.cron", Area.SCHEDULING, B("Cron schedules", "جداول cron الزمنية"),
        "py:kazmax.adapters.jobs.recurrence:CronRecurrence",
    ),
    Option(
        "schedule.recurrence.rrule", Area.SCHEDULING, B("Recurrence rules (RRULE)", "قواعد التكرار (RRULE)"),
        "py:kazmax.adapters.jobs.recurrence:RRuleRecurrence",
    ),
    Option(
        "schedule.recurring", Area.SCHEDULING, B("Recurring schedules", "جداول متكررة"),
        "py:kazmax.services.scheduling.service:SchedulingService.schedule_recurring",
    ),
    Option(
        "schedule.reschedule", Area.SCHEDULING, B("Move a scheduled post", "تغيير موعد منشور مجدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.reschedule",
    ),
    Option(
        "schedule.resume", Area.SCHEDULING, B("Resume a schedule", "استئناف جدول"),
        "py:kazmax.services.scheduling.service:SchedulingService.resume",
    ),
    Option(
        "schedule.slots", Area.SCHEDULING, B("Posting slot queues", "طوابير مواعيد النشر"),
        "py:kazmax.services.scheduling.service:SchedulingService.define_slots",
    ),
    Option(
        "schedule.slots.fill", Area.SCHEDULING, B("Fill the next free slot", "ملء أقرب موعد شاغر"),
        "py:kazmax.services.scheduling.service:SchedulingService.fill_next_slot",
    ),
    Option(
        "schedule.store.postgres", Area.SCHEDULING,
        B("Schedules and campaigns in Postgres", "الجداول الزمنية والحملات في بوستغريس"),
        "py:kazmax.adapters.storage.scheduling:PostgresScheduleStore",
        requires=("storage.postgres",),
    ),
    Option(
        "schedule.tick", Area.SCHEDULING, B("Fire due schedules", "تنفيذ الجداول المستحقة"),
        "py:kazmax.services.scheduling.service:SchedulingService.fire_due",
        requires=("jobs.leader_election",),
    ),
    Option(
        "schedule.time_zones", Area.SCHEDULING,
        B("Time zones per schedule and member", "المناطق الزمنية لكل جدول وعضو"),
        "py:kazmax.services.scheduling.service:SchedulingService.local_time",
    ),
    Option(
        "schedule.weekends", Area.SCHEDULING,
        B("Weekend rules per country", "قواعد عطلة نهاية الأسبوع لكل دولة"),
        "py:kazmax.services.scheduling.holidays:CountryHolidays",
    ),
    # --- config ---------------------------------------------------------------------------------------------
    Option(
        "config.defaults", Area.DEPLOYMENT, B("Shipped defaults", "القيم الافتراضية المضمّنة"),
        "py:kazmax.config.settings:defaults",
        status=Status.WIRED,
    ),
    Option(
        "config.effective", Area.DEPLOYMENT,
        B("Effective settings in layers", "الإعدادات الفعلية حسب الطبقات"),
        "py:kazmax.config.overrides:SettingsResolver.effective",
        notes="Defaults, then file, then environment, then organisation, then workspace.",
    ),
    Option(
        "config.env", Area.DEPLOYMENT,
        B("Settings from environment variables", "الإعدادات من متغيرات البيئة"),
        "py:kazmax.config.sources:from_environment",
        notes="KAZMAX_ prefix, __ between nested keys.",
    ),
    Option(
        "config.export", Area.DEPLOYMENT, B("Settings export and import", "تصدير الإعدادات واستيرادها"),
        "py:kazmax.config.sources:export_settings",
        notes="Secrets travel as references, never values.",
    ),
    Option(
        "config.feature_flags", Area.DEPLOYMENT, B("Feature flags", "مفاتيح الميزات"),
        "py:kazmax.config.flags:FeatureFlags.is_enabled",
    ),
    Option(
        "config.feature_flags.catalogue", Area.DEPLOYMENT,
        B("Catalogue of feature flags", "فهرس مفاتيح الميزات"),
        "py:kazmax.config.flags:FLAGS",
        status=Status.WIRED,
    ),
    Option(
        "config.file.toml", Area.DEPLOYMENT, B("Settings file (TOML)", "ملف الإعدادات (TOML)"),
        "py:kazmax.config.sources:from_toml",
    ),
    Option(
        "config.file.yaml", Area.DEPLOYMENT, B("Settings file (YAML)", "ملف الإعدادات (YAML)"),
        "py:kazmax.config.sources:from_yaml",
    ),
    Option(
        "config.reload", Area.DEPLOYMENT,
        B("Apply changed settings without a restart", "تطبيق الإعدادات المعدّلة دون إعادة تشغيل"),
        "py:kazmax.config.overrides:SettingsResolver.invalidate",
    ),
    Option(
        "config.schema", Area.DEPLOYMENT, B("Settings schema", "مخطط الإعدادات"),
        "py:kazmax.config.settings:Settings",
        status=Status.WIRED,
    ),
    Option(
        "config.secret_refs_only", Area.DEPLOYMENT,
        B("Secrets only as vault references", "الأسرار مراجع للخزنة فقط"),
        "py:kazmax.config.validation:literal_secrets",
        notes="A literal secret in settings is refused.",
    ),
    Option(
        "config.tenant_overrides", Area.DEPLOYMENT, B("Per-organisation settings", "إعدادات لكل جهة"),
        "py:kazmax.config.overrides:SettingsResolver.for_tenant",
    ),
    Option(
        "config.validation", Area.DEPLOYMENT, B("Settings validation", "التحقق من صحة الإعدادات"),
        "py:kazmax.config.validation:validate",
    ),
    Option(
        "config.workspace_overrides", Area.DEPLOYMENT, B("Per-workspace settings", "إعدادات لكل مساحة عمل"),
        "py:kazmax.config.overrides:SettingsResolver.for_workspace",
    ),
    # --- deploy ---------------------------------------------------------------------------------------------
    Option(
        "deploy.backup.objects", Area.DEPLOYMENT, B("Object store backups", "النسخ الاحتياطي لمخزن الكائنات"),
        "py:kazmax.modules.backups.services.backup:BackupRunner.copy_objects",
    ),
    Option(
        "deploy.backup.postgres", Area.DEPLOYMENT, B("Postgres backups", "النسخ الاحتياطي لبوستغريس"),
        "py:kazmax.modules.backups.services.backup:BackupRunner.dump_postgres",
    ),
    Option(
        "deploy.backup.records", Area.DEPLOYMENT,
        B("Backup and drill records", "سجلات النسخ الاحتياطي وتمارين الاستعادة"),
        "table:backup_runs",
    ),
    Option(
        "deploy.backup.restic", Area.DEPLOYMENT,
        B("Encrypted offsite backups with restic", "نسخ احتياطية مشفرة خارج الموقع عبر restic"),
        "py:kazmax.modules.backups.services.backup:BackupRunner.restic_snapshot",
    ),
    Option(
        "deploy.compose", Area.DEPLOYMENT, B("Docker Compose", "التشغيل عبر Docker Compose"),
        "py:kazmax.config.deployment:DeploymentMode.COMPOSE",
    ),
    Option(
        "deploy.container_image", Area.DEPLOYMENT,
        B("Container image (non-root, Python 3.12)", "صورة حاوية (دون صلاحيات الجذر، Python 3.12)"),
        "py:kazmax.config.deployment:main",
    ),
    Option(
        "deploy.graceful_shutdown", Area.DEPLOYMENT, B("Graceful shutdown", "إيقاف سلس"),
        "py:kazmax.config.deployment:graceful_shutdown",
    ),
    Option(
        "deploy.ha", Area.DEPLOYMENT, B("Several app and worker replicas", "عدة نسخ من التطبيق والعمّال"),
        "py:kazmax.config.deployment:HighAvailability",
        requires=("jobs.leader_election",),
    ),
    Option(
        "deploy.helm", Area.DEPLOYMENT, B("Kubernetes with Helm", "التشغيل على Kubernetes عبر Helm"),
        "py:kazmax.config.deployment:DeploymentMode.KUBERNETES",
    ),
    Option(
        "deploy.offline", Area.DEPLOYMENT, B("Offline install bundle", "حزمة تثبيت دون اتصال بالإنترنت"),
        "py:kazmax.config.deployment:check_offline_bundle",
        notes="Images, wheels and signatures in one archive; nothing downloads at runtime.",
    ),
    Option(
        "deploy.restore", Area.DEPLOYMENT, B("Restore", "الاستعادة"),
        "py:kazmax.modules.backups.services.backup:BackupRunner.restore",
    ),
    Option(
        "deploy.restore_drill", Area.DEPLOYMENT, B("Restore drill", "تمرين الاستعادة"),
        "py:kazmax.modules.backups.services.backup:BackupRunner.restore_drill",
        notes="Restores the latest backup into a scratch database and checks it, on a schedule.",
    ),
    Option(
        "deploy.roles.api", Area.DEPLOYMENT, B("API process", "عملية الواجهة البرمجية"),
        "py:kazmax.config.deployment:ProcessRole.API",
    ),
    Option(
        "deploy.roles.dispatcher", Area.DEPLOYMENT, B("Event dispatcher process", "عملية موزّع الأحداث"),
        "py:kazmax.config.deployment:ProcessRole.DISPATCHER",
    ),
    Option(
        "deploy.roles.migrate", Area.DEPLOYMENT, B("Migration step", "خطوة الترحيل"),
        "py:kazmax.config.deployment:ProcessRole.MIGRATE",
    ),
    Option(
        "deploy.roles.scheduler", Area.DEPLOYMENT, B("Scheduler process", "عملية المُجدوِل"),
        "py:kazmax.config.deployment:ProcessRole.SCHEDULER",
    ),
    Option(
        "deploy.roles.worker", Area.DEPLOYMENT, B("Worker process", "عملية العامل"),
        "py:kazmax.config.deployment:ProcessRole.WORKER",
    ),
    Option(
        "deploy.systemd", Area.DEPLOYMENT, B("Linux systemd services", "خدمات systemd على لينكس"),
        "py:kazmax.config.deployment:DeploymentMode.SYSTEMD",
    ),
    Option(
        "deploy.upgrade.apply", Area.DEPLOYMENT, B("Rolling upgrade", "ترقية متدرجة"),
        "py:kazmax.config.deployment:UpgradePlanner.apply",
        requires=("storage.migrations.runner",),
    ),
    Option(
        "deploy.upgrade.check", Area.DEPLOYMENT, B("Upgrade check", "فحص الترقية"),
        "py:kazmax.config.deployment:UpgradePlanner.check",
    ),
    Option(
        "deploy.windows_service", Area.DEPLOYMENT, B("Windows service", "خدمة ويندوز"),
        "py:kazmax.config.deployment:install_windows_service",
    ),
    # --- plugins --------------------------------------------------------------------------------------------
    Option(
        "plugins.allowlist", Area.PLUGINS, B("Allowed plugins", "الإضافات المسموح بها"),
        "py:kazmax.plugins.manifest:is_allowed",
    ),
    Option(
        "plugins.compatibility", Area.PLUGINS, B("Version compatibility", "توافق الإصدارات"),
        "py:kazmax.plugins.compatibility:is_compatible",
    ),
    Option(
        "plugins.entry_points", Area.PLUGINS,
        B("Plugin discovery by entry points", "اكتشاف الإضافات عبر نقاط الدخول"),
        "py:kazmax.plugins.entry_points:discover",
        status=Status.WIRED,
    ),
    Option(
        "plugins.installations", Area.PLUGINS, B("Plugin installation records", "سجلات تثبيت الإضافات"),
        "table:plugin_installations",
    ),
    Option(
        "plugins.manifest", Area.PLUGINS, B("Plugin manifest", "بيان الإضافة"),
        "py:kazmax.ports.plugins:PluginManifest",
        status=Status.WIRED,
    ),
    Option(
        "plugins.manifest.load", Area.PLUGINS, B("Read a plugin's manifest", "قراءة بيان الإضافة"),
        "py:kazmax.plugins.manifest:load_manifest",
    ),
    Option(
        "plugins.options", Area.PLUGINS, B("Options declared by plugins", "خيارات تعلنها الإضافات"),
        "py:kazmax.plugins.entry_points:plugin_options",
    ),
    Option(
        "plugins.registry.postgres", Area.PLUGINS,
        B("Plugin installations in Postgres", "سجل تثبيت الإضافات في بوستغريس"),
        "py:kazmax.adapters.storage.plugins:PostgresPluginRegistry",
        requires=("storage.postgres",),
    ),
    Option(
        "plugins.signatures", Area.PLUGINS, B("Signed plugins", "إضافات موقّعة"),
        "py:kazmax.plugins.manifest:verify_signature",
    ),
    Option(
        "plugins.wiring", Area.PLUGINS, B("Option to adapter wiring", "ربط الخيارات بالمحوّلات"),
        "py:kazmax.plugins.wiring:adapter_class",
        status=Status.WIRED,
    ),
    Option(
        "plugins.wiring.build", Area.PLUGINS, B("Build a configured adapter", "إنشاء محوّل مُعدّ"),
        "py:kazmax.plugins.wiring:build_adapter",
        status=Status.WIRED,
    ),
)
