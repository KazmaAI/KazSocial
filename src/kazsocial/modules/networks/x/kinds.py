"""What X registers: the network, its trigger, its floors and its metric.

A network id is dotted. ``x.network`` is the id. A bare ``x`` is not.
"""

from __future__ import annotations

from typing import NoReturn

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

QUOTA_USED = "x.quota_used"


async def on_network_deletion(
    ctx: Context, network: str, account: str, external_id: str, kind: str, when: str,
) -> NoReturn:
    """Handler for a deletion on X. The payload has no content.

    The row change is the trigger ``conv_network_deletions_x``.
    """
    del ctx, network, account, external_id, kind, when
    not_wired("x.workflow.compliance.forget")

NETWORKS = (
    Declaration("x.network", B("X", "إكس")),
)

FLOW_TRIGGERS = (
    Declaration("x.summon", B("A summon on X", "استدعاء على إكس"),
                "The account is asked, in public, to answer someone else's post."),
)

ACTION_KINDS = (
    Declaration("x.quote", B("Quote a post", "اقتباس منشور")),
    Declaration("x.thread", B("Publish a thread", "نشر سلسلة")),
    Declaration("x.poll", B("Publish a poll", "نشر استطلاع")),
    Declaration("x.edit", B("Edit a post on X", "تعديل منشور على إكس")),
    Declaration("x.pin", B("Pin a post", "تثبيت منشور")),
    Declaration("x.bookmark", B("Bookmark a post", "وضع إشارة على منشور")),
    Declaration("x.list_change", B("Change a list", "تغيير قائمة")),
    Declaration("x.community_post", B("Post in a Community", "النشر في مجتمع")),
    Declaration("x.community_note", B("Write a Community Note", "كتابة ملاحظة مجتمع")),
    Declaration("x.profile_change", B("Change the X profile", "تغيير ملف إكس")),
)

#: Visible on X. A bookmark stays on the account, so it is not public.
PUBLIC_ACTIONS = (
    Declaration("x.quote", B("Quote a post", "اقتباس منشور")),
    Declaration("x.thread", B("Publish a thread", "نشر سلسلة")),
    Declaration("x.poll", B("Publish a poll", "نشر استطلاع")),
    Declaration("x.edit", B("Edit a post on X", "تعديل منشور على إكس")),
    Declaration("x.pin", B("Pin a post", "تثبيت منشور")),
    Declaration("x.list_change", B("Change a list", "تغيير قائمة")),
    Declaration("x.community_post", B("Post in a Community", "النشر في مجتمع")),
    Declaration("x.community_note", B("Write a Community Note", "كتابة ملاحظة مجتمع")),
    Declaration("x.profile_change", B("Change the X profile", "تغيير ملف إكس")),
)

METRICS = (
    Declaration("x.quota_used", B("X quota used", "المستهلك من حصة إكس"),
                "Posts the account has published in the quota window. Not a shared metric."),
)

#: X's rules that no organisation setting can loosen. Read on docs.x.com on 16 Dec 2026.
FLOORS = (
    Declaration("x.floor.engaged_first", B("Reply only after the person engaged",
                                           "الرد فقط بعد أن يبدأ الشخص"),
                "A summon or a mention qualifies. A watch does not."),
    Declaration("x.floor.one_reply", B("One reply per interaction", "رد واحد لكل تفاعل")),
    Declaration("x.floor.post_quota", B("The post quota is not used up", "حصة المنشورات لم تنفد"),
                "A remaining count of zero refuses. No ledger row means no local cap."),
    Declaration("x.floor.no_uninvited_mention", B("No uninvited mention", "لا إشارة بدون دعوة")),
    Declaration("x.floor.private_after_contact", B("A private message only after they wrote",
                                                   "رسالة خاصة فقط بعد أن يكتب الشخص"),
                "The send answers a private message that person sent. An earlier one is no "
                "permission. The opt-out words are conversations.floor.private_opt_out. "
                "They apply to every network that has private messages."),
    Declaration("x.floor.user_initiated_like", B("A like is done by the signed-in person",
                                                 "الإعجاب يفعله الشخص المسجّل"),
                "No auto-like, bulk like, or sold engagement."),
    Declaration("x.floor.user_initiated_follow", B("A follow is done by the signed-in person",
                                                   "المتابعة يفعلها الشخص المسجّل"),
                "No automatic or bulk follow."),
    Declaration("x.floor.user_initiated_list", B("A list change is done by the signed-in person",
                                                 "تغيير القائمة يفعله الشخص المسجّل"),
                "No bulk or indiscriminate list change."),
    Declaration("x.floor.user_initiated_hide", B("Hiding a reply is done by the signed-in person",
                                                 "إخفاء الرد يفعله الشخص المسجّل"),
                "No automated hiding of replies."),
    Declaration("x.floor.automated_label", B("The account is labelled as automated",
                                             "الحساب موسوم بأنه آلي"),
                "Passes only when the stored label is present. Unknown is not a label."),
    Declaration("x.floor.show_before_send", B("Show the text before it is sent",
                                              "عرض النص قبل إرساله"),
                "The person sees the exact text, and any location, before it is published."),
    Declaration("x.floor.no_impersonation", B("Do not impersonate a person",
                                              "لا انتحال لصفة شخص"),
                "An automated reply follows the same floors and does not pretend to be a person."),
    Declaration("x.floor.no_sensitive_event", B("No watch on a protest or rally",
                                                "لا رصد لاحتجاج أو تجمع"),
                "No monitor, stream rule, trend watch or spike alert tracks a protest, "
                "a rally or an organising meeting."),
)

#: Options that stay off until X answers. The title is the reason, in both languages.
#: The profiles installer copies these ids into the lock table. This file is the list.
HELD = (
    Declaration("x.workflow.monitor.competitor", B(
        "A public company account is not watched without its consent until X answers.",
        "لا يُراقَب حساب شركة عام دون موافقته حتى يجيب X.")),
    Declaration("x.workflow.lists.members", B(
        "The members of a list are read live and stored nowhere, until X answers.",
        "يُقرأ أعضاء القائمة مباشرة ولا يُحفظون، حتى يجيب X.")),
    Declaration("x.workflow.spaces.get", B(
        "The host list of a Space is a live read of people, until X answers.",
        "قائمة مضيفي المساحة قراءة مباشرة لأشخاص، حتى يجيب X.")),
    Declaration("x.workflow.draft.from_link", B(
        "A draft from one post opened by its link stays off until X answers.",
        "مسودة من منشور يُفتح برابطه تبقى متوقفة حتى يجيب X.")),
)

#: The web reaches this network's own account service by the network id.
DEDICATED_ACCOUNTS = True
#: The attribute on the runtime that holds this network's services.
RUNTIME_PARTS = "x"
#: Short addresses this network owns. Link checks read them from here.
LINK_HOSTS = ("t.co", "x.co")

#: The port path polls. ``fetch_new`` reads mentions and direct messages.
#: A module that declares ``stream`` is not opened by the runtime.
INTAKE = "polling"

#: (action id, NetworkPort method, argument role). The runtime dispatches from this.
ACTION_METHODS = (
    ("conversations.publish", "publish", "new"),
    ("conversations.reply", "reply", "in_reply_to"),
    ("conversations.send_private", "send_private", "person"),
    ("conversations.delete", "delete", "external"),
)
