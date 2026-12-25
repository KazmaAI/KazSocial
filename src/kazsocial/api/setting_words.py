"""What each setting means, in both languages, beside its declared name."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual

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
    "bluesky.write.points_per_hour": Bilingual(
        "The most Bluesky writing allowance used in an hour.",
        "أقصى ما يستهلك من رصيد الكتابة في Bluesky خلال ساعة."),
    "bluesky.write.points_per_day": Bilingual(
        "The most Bluesky writing allowance used in a day.",
        "أقصى ما يستهلك من رصيد الكتابة في Bluesky خلال يوم."),
    "bluesky.api.requests_per_5_min": Bilingual(
        "The most requests to Bluesky in five minutes.",
        "أقصى عدد من الطلبات إلى Bluesky خلال خمس دقائق."),
    "bluesky.session.per_5_min": Bilingual(
        "The most sign-ins to Bluesky in five minutes.",
        "أقصى عدد من مرات الدخول إلى Bluesky خلال خمس دقائق."),
    "bluesky.session.per_day": Bilingual(
        "The most sign-ins to Bluesky in a day.",
        "أقصى عدد من مرات الدخول إلى Bluesky خلال يوم."),
    "bluesky.image.max_bytes": Bilingual(
        "The largest image Bluesky is sent.",
        "أكبر صورة ترسل إلى Bluesky."),
    "bluesky.post.max_images": Bilingual(
        "The most images in one Bluesky post.",
        "أكبر عدد من الصور في منشور واحد على Bluesky."),
    "bluesky.thread_gate.max_rules": Bilingual(
        "The most rules on who may answer a Bluesky thread.",
        "أكبر عدد من قواعد من يحق له الرد على سلسلة في Bluesky."),
    "bluesky.blob.max_bytes": Bilingual(
        "The largest file Bluesky is sent.",
        "أكبر ملف يرسل إلى Bluesky."),
    "discord.message.max_length": Bilingual(
        "The longest message sent on Discord.",
        "أطول رسالة ترسل على Discord."),
    "discord.custom_id.max_length": Bilingual(
        "The longest inner name of a button on Discord.",
        "أطول اسم داخلي لزر على Discord."),
    "discord.button.label.max_length": Bilingual(
        "The longest words on a Discord button.",
        "أطول نص على زر في Discord."),
    "mastodon.contact.email": Bilingual(
        "An address someone reads, given to the Mastodon server.",
        "عنوان يقرؤه شخص ما، يعطى لخادم Mastodon."),
    "mastodon.rate.max_per_5_min": Bilingual(
        "The most requests to a Mastodon server in five minutes.",
        "أقصى عدد من الطلبات إلى خادم Mastodon خلال خمس دقائق."),
    "mastodon.account.bot": Bilingual(
        "Set to true once the account is marked as a bot on Mastodon. Required before it answers.",
        "يكتب true بعد تعليم الحساب على Mastodon بأنه آلي. لا يرد قبل ذلك."),
    "mastodon.server.rules_ack": Bilingual(
        "What you type after reading the server's rules. Required before it answers.",
        "ما تكتبه بعد قراءة قواعد الخادم. لا يرد قبل ذلك."),
    "whatsapp.contact.email": Bilingual(
        "The person to reach about automated replies on WhatsApp.",
        "الشخص الذي يرجع إليه بشأن الردود الآلية على WhatsApp."),
    "whatsapp.policy.acknowledged": Bilingual(
        "Type yes after reading Meta's WhatsApp business terms. Required before connecting.",
        "اكتب yes بعد قراءة شروط Meta للأعمال على WhatsApp. لا يربط الحساب قبل ذلك."),
    "slack.link.code_minutes": Bilingual(
        "How long a code to link a Slack account stays valid, at most thirty minutes.",
        "مدة صلاحية رمز ربط حساب Slack، وأقصاها ثلاثون دقيقة."),
    "slack.message.max_chars": Bilingual(
        "The longest message sent on Slack.",
        "أطول رسالة ترسل على Slack."),
}
