"""The event types this module writes to the outbox."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration(
        "channel.card_not_cleared", B("A staff card still holds removed words",
                                       "بطاقة موظفين ما زالت تحمل كلاما أُزيل"),
    ),
)
