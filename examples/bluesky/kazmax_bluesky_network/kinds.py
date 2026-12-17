"""The network id, kinds, public actions, floors and held ids.

Floor notes name the page and the date the page was read. The same record
is in examples/bluesky/TERMS.md. A profile cannot turn a floor off.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

_READ = "Read 17 December 2026."
_DEV = "https://bsky.network/docs/developer-guidelines"
_GUIDE = "https://bsky.social/about/support/community-guidelines"
_TOS = "https://bsky.social/about/support/tos"
_PRIVACY = "https://bsky.social/about/support/privacy-policy"
_NET_PRIVACY = "https://bsky.social/about/support/network-services-privacy-policy"
_COPYRIGHT = "https://bsky.social/about/support/copyright"
_RATES = "https://bsky.network/docs/rate-limits"
_GATES = "https://bsky.network/docs/about-bluesky-content/thread-gates"
_VISIBILITY = "https://bsky.network/docs/about-bluesky-content/visibility-preferences"
_GOV = "https://bsky.social/about/support/tos-gov"


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("bluesky.deletion")


def _floor(option_id: str, en: str, ar: str, notes: str) -> Declaration:
    return Declaration(option_id, B(en, ar), notes)


NETWORKS = (
    Declaration("bluesky.network", B("Bluesky", "بلوسكاي")),
)

INTERACTION_KINDS = (
    Declaration("bluesky.mention", B("A mention", "إشارة")),
    Declaration("bluesky.reply", B("A reply", "رد")),
    Declaration(
        "bluesky.direct_message",
        B("A direct message", "رسالة مباشرة"),
        "Private. The app privacy policy says direct messages are stored and unencrypted. "
        "The migration inserts this kind. A public kind is not inserted.",
    ),
)

ACTION_KINDS = (
    Declaration("bluesky.publish", B("Publish", "نشر")),
    Declaration("bluesky.reply.send", B("Send a reply", "إرسال رد")),
    Declaration(
        "bluesky.direct_message.send",
        B("Send a direct message", "إرسال رسالة مباشرة"),
    ),
    Declaration("bluesky.like", B("Like", "إعجاب")),
    Declaration("bluesky.follow", B("Follow", "متابعة")),
)

PUBLIC_ACTIONS = (
    Declaration("bluesky.publish", B("Publish", "نشر")),
    Declaration("bluesky.reply.send", B("Send a reply", "إرسال رد")),
    Declaration("bluesky.like", B("Like", "إعجاب")),
    Declaration("bluesky.follow", B("Follow", "متابعة")),
)

FLOORS = (
    _floor(
        "bluesky.floor.no_automated_notify",
        "No automated notification",
        "لا إشعار آلي",
        f"{_READ} Developer Guidelines item 1.a. {_DEV} "
        "An automated or bulk message, follow, like, or reply that notifies a person is spam. "
        "A profile cannot turn this off.",
    ),
    _floor(
        "bluesky.floor.no_account_generation",
        "No account generation",
        "لا توليد لحسابات",
        f"{_READ} Developer Guidelines item 1.b. {_DEV} "
        "No tool that generates accounts, followers, or interactions.",
    ),
    _floor(
        "bluesky.floor.no_spam",
        "No spam",
        "لا إزعاج",
        f"{_READ} Developer Guidelines item 1.c ({_DEV}) and Community Guidelines "
        f"section 3.1.1, last updated 19 September 2025 ({_GUIDE}). "
        "Do not send spam or run a spambot.",
    ),
    _floor(
        "bluesky.floor.report_illegal",
        "Report illegal content",
        "الإبلاغ عن محتوى غير قانوني",
        f"{_READ} Developer Guidelines item 2.a. {_DEV} "
        "An app with social features must have a way to report illegal content.",
    ),
    _floor(
        "bluesky.floor.block_forbidden",
        "Block forbidden content",
        "منع المحتوى المحظور",
        f"{_READ} Developer Guidelines item 2.b. {_DEV} "
        "An app must have a way to block forbidden content from being shared.",
    ),
    _floor(
        "bluesky.floor.block_abusive_user",
        "Block an abusive user",
        "حظر المستخدم المسيء",
        f"{_READ} Developer Guidelines item 2.c. {_DEV} "
        "An app must have a way to block an abusive user.",
    ),
    _floor(
        "bluesky.floor.delete_on_request",
        "Delete on request",
        "الحذف عند الطلب",
        f"{_READ} Developer Guidelines item 3. {_DEV} "
        "The service must be able to delete content a user asked to delete. "
        "The deletion trigger clears the stored copy and keeps the tombstone.",
    ),
    _floor(
        "bluesky.floor.answer_reports",
        "Answer reports",
        "الرد على البلاغات",
        f"{_READ} Developer Guidelines item 4. {_DEV} "
        "Answer user reports of violations. Keep a record of the report and the response.",
    ),
    _floor(
        "bluesky.floor.public_contact",
        "Public contact",
        "اتصال علني",
        f"{_READ} Developer Guidelines item 5. {_DEV} "
        "Keep a public, monitored email address.",
    ),
    _floor(
        "bluesky.floor.protect_secrets",
        "Protect secrets",
        "حماية الأسرار",
        f"{_READ} Developer Guidelines item 6 ({_DEV}). "
        f"Privacy Policy, last updated 14 August 2025, lists a password as sensitive ({_PRIVACY}). "
        "A credential is a secret:// vault reference. It is not a setting, a log line, or part of a URL.",
    ),
    _floor(
        "bluesky.floor.no_private_redisplay",
        "Do not republish a private message",
        "لا إعادة نشر لرسالة خاصة",
        f"{_READ} Community Guidelines section 1.6.2, last updated 19 September 2025 ({_GUIDE}). "
        f"Network Services Privacy Notice, last updated 22 May 2024 ({_NET_PRIVACY}). "
        "Do not share a private message you were not allowed to share.",
    ),
    _floor(
        "bluesky.floor.consent_for_private_text",
        "Consent before private text is kept",
        "موافقة قبل حفظ النص الخاص",
        f"{_READ} {_NET_PRIVACY} Direct messages are private. "
        "Keeping private text needs a consent record.",
    ),
    _floor(
        "bluesky.floor.no_doxxing",
        "Do not publish personal data",
        "لا نشر للبيانات الشخصية",
        f"{_READ} Community Guidelines section 1.6, last updated 19 September 2025. {_GUIDE} "
        "Do not share a home address, contact information, financial or medical data, "
        "an identity document, or a real-time location.",
    ),
    _floor(
        "bluesky.floor.no_sensitive_trait",
        "Do not store a sensitive trait",
        "لا تخزين لصفة حساسة",
        f"{_READ} Community Guidelines section 2.1 ({_GUIDE}) and Privacy Policy section 15, "
        f"last updated 14 August 2025 ({_PRIVACY}). "
        "Do not infer or store a sensitive trait.",
    ),
    _floor(
        "bluesky.floor.no_impersonation",
        "Do not impersonate",
        "لا انتحال للهوية",
        f"{_READ} Community Guidelines section 3.2, last updated 19 September 2025. {_GUIDE} "
        "Do not impersonate a person or an official group. A parody account is labeled "
        "in the display name and the bio.",
    ),
    _floor(
        "bluesky.floor.no_fake_engagement",
        "Do not fake engagement",
        "لا تفاعل زائف",
        f"{_READ} Community Guidelines section 3.1.3, last updated 19 September 2025. {_GUIDE} "
        "Do not manufacture followers, likes, or other signs of interest.",
    ),
    _floor(
        "bluesky.floor.disclose_commercial",
        "Disclose commercial content",
        "الإفصاح عن المحتوى التجاري",
        f"{_READ} Community Guidelines section 3.1.4, last updated 19 September 2025. {_GUIDE} "
        "Commercial content is identified as commercial.",
    ),
    _floor(
        "bluesky.floor.no_harassment",
        "Do not harass",
        "لا مضايقة",
        f"{_READ} Community Guidelines section 2.2, last updated 19 September 2025. {_GUIDE} "
        "Do not harass, and do not run an automated harassment system.",
    ),
    _floor(
        "bluesky.floor.no_child_harm",
        "No child sexual content",
        "لا محتوى جنسي للأطفال",
        f"{_READ} Community Guidelines section 1.3, last updated 19 September 2025. {_GUIDE} "
        "Do not create, share, or request sexual or intimate content of a minor.",
    ),
    _floor(
        "bluesky.floor.label_adult",
        "No unlabeled sexual content",
        "لا محتوى جنسي بلا وسم",
        f"{_READ} Community Guidelines section 1.4, last updated 19 September 2025. {_GUIDE} "
        "Consensual adult sexual content is allowed only when it is labeled. "
        "This module does not publish sexual content. No label path is wired.",
    ),
    _floor(
        "bluesky.floor.no_minors",
        "Do not collect a child's data",
        "لا جمع لبيانات طفل",
        f"{_READ} Terms of Service section 1, last updated 14 August 2025 ({_TOS}). "
        f"Privacy Policy section 17 ({_PRIVACY}). Community Guidelines section 1.3 ({_GUIDE}). "
        "The service is not directed at children under 13. Do not knowingly collect a child's data. "
        "Do not target a minor with prohibited commerce.",
    ),
    _floor(
        "bluesky.floor.no_rate_abuse",
        "Do not abuse rate limits",
        "لا إساءة لحدود المعدل",
        f"{_READ} Community Guidelines section 4.3 ({_GUIDE}) and the rate limits page ({_RATES}). "
        "Do not bypass or abuse a rate limit. settings.py holds the published maxima.",
    ),
    _floor(
        "bluesky.floor.no_infringement",
        "Do not infringe intellectual property",
        "لا انتهاك للملكية الفكرية",
        f"{_READ} Copyright Policy, last updated 29 January 2026 ({_COPYRIGHT}). "
        f"Community Guidelines section 4.2 ({_GUIDE}). "
        "Do not post content that infringes a copyright or a trademark.",
    ),
    _floor(
        "bluesky.floor.honour_thread_gate",
        "Honour a thread gate",
        "احترام بوابة الرد",
        f"{_READ} {_GATES} "
        "A missing thread gate allows any reply. An empty allow list allows none. "
        "A list allows only the actors those rules name. At most five rules.",
    ),
    _floor(
        "bluesky.floor.honour_logged_out_label",
        "Honour the logged-out label",
        "احترام وسم الزائر",
        f"{_READ} {_VISIBILITY} "
        "The page recommends that an app respect the !no-unauthenticated label. "
        "This module treats that recommendation as a floor.",
    ),
    _floor(
        "bluesky.floor.government_addendum",
        "Government addendum",
        "ملحق الجهات الحكومية",
        f"{_READ} Terms of Service section 2 points a government user at {_GOV} "
        "(page last updated 12 March 2025). The clause text was not in the extract. Unverified. "
        "A government account does not run on the consumer terms alone.",
    ),
    _floor(
        "bluesky.floor.prohibited_content",
        "Prohibited content",
        "محتوى محظور",
        f"{_READ} Community Guidelines, last updated 19 September 2025. {_GUIDE} "
        "Do not publish: criminal or terrorist coordination, crime instructions, violent threats, "
        "non-consensual intimate images, self-harm methods, animal cruelty, hate, scams, "
        "civic deception, illegal goods, or ban evasion.",
    ),
)

HELD = (
    Declaration(
        "bluesky.reply.send",
        B(
            "Sending a reply stays off. An automated reply notifies a person.",
            "يبقى إرسال الرد متوقفا. الرد الآلي ينبّه شخصا.",
        ),
        f"{_READ} {_DEV} item 1.a.",
    ),
    Declaration(
        "bluesky.direct_message.send",
        B(
            "Sending a direct message stays off. An automated message notifies a person.",
            "يبقى إرسال الرسالة المباشرة متوقفا. الرسالة الآلية تنبّه شخصا.",
        ),
        f"{_READ} {_DEV} item 1.a. A direct message is not a public action.",
    ),
    Declaration(
        "bluesky.like",
        B(
            "Liking stays off. An automated like notifies a person.",
            "يبقى الإعجاب متوقفا. الإعجاب الآلي ينبّه شخصا.",
        ),
        f"{_READ} {_DEV} item 1.a.",
    ),
    Declaration(
        "bluesky.follow",
        B(
            "Following stays off. An automated follow notifies a person.",
            "تبقى المتابعة متوقفة. المتابعة الآلية تنبّه شخصا.",
        ),
        f"{_READ} {_DEV} item 1.a.",
    ),
)

# The guide says to add a PROFILES tuple. It does not say which type it holds.
PROFILES = ("bluesky.profile",)
