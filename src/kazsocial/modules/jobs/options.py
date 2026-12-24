"""Options of the jobs module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_M = "jobs"

OPTIONS: tuple[Option, ...] = (
    # --- jobs -----------------------------------------------------------------------------------------------
    Option(
        "jobs.attempt_history", _M, B("Job attempt history", "سجل محاولات المهام"),
        "table:job_attempts",
    ),
    Option(
        "jobs.cancel", _M, B("Cancel a job", "إلغاء مهمة"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.cancel",
    ),
    Option(
        "jobs.dead_letters", _M, B("Dead letters", "قائمة المهام المتعثرة"),
        "table:dead_letters",
    ),
    Option(
        "jobs.dead_letters.requeue", _M, B("Requeue a dead job", "إعادة جدولة مهمة متعثرة"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.requeue_dead",
    ),
    Option(
        "jobs.fairness", _M, B("Per-tenant fairness", "العدالة بين الجهات"),
        "py:kazsocial.modules.jobs.ports:FairnessPolicy",
    ),
    Option(
        "jobs.graceful_release", _M, B("Release jobs on shutdown", "إرجاع المهام عند الإيقاف"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.release",
    ),
    Option(
        "jobs.heartbeats", _M, B("Job heartbeats", "نبضات المهام الجارية"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.heartbeat",
    ),
    Option(
        "jobs.idempotency", _M, B("Idempotent enqueueing", "إدراج المهام دون تكرار"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.enqueue",
    ),
    Option(
        "jobs.leader_election", _M, B("Leader election", "انتخاب القائد"),
        "py:kazsocial.modules.jobs.ports:LeasePort.acquire_leader",
    ),
    Option(
        "jobs.leases", _M, B("Leases for singleton work", "أقفال مؤقتة للأعمال المنفردة"),
        "table:leases",
    ),
    Option(
        "jobs.leases.kubernetes", _M, B("Kubernetes leases", "أقفال Kubernetes المؤقتة"),
        "py:kazsocial.modules.jobs.adapters.kubernetes:KubernetesLeases",
    ),
    Option(
        "jobs.leases.postgres", _M, B("Leases in Postgres", "أقفال مؤقتة في بوستغريس"),
        "py:kazsocial.modules.jobs.adapters.postgres:PostgresLeases",
        requires=("storage.postgres",),
    ),
    Option(
        "jobs.leases.redis", _M, B("Leases on Redis", "أقفال مؤقتة على Redis"),
        "py:kazsocial.modules.jobs.adapters.redis:RedisLeases",
    ),
    Option(
        "jobs.memory", _M, B("In-process job queue (tests)", "قائمة مهام داخل العملية (للاختبارات)"),
        "py:kazsocial.modules.jobs.adapters.memory:InProcessJobQueue",
        notes="Tests and the simulator only.",
    ),
    Option(
        "jobs.postgres", _M,
        B("Postgres job queue (SKIP LOCKED)", "قائمة مهام في بوستغريس (SKIP LOCKED)"),
        "py:kazsocial.modules.jobs.adapters.postgres:PostgresJobQueue",
        requires=("storage.postgres",),
        notes="The default: no extra service to run.",
    ),
    Option(
        "jobs.priority_lanes", _M, B("Priority lanes", "مسارات الأولوية"),
        "py:kazsocial.modules.jobs.ports:Lane",
    ),
    Option(
        "jobs.rabbitmq", _M, B("RabbitMQ job queue", "قائمة مهام على RabbitMQ"),
        "py:kazsocial.modules.jobs.adapters.rabbitmq:RabbitMqJobQueue",
    ),
    Option(
        "jobs.reaper", _M, B("Requeue jobs of dead workers", "إعادة جدولة مهام العمّال المتوقفين"),
        "py:kazsocial.modules.jobs.ports:JobQueuePort.reap_expired",
    ),
    Option(
        "jobs.redis", _M, B("Redis job queue", "قائمة مهام على Redis"),
        "py:kazsocial.modules.jobs.adapters.redis:RedisJobQueue",
    ),
    Option(
        "jobs.retries", _M, B("Retries with backoff", "إعادة المحاولة مع مهلة متزايدة"),
        "py:kazsocial.modules.jobs.ports:RetryPolicy",
    ),
    Option(
        "jobs.supervisor.asyncio", _M, B("Background task supervisor", "مشرف المهام الخلفية"),
        "py:kazsocial.modules.jobs.adapters.supervisor:AsyncioSupervisor",
    ),
    # --- calendars, holidays and recurrence (moved from scheduling) ---
    Option(
        'jobs.calendar.gregorian',
        _M,
        B('Gregorian calendar', 'التقويم الميلادي'),
        'py:kazsocial.modules.jobs.adapters.calendars:GregorianCalendar',
    ),
    Option(
        'jobs.calendar.hijri_announced',
        _M,
        B('Hijri calendar as announced (moon sighting)', 'التقويم الهجري المعلن (رؤية الهلال)'),
        'py:kazsocial.modules.jobs.adapters.calendars:AnnouncedHijriCalendar',
        requires=('jobs.calendar.umm_al_qura', 'jobs.holidays.table'),
    ),
    Option(
        'jobs.calendar.hijri_civil',
        _M,
        B('Hijri calendar (arithmetic, civil epoch)', 'التقويم الهجري الحسابي (الحقبة المدنية)'),
        'py:kazsocial.modules.jobs.adapters.calendars:CivilHijriCalendar',
    ),
    Option(
        'jobs.calendar.hijri_tabular',
        _M,
        B('Hijri calendar (arithmetic, astronomical epoch)', 'التقويم الهجري الحسابي (الحقبة الفلكية)'),
        'py:kazsocial.modules.jobs.adapters.calendars:TabularHijriCalendar',
    ),
    Option(
        'jobs.calendar.umm_al_qura',
        _M,
        B('Hijri calendar (Umm al-Qura)', 'التقويم الهجري (أم القرى)'),
        'py:kazsocial.modules.jobs.adapters.calendars:UmmAlQuraCalendar',
    ),
    Option('jobs.calendars', _M, B('Holiday calendars', 'تقويمات العطل'), 'table:calendars'),
    Option(
        'jobs.holidays.ae',
        _M,
        B('United Arab Emirates holidays', 'عطل الإمارات العربية المتحدة'),
        'py:kazsocial.modules.jobs.services.holidays:UNITED_ARAB_EMIRATES',
    ),
    Option(
        'jobs.holidays.bh',
        _M,
        B('Bahrain holidays', 'عطل البحرين'),
        'py:kazsocial.modules.jobs.services.holidays:BAHRAIN',
    ),
    Option(
        'jobs.holidays.ics',
        _M,
        B('Holidays from an iCalendar feed', 'العطل من موجز iCalendar'),
        'py:kazsocial.modules.jobs.adapters.holidays:IcsHolidaySource',
    ),
    Option(
        'jobs.holidays.kw',
        _M,
        B('Kuwait holidays', 'عطل الكويت'),
        'py:kazsocial.modules.jobs.services.holidays:KUWAIT',
    ),
    Option(
        'jobs.holidays.om',
        _M,
        B('Oman holidays', 'عطل سلطنة عُمان'),
        'py:kazsocial.modules.jobs.services.holidays:OMAN',
    ),
    Option(
        'jobs.holidays.python_holidays',
        _M,
        B('Holidays from the holidays package', 'العطل من حزمة holidays'),
        'py:kazsocial.modules.jobs.adapters.holidays:PythonHolidaysSource',
        notes='Moon-sighted holidays move by a day or two: confirm them in the table source.',
    ),
    Option(
        'jobs.holidays.qa',
        _M,
        B('Qatar holidays', 'عطل قطر'),
        'py:kazsocial.modules.jobs.services.holidays:QATAR',
    ),
    Option(
        'jobs.holidays.sa',
        _M,
        B('Saudi Arabia holidays', 'عطل المملكة العربية السعودية'),
        'py:kazsocial.modules.jobs.services.holidays:SAUDI_ARABIA',
    ),
    Option(
        'jobs.holidays.table',
        _M,
        B('Holidays entered by the organisation', 'عطل تُدخلها الجهة'),
        'py:kazsocial.modules.jobs.adapters.holidays:TableHolidaySource',
    ),
    Option(
        'jobs.recurrence.cron',
        _M,
        B('Cron schedules', 'جداول cron الزمنية'),
        'py:kazsocial.modules.jobs.adapters.recurrence:CronRecurrence',
    ),
    Option(
        'jobs.recurrence.rrule',
        _M,
        B('Recurrence rules (RRULE)', 'قواعد التكرار (RRULE)'),
        'py:kazsocial.modules.jobs.adapters.recurrence:RRuleRecurrence',
    ),
    Option(
        'jobs.weekends',
        _M,
        B('Weekend rules per country', 'قواعد عطلة نهاية الأسبوع لكل دولة'),
        'py:kazsocial.modules.jobs.services.holidays:CountryHolidays',
    ),
    Option(
        'jobs.calendar.store.postgres',
        _M,
        B('Calendar days in Postgres', 'أيام التقويم في Postgres'),
        'py:kazsocial.modules.jobs.adapters.postgres:PostgresCalendarStore',
        requires=('storage.postgres',),
    ),
)
