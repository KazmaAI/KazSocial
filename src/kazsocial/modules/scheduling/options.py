"""Options of the scheduling module.

Moved from ``kazsocial/options/areas/platform.py`` (area scheduling); the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_M = "scheduling"

OPTIONS: tuple[Option, ...] = (
    Option(
        'schedule.blackouts',
        _M,
        B('Respect blackouts, quiet hours and holidays', 'احترام فترات الحظر وساعات الهدوء والعطل'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.blocked_by',
    ),
    Option(
        'schedule.campaigns',
        _M,
        B('Campaigns', 'الحملات'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.create',
    ),
    Option(
        'schedule.campaigns.cancel',
        _M,
        B('Cancel a campaign', 'إلغاء حملة'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.cancel',
    ),
    Option(
        'schedule.campaigns.finish',
        _M,
        B('Finish a campaign', 'إنهاء حملة'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.finish',
    ),
    Option(
        'schedule.campaigns.pause',
        _M,
        B('Pause a campaign', 'إيقاف حملة مؤقتًا'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.pause',
    ),
    Option(
        'schedule.campaigns.resume',
        _M,
        B('Resume a campaign', 'استئناف حملة'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.resume',
    ),
    Option(
        'schedule.campaigns.start',
        _M,
        B('Start a campaign', 'بدء حملة'),
        'py:kazsocial.modules.scheduling.services.campaigns:CampaignService.start',
    ),
    Option(
        'schedule.cancel',
        _M,
        B('Cancel a schedule', 'إلغاء جدول'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.cancel',
    ),
    Option(
        'schedule.dual_calendar',
        _M,
        B('Dates in Hijri and Gregorian', 'التواريخ بالهجري والميلادي'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.describe_date',
        requires=('jobs.calendar.umm_al_qura',),
    ),
    Option(
        'schedule.next_allowed',
        _M,
        B('Next allowed posting time', 'أقرب وقت مسموح فيه بالنشر'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.next_allowed_time',
    ),
    Option(
        'schedule.once',
        _M,
        B('One-off scheduled posts', 'منشورات مجدولة لمرة واحدة'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.schedule_once',
    ),
    Option(
        'schedule.pause',
        _M,
        B('Pause a schedule', 'إيقاف جدول مؤقتًا'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.pause',
    ),
    Option(
        'schedule.recurring',
        _M,
        B('Recurring schedules', 'جداول متكررة'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.schedule_recurring',
    ),
    Option(
        'schedule.reschedule',
        _M,
        B('Move a scheduled post', 'تغيير موعد منشور مجدول'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.reschedule',
    ),
    Option(
        'schedule.resume',
        _M,
        B('Resume a schedule', 'استئناف جدول'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.resume',
    ),
    Option(
        'schedule.slots',
        _M,
        B('Posting slot queues', 'طوابير مواعيد النشر'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.define_slots',
    ),
    Option(
        'schedule.slots.fill',
        _M,
        B('Fill the next free slot', 'ملء أقرب موعد شاغر'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.fill_next_slot',
    ),
    Option(
        'schedule.store.postgres',
        _M,
        B('Schedules and campaigns in Postgres', 'الجداول الزمنية والحملات في بوستغريس'),
        'py:kazsocial.modules.scheduling.adapters.scheduling:PostgresScheduleStore',
        requires=('storage.postgres',),
    ),
    Option(
        'schedule.tick',
        _M,
        B('Fire due schedules', 'تنفيذ الجداول المستحقة'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.fire_due',
        requires=('jobs.leader_election',),
    ),
    Option(
        'schedule.time_zones',
        _M,
        B('Time zones per schedule and member', 'المناطق الزمنية لكل جدول وعضو'),
        'py:kazsocial.modules.scheduling.services.service:SchedulingService.local_time',
    ),
)
