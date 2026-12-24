"""The event types this module writes for schedules and campaigns."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("schedule.post_scheduled", B("Post scheduled", "جُدول منشور")),
    Declaration("schedule.paused", B("Schedule paused", "أُوقف جدول مؤقتًا")),
    Declaration("schedule.resumed", B("Schedule resumed", "استُؤنف جدول")),
    Declaration("schedule.campaign_started", B("Campaign started", "بدأت حملة")),
    Declaration("schedule.campaign_paused", B("Campaign paused", "أُوقفت حملة مؤقتًا")),
    Declaration("schedule.campaign_resumed", B("Campaign resumed", "استُؤنفت حملة")),
    Declaration("schedule.campaign_cancelled", B("Campaign cancelled", "أُلغيت حملة")),
    Declaration("schedule.campaign_finished", B("Campaign finished", "انتهت حملة")),
)
