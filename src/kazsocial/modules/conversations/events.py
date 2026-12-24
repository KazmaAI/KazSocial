"""The event types this module writes to the outbox.

Network modules write the "on the network" events here too, so memory and
privacy react to a deletion without knowing which network it came from.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("conversations.account_connected", B("Account connected", "رُبط حساب")),
    Declaration("conversations.account_disconnected", B("Account disconnected", "فُصل حساب")),
    Declaration("conversations.account_status_changed", B("Account status changed", "تغيّرت حالة حساب")),
    Declaration("conversations.interaction_received", B("Interaction received", "وصل تفاعل")),
    Declaration("conversations.content_deleted_on_network",
                B("Content deleted on the network", "حُذف محتوى على المنصة"),
                "Payload: network, account, external_id, kind, at. "
                "kind is deleted, withheld, protected or suspended. No content."),
    Declaration("conversations.person_deleted_on_network",
                B("Person deleted on the network", "حُذف حساب شخص على المنصة"),
                "Payload: network, account, external_id, kind, at. "
                "kind is deleted, withheld, protected or suspended. No content."),
    Declaration("conversations.identity_link_proposed", B("Identity link proposed", "اقتُرح ربط هوية")),
    Declaration("conversations.identity_link_confirmed", B("Identity link consented", "وُوفق على ربط هوية")),
    Declaration("conversations.identity_link_revoked", B("Identity link revoked", "أُلغي ربط هوية")),
    Declaration("conversations.draft_created", B("Draft created", "أُنشئت مسودة")),
    Declaration("conversations.draft_state_changed", B("Draft state changed", "تغيّرت حالة مسودة")),
    Declaration("conversations.publication_published", B("Published", "نُشر")),
    Declaration("conversations.publication_failed", B("Publication failed", "فشل النشر")),
    Declaration("conversations.publication_outcome_unknown",
                B("Publication outcome unknown", "نتيجة النشر غير معروفة")),
    Declaration("conversations.inbox_item_updated", B("Inbox item updated", "حُدّث عنصر في صندوق الوارد")),
    Declaration("conversations.account_restricted", B("Account restricted", "قُيّد حساب")),
    Declaration("conversations.account_access_revoked",
                B("Access to an account revoked", "أُلغي الوصول إلى حساب")),
    Declaration("conversations.draft_updated", B("Draft updated", "عُدّلت مسودة")),
    Declaration("conversations.publication_deleted", B("Publication deleted", "حُذف منشور")),
    Declaration("conversations.reply_published", B("Reply published", "نُشر رد")),
    Declaration("conversations.mention_received", B("Mention received", "وصلت إشارة إلى الحساب")),
    Declaration("conversations.private_received", B("Private message received", "وصلت رسالة خاصة")),
    Declaration("conversations.private_sent", B("Private message sent", "أُرسلت رسالة خاصة")),
    Declaration("conversations.person_seen", B("Person seen", "رُصد شخص")),
)
