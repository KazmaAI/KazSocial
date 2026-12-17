"""The network id, kinds, public actions, floors and held ids.

Intake is polling. Bluesky's HTTP API is request and response. The firehose
and Jetstream are websockets this module would open. The Jetstream webhooks
page is this process calling out. Bluesky does not call the module, and no
inbound webhook header is documented. ``fetch_new`` is the polling path and
stays unwired.
"""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.registry import Declaration

# One of polling, stream, or webhook. See the module docstring.
INTAKE = "polling"

#: (action id, NetworkPort method, argument role). The runtime dispatches from this.
ACTION_METHODS = (
    ("conversations.reply", "reply", "in_reply_to"),
    ("conversations.send_private", "send_private", "person"),
)

_READ = "Read 2026-12-17."


def _d(option_id: str, en: str, ar: str, notes: str) -> Declaration:
    return Declaration(option_id, B(en, ar), notes)


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> None:
    """The row change is the SQL trigger. This handler stores no content."""
    del ctx, network, account, external_id, kind, when
    not_wired("bluesky.deletion")


NETWORKS = (
    _d("bluesky.network", "Bluesky", "بلوسكاي",
       "Public network. AT Protocol, Bluesky App. " + _READ),
)

INTERACTION_KINDS = (
    _d("bluesky.mention", "A mention", "إشارة",
       "A mention facet on a public post. Not an action. " + _READ
       + " https://bsky.network/docs/about-bluesky-content/posts/"),
    _d("bluesky.reply_in", "A reply that arrived", "رد وارد",
       "A public reply that arrived. Not the action that sends one. " + _READ
       + " https://bsky.network/docs/about-bluesky-content/posts/"),
    _d("bluesky.quote_in", "A quote that arrived", "اقتباس وارد",
       "A public quote post that arrived. Not the action that sends one. " + _READ
       + " https://bsky.network/docs/about-bluesky-content/posts/"),
    _d("bluesky.direct_message", "A direct message", "رسالة خاصة",
       "Private. chat.bsky exists. The migration inserts this kind. " + _READ
       + " https://bsky.network/docs/api-directory/"
       + " https://bsky.social/about/support/network-services-privacy-policy"),
)

ACTION_KINDS = (
    _d("bluesky.publish", "Publish", "نشر",
       "One public post. NetworkPort.publish. " + _READ),
    _d("bluesky.reply", "Reply", "رد",
       "A public reply. NetworkPort.reply. The audience can see it. " + _READ),
    _d("bluesky.quote", "Quote", "اقتباس",
       "A public quote post. Same outward path as publish. " + _READ),
    _d("bluesky.repost", "Repost", "إعادة نشر",
       "A public repost record. Not a new port method. " + _READ
       + " https://bsky.network/docs/bluesky-api/like-repost/"),
    _d("bluesky.like", "Like", "إعجاب",
       "A public like record. Not a new port method. " + _READ
       + " https://bsky.network/docs/bluesky-api/like-repost/"),
    _d("bluesky.follow", "Follow", "متابعة",
       "A public follow record. Not a new port method. " + _READ
       + " https://bsky.network/docs/bluesky-api/following/"),
    _d("bluesky.block", "Block", "حظر",
       "A public block record. The following page says blocks are public. " + _READ
       + " https://bsky.network/docs/bluesky-api/following/"),
    _d("bluesky.mute", "Mute", "كتم",
       "Private. The following page says mutes stay in the Bluesky App. " + _READ
       + " https://bsky.network/docs/bluesky-api/following/"),
    _d("bluesky.send_private", "Send a direct message", "إرسال رسالة خاصة",
       "NetworkPort.send_private. The audience cannot see it. " + _READ),
    _d("bluesky.delete", "Delete", "حذف",
       "NetworkPort.delete. Removing a public record is visible. " + _READ),
)

PUBLIC_ACTIONS = (
    _d("bluesky.publish", "Publish", "نشر",
       "The audience can see a post. " + _READ),
    _d("bluesky.reply", "Reply", "رد",
       "A reply on Bluesky is a public post. " + _READ),
    _d("bluesky.quote", "Quote", "اقتباس",
       "A quote post is public. " + _READ),
    _d("bluesky.repost", "Repost", "إعادة نشر",
       "A repost record is public. " + _READ),
    _d("bluesky.like", "Like", "إعجاب",
       "A like record is public. " + _READ),
    _d("bluesky.follow", "Follow", "متابعة",
       "A follow record is public. " + _READ),
    _d("bluesky.block", "Block", "حظر",
       "The following page says blocks are public. " + _READ),
    _d("bluesky.delete", "Delete", "حذف",
       "Deleting a public record is visible. " + _READ),
)

