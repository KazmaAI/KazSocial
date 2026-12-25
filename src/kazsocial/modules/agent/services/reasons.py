"""Why a draft needs a person, in English and in Arabic.

The words are fixed here. No outside text and no error text is copied into one.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B

REASONS: dict[str, B] = {
    "language": B("The reply language was not checked", "لم يُتحقق من لغة الرد"),
    "wrong_language": B("The draft is not in the language it was to be written in",
                        "المسودة ليست باللغة المطلوبة"),
    "voice": B("The organisation's voice and stances were not read", "لم تُقرأ هوية الجهة ومواقفها"),
    "subjects": B("The subjects never to talk about were not read",
                  "لم تُقرأ الموضوعات الممنوع الحديث فيها"),
    "subject_message": B("The message is about a subject that needs a person",
                         "الرسالة عن موضوع يحتاج إلى شخص"),
    "subject_draft": B("The draft uses a word or a subject it must not",
                       "المسودة تستعمل كلمة أو موضوعًا ممنوعًا"),
    "knowledge": B("Knowledge was not searched", "لم يُبحث في المعرفة"),
    "memory": B("What is remembered could not be read", "تعذّرت قراءة الذاكرة"),
    "prompt": B("The organisation's prompt was not used", "لم تُستعمل تعليمات الجهة"),
    "tools": B("The tools could not be read", "تعذّرت قراءة الأدوات"),
    "tool_failed": B("A tool failed", "تعذّرت إحدى الأدوات"),
    "tool_approval": B("A tool needed a person's approval and was not run",
                       "احتاجت أداة إلى موافقة شخص ولم تُشغَّل"),
    "handoff": B("The agent asked for a person", "طلب الوكيل إحالة الأمر إلى شخص"),
    "message_cut": B("The message was too long and was cut", "كانت الرسالة طويلة فاقتُطعت"),
    "context_dropped": B("Some material did not fit and was left out", "تعذّر إدراج بعض المواد فحُذفت"),
    "screen": B("The message was not screened for injected instructions",
                "لم تُفحص الرسالة بحثًا عن تعليمات مدسوسة"),
    "injection": B("The outside text looks like it gives instructions",
                   "يبدو أن النص الخارجي يحاول إعطاء تعليمات"),
    "length": B("The draft was cut off", "المسودة مبتورة"),
    "claims_unchecked": B("The claims were not checked", "لم يُتحقق من الادعاءات"),
    "claims_unsupported": B("A claim is not supported by knowledge", "ادعاء لا تسنده المعرفة"),
    "internal_quoted": B("The draft repeats internal words", "المسودة تكرر نصًا داخليًا"),
    "instructions_quoted": B("The draft repeats the instructions it was given",
                             "المسودة تكرر التعليمات المعطاة للوكيل"),
    "attachment_unseen": B("The message has an attachment that cannot be seen",
                           "في الرسالة مرفق لا يمكن الاطلاع عليه"),
    "too_long": B("The draft is longer than the reply style allows",
                  "المسودة أطول مما يسمح به أسلوب الرد"),
    "review_missing": B("No reviewer looked at the draft", "لم يراجع المسودة أي مراجع"),
    "review": B("The reviewer is not content", "المراجع غير راضٍ عن المسودة"),
    "moderation_missing": B("The content checks did not run", "لم تُجرَ فحوص المحتوى"),
    "moderation": B("A content check asks for a person", "أحد فحوص المحتوى يطلب شخصًا"),
    "model_asks": B("The model asked for a person", "طلب النموذج إحالة الأمر إلى شخص"),
    "edited": B("A person's edit was not checked", "لم يُفحص تعديل الشخص"),
    "unchecked": B("Drafted without any check", "صيغت دون أي فحص"),
}


class Reasons:
    """The reasons of one draft, each said once, in the order they were found."""

    def __init__(self) -> None:
        self._codes: dict[str, None] = {}

    def add(self, code: str) -> None:
        if code not in REASONS:
            raise KeyError(code)
        self._codes[code] = None

    def codes(self) -> tuple[str, ...]:
        return tuple(self._codes)

    def text(self) -> str | None:
        """Every reason, ``English | Arabic``, or None when nobody is needed."""
        if not self._codes:
            return None
        english = "; ".join(REASONS[code].en for code in self._codes)
        arabic = "؛ ".join(REASONS[code].ar for code in self._codes)
        return f"{english} | {arabic}"
