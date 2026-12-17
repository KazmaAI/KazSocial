"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_AREA = "bluesky.network"
_PKG = "kazmax_bluesky_network"


def _py(option_id: str, en: str, ar: str, anchor: str, notes: str = "") -> Option:
    return Option(option_id, _AREA, B(en, ar), "py:" + anchor, notes=notes)


_KINDS = f"{_PKG}.kinds"

OPTIONS = (
    _py("bluesky.network", "Bluesky", "بلوسكاي",
        f"{_PKG}.adapters.network:BlueskyNetwork",
        "NetworkPort stub. Nothing is sent until a method is wired."),
    _py("bluesky.deletion", "Clear a deletion", "مسح حذف",
        f"{_KINDS}:on_network_deletion",
        "The SQL trigger listens for kind and lifted_at."),
    _py("bluesky.mention", "A mention", "إشارة",
        f"{_KINDS}:INTERACTION_KINDS"),
    _py("bluesky.reply_in", "A reply that arrived", "رد وارد",
        f"{_KINDS}:INTERACTION_KINDS"),
    _py("bluesky.quote_in", "A quote that arrived", "اقتباس وارد",
        f"{_KINDS}:INTERACTION_KINDS"),
    _py("bluesky.direct_message", "A direct message", "رسالة خاصة",
        f"{_KINDS}:INTERACTION_KINDS",
        "Private. The migration inserts the kind."),
    _py("bluesky.publish", "Publish", "نشر",
        f"{_KINDS}:PUBLIC_ACTIONS",
        "A public action. NetworkPort.publish."),
    _py("bluesky.reply", "Reply", "رد",
        f"{_KINDS}:PUBLIC_ACTIONS",
        "A public reply. NetworkPort.reply."),
    _py("bluesky.quote", "Quote", "اقتباس",
        f"{_KINDS}:PUBLIC_ACTIONS"),
    _py("bluesky.repost", "Repost", "إعادة نشر",
        f"{_KINDS}:PUBLIC_ACTIONS"),
    _py("bluesky.like", "Like", "إعجاب",
        f"{_KINDS}:PUBLIC_ACTIONS",
        "Not a new method on NetworkPort."),
    _py("bluesky.follow", "Follow", "متابعة",
        f"{_KINDS}:PUBLIC_ACTIONS"),
    _py("bluesky.block", "Block", "حظر",
        f"{_KINDS}:PUBLIC_ACTIONS"),
    _py("bluesky.mute", "Mute", "كتم",
        f"{_KINDS}:ACTION_KINDS",
        "Private. Not a public action."),
    _py("bluesky.send_private", "Send a direct message", "إرسال رسالة خاصة",
        f"{_KINDS}:ACTION_KINDS",
        "NetworkPort.send_private. Not a public action."),
    _py("bluesky.delete", "Delete", "حذف",
        f"{_KINDS}:PUBLIC_ACTIONS",
        "NetworkPort.delete."),
    _py("bluesky.floor.no_spam", "No automated or bulk interactions",
        "لا تفاعل آلي أو جماعي", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.no_impersonation", "No impersonation", "لا انتحال",
        f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.community_safety", "Community safety rules",
        "قواعد سلامة المجتمع", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.no_infringement", "No copyright or trademark infringement",
        "لا انتهاك لحقوق النشر أو العلامات", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.private_consent", "Private text needs consent",
        "النص الخاص يحتاج إلى موافقة", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.posts_are_public", "Posts are public", "المنشورات علنية",
        f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.delete_on_request", "Delete content a person asked to delete",
        "احذف المحتوى الذي طلب صاحبه حذفه", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.rate_limits", "Stay within the stated rate limits",
        "التزم بحدود المعدل المعلنة", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.stated_maxima", "Stay within the stated size limits",
        "التزم بالحدود المعلنة للحجم", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.no_account_password", "Do not store the account password",
        "لا تخزن كلمة مرور الحساب", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.label_adult", "Label adult content", "ضع وصفا للمحتوى البالغ",
        f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.disclose_commercial", "Disclose commercial content",
        "أفصح عن المحتوى التجاري", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.no_training", "Do not train on Bluesky content",
        "لا تدرّب على محتوى بلوسكاي", f"{_KINDS}:FLOORS",
        "Stricter reading. The pages that were opened do not state this."),
    _py("bluesky.floor.minimum_age", "Minimum age is 13", "الحد الأدنى للعمر 13",
        f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.no_api_abuse", "Do not bypass or disrupt the API",
        "لا تتجاوز الواجهة ولا تعطلها", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.trademark", "Do not brand the product as Bluesky",
        "لا تجعل اسم المنتج بلوسكاي", f"{_KINDS}:FLOORS"),
    _py("bluesky.floor.reports", "Keep a report path and a monitored contact",
        "أبق مسار إبلاغ وجهة اتصال مراقبة", f"{_KINDS}:FLOORS"),
    _py("bluesky.held.app_password", "App-password sign-in stays off",
        "يبقى دخول كلمة مرور التطبيق متوقفا", f"{_KINDS}:HELD"),
    Option("bluesky.table.notes", _AREA, B("Stored notes", "ملاحظات مخزنة"),
           "table:bluesky_notes"),
)
