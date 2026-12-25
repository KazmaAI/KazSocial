"""The message catalogue: every shared answer, button and label, in English and Arabic.

Keys are dotted: ``error.<KazSocialError.code>`` for every error a person or an
API caller can be shown, ``button.*``, ``label.*``, ``card.*`` for approval
cards, ``chat.*`` for chat answers, ``email.*`` for mail subjects. Both
languages carry the same ``{placeholders}``. Counts use :data:`PLURALS`, never
a number glued to a fixed word.

An organisation may override wording in its own settings (``i18n.overrides``);
the override must also come in both languages.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.i18n.services.plurals import PluralText, arabic, english

MESSAGES: dict[str, B] = {
    # --- errors: every KazSocialError.code, and the API's own ---
    "error.kazsocial_error": B("Something went wrong. Nothing was changed.", "حدث خطأ، ولم يُغيَّر شيء."),
    "error.not_wired": B("This feature is not available yet.", "هذه الميزة غير متاحة بعد."),
    "error.refused_before_effect": B(
        "This was refused before anything was done. You can correct it and try again.",
        "رُفض هذا الطلب قبل تنفيذ أي شيء، ويمكنك تصحيحه والمحاولة مجددًا.",
    ),
    "error.credentials_refused": B(
        "The platform refused the account's sign-in. Connect the account again.",
        "رفضت المنصة تسجيل دخول الحساب. اربط الحساب من جديد.",
    ),
    "error.consent_withdrawn": B(
        "The account's owner withdrew consent on the platform. The account is disconnected "
        "and what its people wrote is erased.",
        "سحب مالك الحساب موافقته على المنصة. فُصل الحساب ويُمحى ما كتبه أصحابه.",
    ),
    "error.not_recorded": B(
        "What the platform answered could not be kept, so this is not finished. "
        "It will be checked, not sent again.",
        "تعذّر حفظ ما أجابته المنصة، فلم يكتمل هذا. سيُتحقَّق منه دون إرساله مجددًا.",
    ),
    "error.poll_interval": B(
        "The network module's polling interval is not a valid number of seconds.",
        "فترة الاستعلام في وحدة الشبكة ليست عدد ثوان صالحا.",
    ),
    "error.unknown_outcome": B(
        "We could not confirm whether this went through. It will be checked, not repeated.",
        "تعذّر التأكد من تنفيذ هذا الإجراء، وسيُتحقَّق منه دون تكراره.",
    ),
    "error.delivery_not_started": B(
        "Nothing was sent. You can correct it and try again.",
        "لم يُرسل شيء، ويمكنك تصحيحه والمحاولة مجددًا.",
    ),
    "error.delivery_unknown": B(
        "The message was sent and its answer was not read. It will be checked, not repeated.",
        "أُرسلت الرسالة ولم تُقرأ إجابتها، وسيُتحقَّق منها دون تكرارها.",
    ),
    "error.not_permitted": B("You do not have permission to do this.", "ليست لديك صلاحية للقيام بهذا."),
    "error.policy_refused": B("Your organisation's policy does not allow this.", "سياسة جهتك لا تسمح بهذا."),
    "error.profile_refused": B(
        "This profile was refused. Nothing was changed.",
        "رُفض ملف التعريف هذا، ولم يُغيَّر شيء.",
    ),
    "error.quota_exceeded": B(
        "A limit has been reached. Try again later or ask an administrator.",
        "تم بلوغ الحد المسموح. حاول لاحقًا أو تواصل مع المسؤول.",
    ),
    "error.kill_switch_engaged": B(
        "Posting is stopped by the stop-all switch.", "النشر متوقف بمفتاح الإيقاف الشامل."
    ),
    "error.no_tenant": B(
        "No organisation is selected, so nothing was done.", "لم تُحدَّد جهة، لذلك لم يُنفَّذ شيء."
    ),
    "error.config_error": B(
        "This is not set up correctly. An administrator needs to check the settings.",
        "الإعداد غير صحيح، ويلزم أن يراجع المسؤول الإعدادات.",
    ),
    "error.storage_unavailable": B(
        "The database did not answer. Try again shortly.",
        "لم تستجب قاعدة البيانات. حاول بعد قليل.",
    ),
    "error.could_not_tell": B(
        "Something needed could not be read, so nothing was decided. It will be tried again.",
        "تعذّرت قراءة أمر لازم، فلم يُحسم شيء. ستُعاد المحاولة.",
    ),
    "error.unauthenticated": B("Please sign in.", "يرجى تسجيل الدخول."),
    "error.session_expired": B(
        "Your session has ended. Please sign in again.", "انتهت جلستك، يرجى تسجيل الدخول مجددًا."
    ),
    "error.sign_in_failed": B(
        "The address or password is not right.", "البريد الإلكتروني أو كلمة المرور غير صحيحة."
    ),
    "error.account_locked": B(
        "Too many attempts. Try again in a few minutes.", "محاولات كثيرة، حاول مجددًا بعد دقائق."
    ),
    "error.second_factor_required": B(
        "Confirm it is you with your second step.", "أكّد هويتك بالخطوة الثانية."
    ),
    "error.sso_required": B(
        "Your organisation signs in through single sign-on.", "تسجّل جهتك الدخول عبر الدخول الموحّد."
    ),
    "error.ip_not_allowed": B(
        "Your organisation does not allow access from this network.", "لا تسمح جهتك بالوصول من هذه الشبكة."
    ),
    "error.not_found": B("We could not find that.", "لم نعثر على المطلوب."),
    "error.conflict": B(
        "Someone changed this at the same time. Reload and try again.",
        "عدّل شخص آخر هذا في الوقت نفسه. أعد التحميل وحاول مجددًا.",
    ),
    "error.validation_failed": B("Some fields need attention.", "بعض الحقول تحتاج إلى مراجعة."),
    "error.rate_limited": B("Too many requests. Please wait a moment.", "طلبات كثيرة، يرجى الانتظار قليلًا."),
    "error.payload_too_large": B("That is too large.", "الحجم أكبر من المسموح."),
    "error.unsupported_media": B("That kind of file is not supported.", "هذا النوع من الملفات غير مدعوم."),
    "error.idempotency_conflict": B(
        "This request was already made with different content.", "سبق إرسال هذا الطلب بمحتوى مختلف."
    ),
    "error.tenant_suspended": B("This organisation is suspended.", "هذه الجهة معلّقة."),
    "error.feature_off": B("This feature is turned off for your organisation.", "هذه الميزة متوقفة في جهتك."),
    "error.plan_limit": B("Your plan does not include this.", "باقتك لا تشمل هذا."),
    "error.legal_hold": B(
        "A legal hold keeps this, so it cannot be deleted now.", "يمنع تحفّظ قانوني حذف هذا الآن."
    ),
    "error.approval_already_decided": B("This request has already been decided.", "سبق البتّ في هذا الطلب."),
    "error.approval_expired": B("This request has expired.", "انتهت صلاحية هذا الطلب."),
    "error.self_approval": B("You cannot approve your own request.", "لا يمكنك اعتماد طلبك بنفسك."),
    "error.four_eyes_required": B("A second person must agree to this.", "يجب أن يوافق شخص ثانٍ على هذا."),
    "error.channel_not_linked": B(
        "This chat account is not linked to a member.", "حساب المحادثة هذا غير مرتبط بعضو."
    ),
    "error.link_code_invalid": B(
        "That code is not valid or has expired.", "هذا الرمز غير صالح أو منتهي الصلاحية."
    ),
    # --- buttons ---
    "button.approve": B("Approve", "اعتماد"),
    "button.reject": B("Reject", "رفض"),
    "button.request_changes": B("Ask for changes", "طلب تعديلات"),
    "button.edit": B("Edit", "تعديل"),
    "button.edit_and_approve": B("Edit and approve", "تعديل واعتماد"),
    "button.submit_for_approval": B("Submit for approval", "إرسال للاعتماد"),
    "button.publish_now": B("Publish now", "النشر الآن"),
    "button.schedule": B("Schedule", "جدولة"),
    "button.save": B("Save", "حفظ"),
    "button.cancel": B("Cancel", "إلغاء"),
    "button.delete": B("Delete", "حذف"),
    "button.confirm": B("Confirm", "تأكيد"),
    "button.close": B("Close", "إغلاق"),
    "button.back": B("Back", "رجوع"),
    "button.next": B("Next", "التالي"),
    "button.retry": B("Try again", "إعادة المحاولة"),
    "button.undo": B("Undo", "تراجع"),
    "button.copy": B("Copy", "نسخ"),
    "button.download": B("Download", "تنزيل"),
    "button.export": B("Export", "تصدير"),
    "button.import": B("Import", "استيراد"),
    "button.search": B("Search", "بحث"),
    "button.filter": B("Filter", "تصفية"),
    "button.show_more": B("Show more", "عرض المزيد"),
    "button.show_less": B("Show less", "عرض أقل"),
    "button.sign_in": B("Sign in", "تسجيل الدخول"),
    "button.sign_out": B("Sign out", "تسجيل الخروج"),
    "button.sign_up": B("Create account", "إنشاء حساب"),
    "button.invite": B("Invite", "دعوة"),
    "button.resend": B("Send again", "إعادة الإرسال"),
    "button.link_chat_app": B("Link a chat app", "ربط تطبيق محادثة"),
    "button.unlink": B("Unlink", "إلغاء الربط"),
    "button.stop_all": B("Stop all posting", "إيقاف كل النشر"),
    "button.resume": B("Resume posting", "استئناف النشر"),
    "button.yes": B("Yes", "نعم"),
    "button.no": B("No", "لا"),
    # --- labels ---
    "label.status.draft": B("Draft", "مسودة"),
    "label.status.pending": B("Waiting for approval", "بانتظار الاعتماد"),
    "label.status.approved": B("Approved", "معتمد"),
    "label.status.rejected": B("Rejected", "مرفوض"),
    "label.status.changes_requested": B("Changes requested", "مطلوب تعديلات"),
    "label.status.expired": B("Expired", "منتهي الصلاحية"),
    "label.status.scheduled": B("Scheduled", "مجدول"),
    "label.status.published": B("Published", "منشور"),
    "label.status.failed": B("Failed", "فشل"),
    "label.status.unknown": B("Outcome unknown", "النتيجة غير معروفة"),
    "label.risk.low": B("Low risk", "مخاطر منخفضة"),
    "label.risk.medium": B("Medium risk", "مخاطر متوسطة"),
    "label.risk.high": B("High risk", "مخاطر عالية"),
    "label.risk.critical": B("Critical risk", "مخاطر حرجة"),
    "label.language.en": B("English", "الإنجليزية"),
    "label.language.ar": B("Arabic", "العربية"),
    "label.calendar.gregorian": B("Gregorian", "ميلادي"),
    "label.calendar.hijri": B("Hijri", "هجري"),
    "label.numerals.latin": B("Western digits (0-9)", "الأرقام اللاتينية (0-9)"),
    "label.numerals.arabic_indic": B("Arabic-Indic digits (٠-٩)", "الأرقام العربية المشرقية (٠-٩)"),
    "label.theme.system": B("Same as the device", "مثل إعداد الجهاز"),
    "label.theme.light": B("Light", "فاتح"),
    "label.theme.dark": B("Dark", "داكن"),
    "label.theme.high_contrast": B("High contrast", "تباين عالٍ"),
    "label.required": B("Required", "مطلوب"),
    "label.optional": B("Optional", "اختياري"),
    "label.loading": B("Loading…", "جارٍ التحميل…"),
    "label.empty": B("Nothing here yet.", "لا يوجد شيء هنا بعد."),
    "label.from_outside": B("From outside the organisation", "من خارج الجهة"),
    "label.said_by": B("Said by {name}", "قاله {name}"),
    "label.skip_to_content": B("Skip to main content", "الانتقال إلى المحتوى الرئيسي"),
    "label.acting_as": B("You are acting as {name}.", "أنت تتصرّف بصفة {name}."),
    "label.emergency_access": B(
        "Emergency access is open. Everything is recorded.", "الوصول الطارئ مفتوح، وكل شيء مسجّل."
    ),
    # --- approval cards ---
    "card.approval.title": B("Approval needed: {action}", "مطلوب اعتماد: {action}"),
    "card.approval.account": B("Account: {account}", "الحساب: {account}"),
    "card.approval.requested_by": B("Asked by {name}", "طلبه {name}"),
    "card.approval.requested_by_agent": B("Drafted by the agent", "صاغه الوكيل"),
    "card.approval.expires": B("Decide by {time}", "يُرجى البتّ قبل {time}"),
    "card.approval.text_fallback": B(
        "Reply /approve {code} or /reject {code} followed by a reason.",
        "أرسل ‎/approve {code}‎ أو ‎/reject {code}‎ مع ذكر السبب.",
    ),
    "card.approved_by": B("Approved by {name}", "اعتمده {name}"),
    "card.rejected_by": B("Rejected by {name}", "رفضه {name}"),
    "card.changes_requested_by": B("{name} asked for changes", "طلب {name} تعديلات"),
    "card.expired": B("This request expired.", "انتهت صلاحية هذا الطلب."),
    "card.cancelled": B("This request was withdrawn.", "سُحب هذا الطلب."),
    "card.superseded": B("The draft changed, so a new request was sent.", "تغيّرت المسودة، فأُرسل طلب جديد."),
    "card.already_decided": B("Already decided by {name}.", "سبق أن بتّ فيه {name}."),
    "card.not_yours": B(
        "Only this request's approvers can decide it.", "لا يبتّ في هذا الطلب إلا المعتمِدون المحدَّدون له."
    ),
    # --- chat answers ---
    "chat.welcome": B(
        "Hello. I am your organisation's KazSocial assistant. Send /help to see what I can do.",
        "مرحبًا، أنا مساعد KazSocial لجهتك. أرسل ‎/help‎ لمعرفة ما أستطيع فعله.",
    ),
    "chat.link.code": B(
        "Send this code to the bot in a direct chat: {code}. It works once, within {duration}.",
        "أرسل هذا الرمز إلى البوت في محادثة خاصة: {code}. يعمل مرة واحدة خلال {duration}.",
    ),
    "chat.link.done": B(
        "Linked as {name}. Your approval cards will come here.",
        "تم الربط باسم {name}، وستصلك بطاقات الاعتماد هنا.",
    ),
    "chat.link.direct_only": B(
        "Link codes work only in a direct chat with the bot. That code is now void.",
        "رموز الربط تعمل فقط في محادثة خاصة مع البوت، وقد أصبح ذلك الرمز لاغيًا.",
    ),
    "chat.link.too_many": B(
        "Too many tries. Wait a few minutes and ask for a new code.",
        "محاولات كثيرة. انتظر بضع دقائق واطلب رمزًا جديدًا.",
    ),
    "chat.link.removed": B("This chat account is no longer linked.", "لم يعد حساب المحادثة هذا مرتبطًا."),
    "chat.not_linked": B(
        'This chat account is not linked yet. Open "My chat apps" in KazSocial and send me the code.',
        'حساب المحادثة هذا غير مرتبط بعد. افتح "تطبيقات المحادثة الخاصة بي" في KazSocial وأرسل لي الرمز.',
    ),
    "chat.group.mention_only": B(
        "In groups I answer only when I am mentioned.", "في المجموعات لا أجيب إلا عند الإشارة إليّ."
    ),
    "chat.command.unknown": B("I do not know that command. Send /help.", "لا أعرف هذا الأمر. أرسل ‎/help‎."),
    "chat.command.direct_only": B(
        "That command works only in a direct chat.", "هذا الأمر يعمل فقط في المحادثة الخاصة."
    ),
    "chat.language.set": B("I will answer in English from now on.", "سأجيب بالعربية من الآن فصاعدًا."),
    "chat.quiet.set": B("Notifications are paused until {time}.", "الإشعارات متوقفة حتى {time}."),
    "chat.voice.listening": B("Listening to your voice note…", "جارٍ الاستماع إلى رسالتك الصوتية…"),
    "chat.voice.failed": B(
        "I could not understand the voice note. Please type it.", "تعذّر فهم الرسالة الصوتية، يرجى كتابتها."
    ),
    "chat.file.too_large": B(
        "That file is too large (at most {limit}).", "الملف أكبر من المسموح (الحد الأقصى {limit})."
    ),
    "chat.file.refused": B("That file was refused by the safety check.", "رُفض الملف في فحص الأمان."),
    "chat.kill_switch.engaged": B("All posting is stopped for {scope}.", "تم إيقاف كل النشر في {scope}."),
    "chat.kill_switch.released": B("Posting has resumed for {scope}.", "استُؤنف النشر في {scope}."),
    "chat.kill_switch.confirm": B(
        "Stop all posting for {scope}? Reply /stopall {scope} confirm.",
        "هل تريد إيقاف كل النشر في {scope}؟ أرسل ‎/stopall {scope} confirm‎.",
    ),
    "chat.away.set": B(
        "Out of office until {time}. {name} decides for you.", "تم تفعيل الغياب حتى {time}، وينوب عنك {name}."
    ),
    # --- email subjects ---
    "email.invitation.subject": B(
        "{inviter} invited you to {organisation}", "دعاك {inviter} للانضمام إلى {organisation}"
    ),
    "email.verify.subject": B("Confirm your email address", "تأكيد بريدك الإلكتروني"),
    "email.reset.subject": B("Reset your password", "إعادة تعيين كلمة المرور"),
    "email.magic_link.subject": B("Your sign-in link", "رابط تسجيل الدخول الخاص بك"),
    "email.code.subject": B("Your sign-in code: {code}", "رمز تسجيل الدخول: {code}"),
    "email.new_device.subject": B("New sign-in to your account", "تسجيل دخول جديد إلى حسابك"),
    "email.approval.subject": B("Approval needed: {summary}", "مطلوب اعتماد: {summary}"),
    "email.digest.subject": B("Your KazSocial digest", "ملخّصك من KazSocial"),
    "email.emergency_access.subject": B(
        "Emergency access was used in {organisation}", "استُخدم الوصول الطارئ في {organisation}"
    ),
    # --- sessions ---
    "session.expiring": B(
        "You will be signed out in {duration} because of inactivity.",
        "سيتم تسجيل خروجك خلال {duration} بسبب عدم النشاط.",
    ),
}

PLURALS: dict[str, PluralText] = {
    "duration.minutes": PluralText(
        english("{n} minute", "{n} minutes"),
        arabic("{n} دقيقة", "دقيقة واحدة", "دقيقتين", "{n} دقائق", "{n} دقيقة", "{n} دقيقة"),
    ),
    "duration.hours": PluralText(
        english("{n} hour", "{n} hours"),
        arabic("{n} ساعة", "ساعة واحدة", "ساعتين", "{n} ساعات", "{n} ساعة", "{n} ساعة"),
    ),
    "duration.days": PluralText(
        english("{n} day", "{n} days"),
        arabic("{n} يوم", "يوم واحد", "يومين", "{n} أيام", "{n} يومًا", "{n} يوم"),
    ),
    "count.approvals_waiting": PluralText(
        english("{n} approval is waiting for you", "{n} approvals are waiting for you"),
        arabic(
            "لا توجد اعتمادات بانتظارك",
            "اعتماد واحد بانتظارك",
            "اعتمادان بانتظارك",
            "{n} اعتمادات بانتظارك",
            "{n} اعتمادًا بانتظارك",
            "{n} اعتماد بانتظارك",
        ),
    ),
    "count.mentions_new": PluralText(
        english("{n} new mention", "{n} new mentions"),
        arabic(
            "لا توجد إشارات جديدة",
            "إشارة جديدة واحدة",
            "إشارتان جديدتان",
            "{n} إشارات جديدة",
            "{n} إشارة جديدة",
            "{n} إشارة جديدة",
        ),
    ),
    "count.members": PluralText(
        english("{n} member", "{n} members"),
        arabic("لا يوجد أعضاء", "عضو واحد", "عضوان", "{n} أعضاء", "{n} عضوًا", "{n} عضو"),
    ),
    "count.characters_left": PluralText(
        english("{n} character left", "{n} characters left"),
        arabic(
            "لم يبقَ أي حرف", "بقي حرف واحد", "بقي حرفان", "بقيت {n} أحرف", "بقي {n} حرفًا",
            "بقي {n} حرف",
        ),
    ),
}


def message(key: str, locale: Locale, overrides: Mapping[str, B] | None = None, **params: object) -> str:
    """The catalogue text for *key* in *locale*, filled with *params*.

    An organisation's override of the wording comes first.
    """
    entry = (overrides or {}).get(key) or MESSAGES[key]
    return entry.text(locale).format(**params)


async def export_catalogue(fmt: str, locale: Locale) -> bytes:
    """The catalogue for translators, as XLIFF 2.0 or a gettext PO file."""
    not_wired("i18n.catalogue.export")
