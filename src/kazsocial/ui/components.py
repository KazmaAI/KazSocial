"""Shared components of the admin web app; each is one option (``ui.component.<key>``).

A component is built once and used on every page that needs it, so a fix or a
translation reaches every page at once.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B


@dataclass(frozen=True, slots=True)
class Component:
    key: str
    title: B
    notes: str = ""

    @property
    def option_id(self) -> str:
        return f"ui.component.{self.key}"


C = Component


class Components:
    """Every shared component, by key."""

    app_shell = C("app_shell", B("App shell and navigation", "إطار التطبيق والتنقّل"))
    approval_card = C(
        "approval_card", B("Approval card", "بطاقة الاعتماد"), "The same facts and buttons as the chat card."
    )
    post_preview = C("post_preview", B("Post preview", "معاينة المنشور"))
    composer = C(
        "composer",
        B("Post composer", "محرّر المنشورات"),
        "Thread splitting, media, polls and the weighted character counter.",
    )
    character_counter = C(
        "character_counter",
        B("Character counter (X's weighted count)", "عدّاد الأحرف (العدّ الموزون في إكس)"),
    )
    alt_text_field = C("alt_text_field", B("Alt text field", "حقل النص البديل"))
    media_picker = C("media_picker", B("Media picker", "منتقي الوسائط"))
    draft_diff = C("draft_diff", B("Draft comparison", "مقارنة المسودات"))
    comment_thread = C("comment_thread", B("Comments on a draft", "التعليقات على المسودة"))
    risk_badge = C("risk_badge", B("Risk badge", "شارة مستوى المخاطر"))
    status_badge = C("status_badge", B("Status badge", "شارة الحالة"))
    date_display = C(
        "date_display",
        B("Date and time display", "عرض التاريخ والوقت"),
        "Calendar, numerals and time zone from the member's preferences.",
    )
    date_picker = C("date_picker", B("Date picker (Gregorian and Hijri)", "منتقي التاريخ (ميلادي وهجري)"))
    number_display = C("number_display", B("Number display", "عرض الأرقام"))
    relative_time = C("relative_time", B('Relative time ("5 minutes ago")', 'الوقت النسبي ("منذ ٥ دقائق")'))
    calendar_grid = C("calendar_grid", B("Calendar grid", "شبكة التقويم"))
    data_table = C("data_table", B("Data table with cursor paging", "جدول بيانات بترقيم المؤشر"))
    filter_bar = C("filter_bar", B("Filter bar", "شريط التصفية"))
    empty_state = C("empty_state", B("Empty state", "حالة عدم وجود بيانات"))
    error_state = C("error_state", B("Error state with a safe message", "حالة الخطأ برسالة آمنة"))
    confirm_dialog = C("confirm_dialog", B("Confirmation dialog", "مربع التأكيد"))
    toast = C("toast", B("Toast message", "رسالة منبثقة قصيرة"))
    notification_bell = C("notification_bell", B("Notification bell", "جرس الإشعارات"))
    language_switcher = C("language_switcher", B("Language switcher", "مبدّل اللغة"))
    theme_switcher = C("theme_switcher", B("Theme switcher", "مبدّل السمة"))
    stop_all_button = C(
        "stop_all_button",
        B("Stop-all button", "زر الإيقاف الشامل"),
        "Always reachable; asks for a reason and a confirmation.",
    )
    quota_meter = C("quota_meter", B("X quota meter", "مؤشر حصة إكس"))
    budget_meter = C("budget_meter", B("Model budget meter", "مؤشر ميزانية النماذج"))
    org_tree = C("org_tree", B("Organisation tree", "شجرة الهيكل التنظيمي"))
    role_matrix = C("role_matrix", B("Role and permission matrix", "مصفوفة الأدوار والصلاحيات"))
    member_picker = C("member_picker", B("Member picker", "منتقي الأعضاء"))
    person_card = C("person_card", B("Audience person card", "بطاقة شخص من الجمهور"))
    fact_row = C(
        "fact_row",
        B("Memory fact with its source", "معلومة من الذاكرة مع مصدرها"),
        "Shows who said it, where, and when; outside text is marked as such.",
    )
    audit_timeline = C("audit_timeline", B("Audit timeline", "الخط الزمني للتدقيق"))
    link_code = C("link_code", B("Chat-app link code", "رمز ربط تطبيق المحادثة"))
    qr_code = C(
        "qr_code", B("QR code (authenticator setup, link codes)", "رمز QR (إعداد المصادقة ورموز الربط)")
    )
    secret_reveal = C(
        "secret_reveal",
        B("Show-once secret", "سرّ يُعرض مرة واحدة"),
        "For new API keys and recovery codes; copied, never shown again.",
    )
    command_palette = C("command_palette", B("Command palette", "لوحة الأوامر"))
    wizard = C("wizard", B("Step-by-step wizard", "معالج خطوة بخطوة"))
    chart = C(
        "chart", B("Chart", "رسم بياني"), "Every chart has a table and a text summary for screen readers."
    )


#: Every component.
COMPONENTS: tuple[Component, ...] = tuple(v for v in vars(Components).values() if isinstance(v, Component))
