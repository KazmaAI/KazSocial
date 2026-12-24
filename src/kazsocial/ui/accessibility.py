"""Accessibility: the rules the web app, the chat cards and the posts themselves follow.

The target is WCAG 2.2 level AA in English and Arabic. Each rule is one option
(``a11y.<key>``). The checks on posts (alt text, captions, hashtags) run on
every draft before it can be approved, as warnings or as refusals by the
organisation's setting.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.i18n import Locale


@dataclass(frozen=True, slots=True)
class A11yRule:
    key: str
    title: B
    reference: str = ""  # the success criterion or standard it comes from

    @property
    def option_id(self) -> str:
        return f"a11y.{self.key}"


A = A11yRule


class A11yRules:
    """Every accessibility rule, by key."""

    wcag22_aa = A("wcag22_aa", B("WCAG 2.2 level AA", "إرشادات WCAG 2.2 بالمستوى AA"), "W3C WCAG 2.2")
    en_301_549 = A(
        "en_301_549",
        B("EN 301 549 (European accessibility standard)", "المعيار الأوروبي لإمكانية الوصول EN 301 549"),
        "ETSI EN 301 549",
    )
    section_508 = A(
        "section_508", B("Section 508 (United States)", "البند 508 (الولايات المتحدة)"), "36 CFR 1194"
    )
    screen_reader_labels = A(
        "screen_reader_labels",
        B("Every control has a name for screen readers", "لكل عنصر تحكّم اسم تقرؤه برامج قراءة الشاشة"),
        "WCAG 4.1.2",
    )
    keyboard_navigation = A(
        "keyboard_navigation",
        B("Everything works from the keyboard", "كل شيء يعمل من لوحة المفاتيح"),
        "WCAG 2.1.1",
    )
    focus_visible = A(
        "focus_visible",
        B("The focus is always visible and never hidden", "التركيز ظاهر دائمًا ولا يُحجب"),
        "WCAG 2.4.7, 2.4.11",
    )
    skip_links = A("skip_links", B("Skip to main content", "الانتقال إلى المحتوى الرئيسي"), "WCAG 2.4.1")
    colour_contrast = A(
        "colour_contrast",
        B("Enough colour contrast in every theme", "تباين ألوان كافٍ في كل سمة"),
        "WCAG 1.4.3, 1.4.11",
    )
    text_resize = A(
        "text_resize",
        B("Text can be enlarged to 200% without loss", "تكبير النص حتى ٢٠٠٪ دون فقد"),
        "WCAG 1.4.4, 1.4.10",
    )
    reduced_motion = A(
        "reduced_motion", B("Respects reduced motion", "احترام تفضيل تقليل الحركة"), "WCAG 2.3.3"
    )
    target_size = A(
        "target_size", B("Targets large enough to press", "أهداف كبيرة بما يكفي للضغط"), "WCAG 2.5.8"
    )
    dragging_alternative = A(
        "dragging_alternative",
        B("Anything dragged can also be done without dragging", "كل ما يُسحب يمكن فعله دون سحب"),
        "WCAG 2.5.7",
    )
    accessible_authentication = A(
        "accessible_authentication",
        B("Sign-in with no memory or puzzle test", "دخول دون اختبار للذاكرة أو ألغاز"),
        "WCAG 3.3.8: paste allowed, passkeys, no image puzzles",
    )
    timeout_warning = A(
        "timeout_warning", B("Warning before a session times out", "تنبيه قبل انتهاء الجلسة"), "WCAG 2.2.1"
    )
    error_identification = A(
        "error_identification",
        B("Errors described in text, in both languages", "وصف الأخطاء نصًّا باللغتين"),
        "WCAG 3.3.1, 3.3.3",
    )
    consistent_help = A(
        "consistent_help",
        B("Help in the same place on every page", "المساعدة في المكان نفسه في كل صفحة"),
        "WCAG 3.2.6",
    )
    language_of_parts = A(
        "language_of_parts",
        B("Each text marked with its own language and direction", "تمييز كل نص بلغته واتجاهه"),
        "WCAG 3.1.1, 3.1.2",
    )
    rtl_mirroring = A(
        "rtl_mirroring",
        B("Layout and directional icons mirror in Arabic", "انعكاس التخطيط والأيقونات الاتجاهية في العربية"),
    )
    chart_alternatives = A(
        "chart_alternatives",
        B("Every chart has a table and a summary", "لكل رسم بياني جدول وملخّص"),
        "WCAG 1.1.1",
    )
    chat_text_fallback = A(
        "chat_text_fallback",
        B(
            "Every chat-card button also works as a typed command",
            "كل زر في بطاقة المحادثة يعمل أيضًا كأمر مكتوب",
        ),
    )
    automated_checks = A(
        "automated_checks",
        B("Automated accessibility checks on every page", "فحوص آلية لإمكانية الوصول في كل صفحة"),
        "axe-core in the browser tests",
    )
    assistive_tech_testing = A(
        "assistive_tech_testing",
        B(
            "Tested with screen readers in English and Arabic",
            "مختبَر ببرامج قراءة الشاشة بالعربية والإنجليزية",
        ),
        "NVDA, JAWS, VoiceOver, TalkBack",
    )
    statement = A("statement", B("Published accessibility statement", "بيان منشور لإمكانية الوصول"))


#: Every rule.
A11Y_RULES: tuple[A11yRule, ...] = tuple(v for v in vars(A11yRules).values() if isinstance(v, A11yRule))


def contrast_ratio(foreground: str, background: str) -> float:
    """The WCAG contrast ratio of two ``#rrggbb`` colours (1 to 21)."""

    def luminance(colour: str) -> float:
        value = colour.lstrip("#")
        if len(value) != 6:
            raise ValueError(f"not a #rrggbb colour: {colour!r}")
        channels = []
        for i in (0, 2, 4):
            c = int(value[i : i + 2], 16) / 255
            channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
        r, g, b = channels
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def missing_alt_text(media: Sequence[Mapping[str, str]]) -> tuple[int, ...]:
    """The positions of images and GIFs in a draft that have no alt text (X allows up to 1,000 characters)."""
    not_wired("a11y.alt_text")


def missing_captions(media: Sequence[Mapping[str, str]]) -> tuple[int, ...]:
    """The positions of videos in a draft that have no captions file."""
    not_wired("a11y.captions")


def hashtag_problems(text: str) -> tuple[str, ...]:
    """Hashtags a screen reader will read badly (multi-word tags not in CamelCase)."""
    not_wired("a11y.hashtags")


def emoji_problems(text: str) -> tuple[str, ...]:
    """Emoji used in place of words, or so many that a screen reader is drowned in them."""
    not_wired("a11y.emoji")


def plain_language(text: str, locale: Locale) -> float:
    """How easy a draft is to read, by the measure for its language."""
    not_wired("a11y.plain_language")
