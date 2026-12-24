"""The event types this module writes for webhook delivery."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("events.webhook_failed", B("Webhook delivery failed", "فشل تسليم خطاف ويب")),
    Declaration("events.webhook_endpoint_disabled",
                B("Webhook endpoint disabled", "عُطّلت نقطة استقبال خطاف ويب")),
)
