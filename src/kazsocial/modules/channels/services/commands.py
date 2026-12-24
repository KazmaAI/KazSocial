"""The chat commands every channel offers, in English and Arabic.

Each command is one option (``channel.command.<name>``). Commands that act
need the member's link and the permission named here; a command typed in a
group is answered only where the connection allows groups.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.channels.ports import CommandSpec


class Commands:
    """Every chat command, by name."""

    start = CommandSpec("start", B("Start, and see what this bot does", "البدء ومعرفة ما يقدّمه هذا البوت"))
    help = CommandSpec("help", B("List the commands", "عرض قائمة الأوامر"))
    link = CommandSpec(
        "link",
        B("Link this chat account with a code", "ربط حساب المحادثة هذا برمز"),
        ("code",),
        direct_only=True,
    )
    unlink = CommandSpec("unlink", B("Unlink this chat account", "إلغاء ربط حساب المحادثة هذا"))
    whoami = CommandSpec("whoami", B("Show who you are linked as", "عرض الحساب المرتبط بك"))
    accounts = CommandSpec(
        "accounts",
        B("Choose the connected account to work on", "اختيار الحساب المتصل للعمل عليه"),
        permission="network_account.view",
    )
    queue = CommandSpec(
        "queue", B("Show approvals waiting for you", "عرض الاعتمادات التي تنتظرك"), permission="approval.view"
    )
    approve = CommandSpec(
        "approve",
        B("Approve a request", "اعتماد طلب"),
        ("request",),
        permission="approval.decide",
        direct_only=True,
    )
    reject = CommandSpec(
        "reject",
        B("Reject a request, with a reason", "رفض طلب مع ذكر السبب"),
        ("request", "reason"),
        permission="approval.decide",
        direct_only=True,
    )
    changes = CommandSpec(
        "changes",
        B("Ask for changes to a draft", "طلب تعديلات على مسودة"),
        ("request", "comment"),
        permission="approval.decide",
        direct_only=True,
    )
    draft = CommandSpec(
        "draft", B("Ask the agent for a draft", "طلب مسودة من الوكيل"), ("text",), permission="draft.create"
    )
    drafts = CommandSpec(
        "drafts", B("Show your recent drafts", "عرض مسوداتك الأخيرة"), permission="draft.view"
    )
    schedule = CommandSpec(
        "schedule",
        B("Schedule an approved draft", "جدولة مسودة معتمدة"),
        ("draft", "time"),
        permission="post.schedule",
    )
    mentions = CommandSpec(
        "mentions", B("Show new mentions", "عرض الإشارات الجديدة"), permission="mention.view"
    )
    status = CommandSpec(
        "status",
        B("Show the accounts' status and quota", "عرض حالة الحسابات والحصة"),
        permission="network_account.view",
    )
    stopall = CommandSpec(
        "stopall",
        B("Stop all posting now", "إيقاف كل النشر الآن"),
        ("scope",),
        permission="kill_switch.engage",
    )
    resume = CommandSpec(
        "resume",
        B("Resume posting", "استئناف النشر"),
        ("scope",),
        permission="kill_switch.release",
        direct_only=True,
    )
    language = CommandSpec("language", B("Choose the bot's language", "اختيار لغة البوت"), ("en|ar",))
    quiet = CommandSpec("quiet", B("Pause notifications for a while", "إيقاف الإشعارات مؤقتًا"), ("hours",))
    digest = CommandSpec("digest", B("Send me my digest now", "أرسل لي الملخّص الآن"))
    away = CommandSpec(
        "away",
        B("Set out of office and who decides for you", "تفعيل الغياب وتحديد من ينوب عنك"),
        ("member", "until"),
        direct_only=True,
    )
    cancel = CommandSpec("cancel", B("Cancel what you are doing", "إلغاء العملية الجارية"))


#: Every command, in menu order.
COMMANDS: tuple[CommandSpec, ...] = tuple(v for v in vars(Commands).values() if isinstance(v, CommandSpec))
