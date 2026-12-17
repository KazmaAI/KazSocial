"""The event types this module writes to the outbox.

Network modules write the "on the network" events here too, so memory and
privacy react to a deletion without knowing which network it came from.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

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
)
