"""Options for Messenger."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "networks.messenger"


def _o(
    option_id: str, en: str, ar: str, anchor: str, notes: str = "", *, action: str = "",
    status: Status = Status.STUB,
) -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes, action=action,
                  status=status)


_CLASS = "kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork"


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _AREA, B(en, ar), "table:" + table,
                  notes=f"The {table} table (docs/06-architecture.md).")


OPTIONS = (
    _o("messenger.network", "Messenger", "ماسنجر",
       _CLASS, "Official HTTP API. A method with its own stub option is not wired.",
       status=Status.WIRED),
    *(
        _o(f"messenger.network.{name}", en, ar, f"{_CLASS}.{name}", notes=note)
        for name, en, ar, note in (
            ("fetch_new", "Poll Messenger", "استطلاع ماسنجر", "Messages arrive by webhook."),
            ("publish", "Publish on Messenger", "النشر على ماسنجر", "Messenger has no posts."),
            ("reply", "Reply in public on Messenger", "الرد العلني على ماسنجر",
             "Messenger has no public reply."),
            ("delete", "Delete on Messenger", "الحذف على ماسنجر", "No page read offers it."),
            ("deletions", "List Messenger deletions", "سرد محذوفات ماسنجر",
             "No page read offers a list or an unsend event."),
        )
    ),
    _o("messenger.deletion", "Clear a deletion on Messenger",
       "مسح حذف على ماسنجر",
       "kazsocial.modules.networks.messenger.kinds:on_network_deletion",
       "No content copy is stored here."),
    _table("messenger.table.account_details", "messenger_account_details",
           "Messenger account details", "تفاصيل حساب ماسنجر"),
    _o("messenger.approval.human_agent",
       "Approval: A person replies within 7 days",
       "اعتماد: شخص يرد خلال 7 أيام",
       "kazsocial.modules.networks.messenger.kinds:ACTION_KINDS",
       action="messenger.human_agent"),
    _o("messenger.approval.private_reply",
       "Approval: One private reply to a comment",
       "اعتماد: رد خاص واحد على تعليق",
       "kazsocial.modules.networks.messenger.kinds:ACTION_KINDS",
       action="messenger.private_reply"),
    _o("messenger.floor.engaged_first",
       "Reply only after the person acts",
       "الرد فقط بعد أن يتصرف الشخص",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.standard_window",
       "A free-form reply only inside the reply window",
       "رد حر فقط داخل نافذة الرد",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.human_agent",
       "The human-agent tag is a person, manually",
       "وسم الوكيل البشري لشخص، يدويًا",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.disclosure",
       "Say when the reply is automated",
       "اذكر متى يكون الرد آليًا",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.respond_quickly",
       "An automated bot answers within 30 seconds",
       "الروبوت الآلي يجيب خلال 30 ثانية",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.one_private_reply",
       "One private reply to a comment",
       "رد خاص واحد على تعليق",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
    _o("messenger.floor.one_time_notice",
       "One follow-up after the person asks",
       "متابعة واحدة بعد أن يطلب الشخص",
       "kazsocial.modules.networks.messenger.kinds:FLOORS", status=Status.WIRED),
)