FLOORS = (
    _d(
        "bluesky.floor.no_spam",
        "No automated or bulk interactions",
        "لا تفاعل آلي أو جماعي",
        _READ + " https://bsky.network/docs/developer-guidelines/"
        " Spam includes automated or bulk messages, follows, likes, and replies,"
        " and tools that generate followers or accounts."
        " https://bsky.social/about/support/community-guidelines"
        " Do not manipulate engagement or disrupt with repeated posts."
        " A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.no_impersonation",
        "No impersonation",
        "لا انتحال",
        _READ + " https://bsky.social/about/support/community-guidelines"
        " Impersonation is refused. Parody must be labeled in the display name"
        " and the bio. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.community_safety",
        "Community safety rules",
        "قواعد سلامة المجتمع",
        _READ + " https://bsky.social/about/support/community-guidelines"
        " No violence for harm, no child sexual content, no doxxing, no"
        " non-consensual intimate images, no illegal goods, no ban evasion,"
        " and no election interference. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.no_infringement",
        "No copyright or trademark infringement",
        "لا انتهاك لحقوق النشر أو العلامات",
        _READ + " https://bsky.social/about/support/copyright"
        " Last updated 29 January 2026. Also the community guidelines."
        " A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.private_consent",
        "Private text needs consent",
        "النص الخاص يحتاج إلى موافقة",
        _READ + " https://bsky.social/about/support/network-services-privacy-policy"
        " Last updated 22 May 2024. Direct messages are private."
        " Keeping private text needs a consent record. Do not infer or store"
        " a sensitive trait. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.posts_are_public",
        "Posts are public",
        "المنشورات علنية",
        _READ + " https://bsky.network/docs/about-bluesky-content/visibility-preferences/"
        " All data published to the AT Protocol is public. A post cannot be"
        " promised as private. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.delete_on_request",
        "Delete content a person asked to delete",
        "احذف المحتوى الذي طلب صاحبه حذفه",
        _READ + " https://bsky.network/docs/developer-guidelines/"
        " A service must be able to delete content a user asked to delete."
        " The SQL trigger clears the stored copy. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.rate_limits",
        "Stay within the stated rate limits",
        "التزم بحدود المعدل المعلنة",
        _READ + " https://bsky.network/docs/rate-limits/"
        " Write points: 5000 per hour and 35000 per day. CREATE is 3, UPDATE"
        " is 2, DELETE is 1. API requests: 3000 per 5 minutes per IP."
        " createSession: 30 per 5 minutes and 300 per day, per account."
        " A profile cannot raise these. The page says the numbers can change.",
    ),
    _d(
        "bluesky.floor.stated_maxima",
        "Stay within the stated size limits",
        "التزم بالحدود المعلنة للحجم",
        _READ + " https://bsky.network/docs/about-bluesky-content/posts/"
        " Stricter image size is 1000000 bytes. The same page's code says"
        " 2000000, and the creating-a-post page says 2 megabytes."
        " At most 4 images. Thread gates have at most 5 rules."
        " A blob upload is at most 52428800 bytes on the rate-limits page."
        " No post-length maximum is stated, so none is declared."
        " A profile cannot raise these.",
    ),
    _d(
        "bluesky.floor.no_account_password",
        "Do not store the account password",
        "لا تخزن كلمة مرور الحساب",
        _READ + " https://bsky.network/docs/bluesky-api/"
        " Use an app password rather than the main password for that sample,"
        " and use OAuth for an app with its own login."
        " https://bsky.network/docs/oauth-client/"
        " This module does not store either secret in settings. Tokens are"
        " vault references. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.label_adult",
        "Label adult content",
        "ضع وصفا للمحتوى البالغ",
        _READ + " https://bsky.social/about/support/community-guidelines"
        " Consensual adult content must be labeled. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.disclose_commercial",
        "Disclose commercial content",
        "أفصح عن المحتوى التجاري",
        _READ + " https://bsky.social/about/support/community-guidelines"
        " Sponsored or advertising content must be identified. A profile cannot"
        " turn this off.",
    ),
    _d(
        "bluesky.floor.no_training",
        "Do not train on Bluesky content",
        "لا تدرّب على محتوى بلوسكاي",
        _READ + " The pages that were opened do not state this rule. Stricter"
        " reading: do not train or fine-tune a model on Bluesky content."
        " A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.minimum_age",
        "Minimum age is 13",
        "الحد الأدنى للعمر 13",
        _READ + " https://bsky.social/about/support/tos"
        " Last updated 14 August 2025. Also the local minimum where it is"
        " higher. This module does not create accounts. A profile cannot turn"
        " this off.",
    ),
    _d(
        "bluesky.floor.no_api_abuse",
        "Do not bypass or disrupt the API",
        "لا تتجاوز الواجهة ولا تعطلها",
        _READ + " https://bsky.social/about/support/community-guidelines"
        " Do not compromise, bypass, abuse, or disrupt Bluesky's systems, APIs,"
        " or rate limits. A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.trademark",
        "Do not brand the product as Bluesky",
        "لا تجعل اسم المنتج بلوسكاي",
        _READ + " https://bsky.network/docs/developer-guidelines/"
        " \"Bluesky-[App]\" is confusing. A descriptive name is acceptable."
        " A profile cannot turn this off.",
    ),
    _d(
        "bluesky.floor.reports",
        "Keep a report path and a monitored contact",
        "أبق مسار إبلاغ وجهة اتصال مراقبة",
        _READ + " https://bsky.network/docs/developer-guidelines/"
        " An app with user content must have a report method, a way to block"
        " forbidden content, a way to block abusive users, a response to"
        " reports, and a public monitored email. A profile cannot turn this off.",
    ),
)

HELD = (
    _d(
        "bluesky.held.app_password",
        "App-password sign-in stays off",
        "يبقى دخول كلمة مرور التطبيق متوقفا",
        _READ + " https://bsky.network/docs/oauth-client/"
        " An application with its own login should use OAuth. The same page"
        " says a single-purpose bot may use an app password. This module's"
        " connect flow is the login case, so app-password sign-in stays off"
        " until a decision says a deployment is only a bot.",
    ),
)
