"""What each setting means, in both languages, beside its declared name."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.conversations.settings import SETTINGS as _CONVERSATIONS
from kazsocial.modules.governor.settings import SETTINGS as _GOVERNOR
from kazsocial.modules.moderation.settings import SETTINGS as _MODERATION
from kazsocial.modules.privacy.settings import SETTINGS as _PRIVACY
from kazsocial.modules.runtime.settings import SETTINGS as _RUNTIME
from kazsocial.modules.storage.settings import SETTINGS as _STORAGE
from kazsocial.modules.tenancy.settings import SETTINGS as _TENANCY

SETTINGS = (
    *_CONVERSATIONS, *_GOVERNOR, *_MODERATION, *_PRIVACY,
    *_RUNTIME, *_STORAGE, *_TENANCY,
)

ABOUT: dict[str, Bilingual] = {
    "conversations.private_text.max_days": Bilingual(
        "How long the words of a private message are kept, at most thirty days.",
        "المدة التي تحفظ فيها كلمات الرسالة الخاصة، وأقصاها ثلاثون يوما."),
    "governor.public_approval": Bilingual(
        "Whether a person must approve before anything public is posted.",
        "هل يلزم أن يعتمد شخص ما قبل نشر أي شيء علني."),
    "governor.private_approval": Bilingual(
        "Whether a person must approve before a private message is sent.",
        "هل يلزم أن يعتمد شخص ما قبل إرسال رسالة خاصة."),
    "governor.circuit.default": Bilingual(
        "Who may be answered when an account has no rule of its own: anyone, only the "
        "listed, or nobody.",
        "من يجوز الرد عليه حين لا تكون للحساب قاعدة خاصة: أي أحد، أو المدرجون فقط، أو لا "
        "أحد."),
    "moderation.links.web_risk_key": Bilingual(
        "Checks every link of a reply with Google, using your own key kept in the vault. "
        "Left empty, links are not sent to Google.",
        "يفحص كل رابط في الرد عبر Google بمفتاحكم المحفوظ في الخزنة. إن ترك فارغا فلا "
        "ترسل الروابط إلى Google."),
    "privacy.residency.region": Bilingual(
        "The country or region where your data is kept.",
        "البلد أو المنطقة التي تحفظ فيها بياناتكم."),
    "runtime.worker.idle_s": Bilingual(
        "How long the background worker waits, in seconds, before it looks for new work "
        "again.",
        "كم ثانية ينتظر العامل في الخلفية قبل أن يبحث عن عمل جديد."),
    "runtime.worker.units": Bilingual(
        "How many organisations are worked on at the same time.",
        "عدد الجهات التي يعمل عليها العامل في آن واحد."),
    "runtime.worker.maintenance_s": Bilingual(
        "How often, in seconds, each organisation's tidying up runs.",
        "كل كم ثانية تجرى أعمال الترتيب لكل جهة."),
    "runtime.poll.interval_s": Bilingual(
        "How often, in seconds, new messages are read from a network that must be asked.",
        "كل كم ثانية تقرأ الرسائل الجديدة من منصة يجب سؤالها."),
    "storage.pool.min_size": Bilingual(
        "Database connections kept ready.",
        "اتصالات قاعدة البيانات التي تبقى جاهزة."),
    "storage.pool.max_size": Bilingual(
        "The most database connections open at once.",
        "أكبر عدد من اتصالات قاعدة البيانات المفتوحة معا."),
    "storage.pool.acquire_timeout_s": Bilingual(
        "How long, in seconds, a request waits for a free connection before it is "
        "refused.",
        "كم ثانية ينتظر الطلب اتصالا متاحا قبل أن يرفض."),
    "storage.pool.idle_timeout_s": Bilingual(
        "How long, in seconds, an unused connection stays open.",
        "كم ثانية يبقى الاتصال غير المستخدم مفتوحا."),
    "storage.pool.max_lifetime_s": Bilingual(
        "How long, in seconds, a connection lives before it is replaced.",
        "كم ثانية يعيش الاتصال قبل استبداله."),
    "tenancy.contact.email": Bilingual(
        "An address someone reads, for notices about your organisation.",
        "عنوان يقرؤه شخص ما، للإشعارات الخاصة بجهتكم."),
}
