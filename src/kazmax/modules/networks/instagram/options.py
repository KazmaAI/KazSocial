"""Options for Instagram. Every one is a stub."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_AREA = "networks.instagram"


def _o(option_id: str, en: str, ar: str, anchor: str, notes: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes)


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("instagram.network", "Instagram", "إنستغرام",
       "kazmax.modules.networks.instagram.adapters.network:InstagramNetwork",
       "Official HTTP API. Unwired."),
    _o("instagram.deletion", "Clear a deletion on Instagram",
       "مسح حذف على إنستغرام",
       "kazmax.modules.networks.instagram.kinds:on_network_deletion",
       "No content copy is stored here."),
    _table("instagram.table.account_details", "instagram_account_details",
           "Instagram account details", "تفاصيل حساب إنستغرام"),
    _o("instagram.approval.private_reply",
       "Approval: One private reply to a comment",
       "اعتماد: رد خاص واحد على تعليق",
       "kazmax.modules.networks.instagram.kinds:ACTION_KINDS",
       "Kind: instagram.private_reply"),
    _o("instagram.floor.engaged_first",
       "Reply only after the person acts",
       "الرد فقط بعد أن يتصرف الشخص",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.standard_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.human_agent",
       "The human-agent tag is a person, manually",
       "وسم الوكيل البشري لشخص، يدويًا",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.disclosure",
       "Say when the reply is automated",
       "اذكر متى يكون الرد آليًا",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.one_private_reply",
       "One private reply to a comment",
       "رد خاص واحد على تعليق",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.no_news_or_sponsor",
       "No news, sponsored or one-time notification",
       "لا أخبار ولا إعلان مدفوع ولا إشعار لمرة واحدة",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.human_escalation",
       "A person can take over the conversation",
       "يمكن لشخص أن يتولى المحادثة",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
    _o("instagram.floor.no_public_post",
       "No public feed post",
       "لا منشور في خلاصة عامة",
       "kazmax.modules.networks.instagram.kinds:FLOORS"),
)
