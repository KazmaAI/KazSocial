"""Options of the behaviour module.

Moved from ``kazsocial/options/areas/intelligence.py`` (areas behaviour); the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

_M = "behaviour"

OPTIONS: tuple[Option, ...] = (
    Option(
        'behaviour.occasions.islamic',
        _M,
        B('Islamic occasions', 'المناسبات الإسلامية'),
        'py:kazsocial.modules.behaviour.adapters.occasions:IslamicOccasions',
        notes=('Ramadan, the Eids, the Day of Arafah and the Hijri New Year from the Hijri calendar, '
               'corrected by the dates the authorities announce.'),
    ),
    Option(
        'behaviour.occasions.calendars',
        _M,
        B("The organisation's calendars", 'تقويمات الجهة'),
        'py:kazsocial.modules.behaviour.adapters.occasions:CalendarTableOccasions',
        notes="The scheduling area's calendars and calendar_days tables (holidays, national days, mourning).",
    ),
    Option(
        'behaviour.occasions.nager_date',
        _M,
        B('Public holidays: Nager.Date', 'العطل الرسمية: Nager.Date'),
        'py:kazsocial.modules.behaviour.adapters.occasions:NagerDateOccasions',
        notes='The Nager.Date public holiday API, self-hostable.',
    ),
    Option(
        'behaviour.occasions.calendarific',
        _M,
        B('Public holidays: Calendarific', 'العطل الرسمية: Calendarific'),
        'py:kazsocial.modules.behaviour.adapters.occasions:CalendarificOccasions',
        notes='The Calendarific holidays API.',
    ),
    Option(
        'behaviour.store.postgres',
        _M,
        B('Behaviour rules in Postgres', 'قواعد السلوك في Postgres'),
        'py:kazsocial.modules.behaviour.adapters.behaviour_store:PostgresBehaviourStore',
        notes=('personas, brand_voices, stances, subject_policies, reply_styles, response_templates, '
               "escalation_rules, quiet_hours and blackout_periods, through the platform's "
               'DatabasePort.'),
    ),
    Option(
        'behaviour.occasions',
        _M,
        B('Occasions calendar', 'تقويم المناسبات'),
        'py:kazsocial.modules.behaviour.services.occasions:OccasionService.current',
    ),
    Option(
        'behaviour.occasions.greeting',
        _M,
        B('Occasion greetings', 'التهاني بالمناسبات'),
        'py:kazsocial.modules.behaviour.services.occasions:OccasionService.greeting',
    ),
    Option(
        'behaviour.occasions.ramadan_hours',
        _M,
        B('Ramadan posting hours', 'ساعات النشر في رمضان'),
        'py:kazsocial.modules.behaviour.services.occasions:OccasionService.ramadan_hours',
    ),
    Option(
        'behaviour.profile',
        _M,
        B('Behaviour profile per account', 'ملف السلوك لكل حساب'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.profile_for',
    ),
    Option(
        'behaviour.personas',
        _M,
        B('Personas', 'الشخصيات'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_persona',
    ),
    Option(
        'behaviour.brand_voice',
        _M,
        B('Brand voice', 'أسلوب الهوية'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_brand_voice',
    ),
    Option(
        'behaviour.reply_styles',
        _M,
        B('Reply styles', 'أنماط الردود'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_reply_style',
    ),
    Option(
        'behaviour.response_templates',
        _M,
        B('Response templates', 'قوالب الردود'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_template',
    ),
    Option(
        'behaviour.archive',
        _M,
        B('Archive behaviour rules', 'أرشفة قواعد السلوك'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.archive',
    ),
    Option(
        'behaviour.automation_disclosure',
        _M,
        B('Automated account notice', 'التنويه بأن الحساب آلي'),
        'py:kazsocial.modules.behaviour.services.profile:BehaviourService.automation_disclosure',
        notes="The network's automation rules ask automated accounts to say so.",
    ),
    Option(
        'behaviour.stances',
        _M,
        B('Declared stances: no invented opinions', 'المواقف المعلنة: لا آراء مختلقة'),
        'py:kazsocial.modules.behaviour.services.stances:StanceService.stance_for',
        notes="Port from Kazma's x_api/stance.py.",
    ),
    Option(
        'behaviour.stances.declare',
        _M,
        B('Declare a stance', 'إعلان موقف'),
        'py:kazsocial.modules.behaviour.services.stances:StanceService.declare',
    ),
    Option(
        'behaviour.stances.no_opinion',
        _M,
        B('No-opinion reply', 'رد عدم إبداء الرأي'),
        'py:kazsocial.modules.behaviour.services.stances:StanceService.no_opinion_reply',
    ),
    Option(
        'behaviour.reply_style',
        _M,
        B('Reply style choice', 'اختيار نمط الرد'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.choose_style',
        notes="Port from Kazma's x_api/reply_style.py.",
    ),
    Option(
        'behaviour.templates.fill',
        _M,
        B('Template filling', 'تعبئة القوالب'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.fill_template',
    ),
    Option(
        'behaviour.brand_voice.check',
        _M,
        B('Brand voice check', 'فحص أسلوب الهوية'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.check_voice',
    ),
    Option(
        'behaviour.policy.emoji',
        _M,
        B('Emoji rule', 'قاعدة الرموز التعبيرية'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.check_emoji',
    ),
    Option(
        'behaviour.policy.hashtags',
        _M,
        B('Hashtag rule', 'قاعدة الوسوم'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.check_hashtags',
    ),
    Option(
        'behaviour.policy.links',
        _M,
        B('Link rule', 'قاعدة الروابط'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.check_links',
    ),
    Option(
        'behaviour.disclaimers',
        _M,
        B('Legal disclaimers', 'إخلاء المسؤولية القانونية'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.add_disclaimer',
    ),
    Option(
        'behaviour.occasion_tone',
        _M,
        B('Ramadan and occasion tone', 'نبرة رمضان والمناسبات'),
        'py:kazsocial.modules.behaviour.services.style:StyleService.occasion_voice',
    ),
    Option(
        'behaviour.occasion.ramadan',
        _M,
        B('Occasion: Ramadan', 'مناسبة: شهر رمضان'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.RAMADAN',
    ),
    Option(
        'behaviour.occasion.eid_al_fitr',
        _M,
        B('Occasion: Eid al-Fitr', 'مناسبة: عيد الفطر'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.EID_AL_FITR',
    ),
    Option(
        'behaviour.occasion.eid_al_adha',
        _M,
        B('Occasion: Eid al-Adha', 'مناسبة: عيد الأضحى'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.EID_AL_ADHA',
    ),
    Option(
        'behaviour.occasion.day_of_arafah',
        _M,
        B('Occasion: Day of Arafah', 'مناسبة: يوم عرفة'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.DAY_OF_ARAFAH',
    ),
    Option(
        'behaviour.occasion.hijri_new_year',
        _M,
        B('Occasion: Hijri New Year', 'مناسبة: رأس السنة الهجرية'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.HIJRI_NEW_YEAR',
    ),
    Option(
        'behaviour.occasion.national_day',
        _M,
        B('Occasion: National Day', 'مناسبة: اليوم الوطني'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.NATIONAL_DAY',
    ),
    Option(
        'behaviour.occasion.public_holiday',
        _M,
        B('Occasion: Public holiday', 'مناسبة: عطلة رسمية'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.PUBLIC_HOLIDAY',
    ),
    Option(
        'behaviour.occasion.mourning',
        _M,
        B('Occasion: Mourning', 'مناسبة: حداد'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.MOURNING',
    ),
    Option(
        'behaviour.occasion.election',
        _M,
        B('Occasion: Election', 'مناسبة: انتخابات'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.ELECTION',
    ),
    Option(
        'behaviour.occasion.custom',
        _M,
        B('Occasion: Other occasion', 'مناسبة: مناسبة أخرى'),
        'py:kazsocial.modules.behaviour.ports:OccasionKind.CUSTOM',
    ),
    Option('behaviour.data.personas', _M, B('Personas', 'الشخصيات'), 'table:personas'),
    Option('behaviour.data.brand_voices', _M, B('Brand voices', 'أساليب الهوية'), 'table:brand_voices'),
    Option('behaviour.data.stances', _M, B('Stances', 'المواقف'), 'table:stances'),
    Option('behaviour.data.reply_styles', _M, B('Reply styles', 'أنماط الردود'), 'table:reply_styles'),
    Option(
        'behaviour.data.response_templates',
        _M,
        B('Response templates', 'قوالب الردود'),
        'table:response_templates',
    ),
    # --- reply language, dialect, draft kinds and review findings (moved from the agent) ---
    Option(
        'behaviour.language.reply.match_asker',
        _M,
        B("Reply language: The asker's language", 'لغة الرد: لغة السائل'),
        'py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.MATCH_ASKER',
    ),
    Option(
        'behaviour.language.reply.account_default',
        _M,
        B("Reply language: The account's language", 'لغة الرد: لغة الحساب'),
        'py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ACCOUNT_DEFAULT',
    ),
    Option(
        'behaviour.language.reply.english',
        _M,
        B('Reply language: English', 'لغة الرد: الإنجليزية'),
        'py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ENGLISH',
    ),
    Option(
        'behaviour.language.reply.arabic',
        _M,
        B('Reply language: Arabic', 'لغة الرد: العربية'),
        'py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ARABIC',
    ),
    Option(
        'behaviour.language.reply.both',
        _M,
        B('Reply language: Both languages', 'لغة الرد: اللغتان معًا'),
        'py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.BOTH',
    ),
    Option(
        'behaviour.dialect.reply.always_msa',
        _M,
        B('Arabic in replies: Always Modern Standard', 'العربية في الردود: الفصحى دائمًا'),
        'py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.ALWAYS_MSA',
    ),
    Option(
        'behaviour.dialect.reply.light_gulf',
        _M,
        B('Arabic in replies: Light Gulf', 'العربية في الردود: خليجية خفيفة'),
        'py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.LIGHT_GULF',
    ),
    Option(
        'behaviour.dialect.reply.mirror_asker',
        _M,
        B('Arabic in replies: Like the asker', 'العربية في الردود: مثل السائل'),
        'py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.MIRROR_ASKER',
    ),
)
