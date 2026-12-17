"""Options for Messenger. Every one is a stub."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_AREA = "networks.messenger"


def _o(option_id: str, en: str, ar: str, anchor: str, notes: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes)


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("messenger.network", "Messenger", "ماسنجر",
       "kazmax.modules.networks.messenger.adapters.network:MessengerNetwork",
       "Official HTTP API. Unwired."),
    _o("messenger.deletion", "Clear a deletion on Messenger",
       "مسح حذف على ماسنجر",
       "kazmax.modules.networks.messenger.kinds:on_network_deletion",
       "No content copy is stored here."),
    _table("messenger.table.account_details", "messenger_account_details",
           "Messenger account details", "تفاصيل حساب ماسنجر"),
    _o("messenger.approval.human_agent",
       "Approval: A person replies within 7 days",
       "اعتماد: شخص يرد خلال 7 أيام",
       "kazmax.modules.networks.messenger.kinds:ACTION_KINDS",
       "Kind: messenger.human_agent"),
    _o("messenger.approval.private_reply",
       "Approval: One private reply to a comment",
       "اعتماد: رد خاص واحد على تعليق",
       "kazmax.modules.networks.messenger.kinds:ACTION_KINDS",
       "Kind: messenger.private_reply"),
    _o("messenger.floor.engaged_first",
       "Reply only after the person acts",
       "الرد فقط بعد أن يتصرف الشخص",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.standard_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.human_agent",
       "The human-agent tag is a person, manually",
       "وسم الوكيل البشري لشخص، يدويًا",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.disclosure",
       "Say when the reply is automated",
       "اذكر متى يكون الرد آليًا",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.respond_quickly",
       "An automated bot answers within 30 seconds",
       "الروبوت الآلي يجيب خلال 30 ثانية",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.one_private_reply",
       "One private reply to a comment",
       "رد خاص واحد على تعليق",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.one_time_notice",
       "One follow-up after the person asks",
       "متابعة واحدة بعد أن يطلب الشخص",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
    _o("messenger.floor.no_public_post",
       "No public feed post",
       "لا منشور في خلاصة عامة",
       "kazmax.modules.networks.messenger.kinds:FLOORS"),
)
