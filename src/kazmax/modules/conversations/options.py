"""Options of the conversations module."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option, Status

_M = "conversations"
_P = "py:kazmax.modules.conversations"


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _M, B(f"Table: {en}", f"جدول: {ar}"), f"table:{table}")


OPTIONS: tuple[Option, ...] = (
    Option("conversations.network_contract", _M,
           B("The contract every network module implements", "العقد الذي تنفذه كل وحدة منصة"),
           f"{_P}.ports:NetworkPort", Status.WIRED,
           notes="Capabilities, floors, sign-in, intake, publishing with a permit, reconciling, deletions."),
    Option("conversations.store_contract", _M,
           B("The shared store of every network's conversations", "المخزن المشترك لمحادثات كل المنصات"),
           f"{_P}.ports:ConversationStorePort", Status.WIRED),
    Option("conversations.store.postgres", _M,
           B("Conversations in Postgres", "المحادثات في Postgres"),
           f"{_P}.adapters.postgres:PostgresConversationStore"),
    Option("conversations.store.in_memory", _M,
           B("Conversations in the process", "المحادثات داخل العملية"),
           f"{_P}.adapters.in_memory:InMemoryConversationStore"),
    Option("conversations.network.simulated", _M,
           B("A made-up network for tests and demos", "منصة وهمية للاختبار والعرض"),
           f"{_P}.adapters.simulated:SimulatedNetwork",
           notes="Made-up content only: X's terms forbid real X content in the repository."),
    Option("conversations.identity_links.consent", _M,
           B("Identity links across networks, only with consent",
             "ربط الهوية عبر المنصات بموافقة صاحبها فقط"),
           f"{_P}.ports:ConversationStorePort.confirm_link",
           requires=("conversations.store.postgres",),
           notes="X's terms: matching an X user to an identity outside X needs their opt-in."),
    Option("conversations.person_counts", _M,
           B("How often a person interacted, by kind", "عدد تفاعلات الشخص حسب النوع"),
           f"{_P}.ports:ConversationStorePort.person_interactions",
           notes="'You summoned me 11 times', counted from stored interactions."),
    _table("conversations.table.accounts", "conv_accounts", "connected accounts", "الحسابات المرتبطة"),
    _table("conversations.table.people", "conv_people", "people on networks", "الأشخاص على المنصات"),
    _table("conversations.table.handles", "conv_handles", "handle history", "سجل المعرّفات"),
    _table("conversations.table.identity_links", "conv_identity_links", "identity links", "روابط الهوية"),
    _table("conversations.table.interactions", "conv_interactions", "interactions", "التفاعلات"),
    _table("conversations.table.threads", "conv_threads", "conversations", "المحادثات"),
    _table("conversations.table.drafts", "conv_drafts", "drafts", "المسودات"),
    _table("conversations.table.draft_versions", "conv_draft_versions", "draft versions", "نسخ المسودات"),
    _table("conversations.table.publications", "conv_publications", "publications", "المنشورات"),
    _table("conversations.table.inbox_items", "conv_inbox_items", "inbox items", "عناصر صندوق الوارد"),
    _table("conversations.table.intake_cursors", "conv_intake_cursors", "intake cursors", "مؤشرات الاستقبال"),
    Option("conversations.intake.advance", _M,
           B("Advance an intake cursor with the interactions it covers",
             "تقديم مؤشر الاستقبال مع التفاعلات التي يغطيها"),
           f"{_P}.ports:ConversationStorePort.advance_intake",
           notes="The cursor moves only in the same transaction that stores those interactions."),
)
