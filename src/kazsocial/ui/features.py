"""App-wide features of the admin web app; each is one option (``ui.<key>``)."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B


@dataclass(frozen=True, slots=True)
class UiFeature:
    key: str
    title: B
    notes: str = ""

    @property
    def option_id(self) -> str:
        return f"ui.{self.key}"


F = UiFeature


class UiFeatures:
    """Every app-wide feature, by key."""

    dark_mode = F(
        "dark_mode", B("Dark mode", "الوضع الداكن"), "Follows the system unless the member chooses."
    )
    high_contrast = F("high_contrast", B("High-contrast theme", "سمة عالية التباين"))
    density = F("density", B("Compact and comfortable layouts", "تخطيط مضغوط وتخطيط مريح"))
    rtl = F(
        "rtl",
        B("Right-to-left layout for Arabic", "تخطيط من اليمين إلى اليسار للعربية"),
        "Logical CSS properties; icons with a direction mirror; text follows its own language.",
    )
    language_switch = F("language_switch", B("Switch language on any page", "تبديل اللغة من أي صفحة"))
    hijri_dates = F(
        "hijri_dates",
        B("Hijri dates, alone or beside Gregorian", "التاريخ الهجري وحده أو بجانب الميلادي"),
        "Umm al-Qura, the arithmetic calendar or announced dates, as each member chooses.",
    )
    numerals = F("numerals", B("Western or Arabic-Indic digits", "الأرقام اللاتينية أو العربية المشرقية"))
    time_zones = F(
        "time_zones", B("Times in each member's time zone", "الأوقات بحسب المنطقة الزمنية لكل عضو")
    )
    branding = F("branding", B("Organisation branding", "الهوية البصرية للجهة"))
    white_label = F("white_label",
        B("White label, without the KazSocial name", "علامة بيضاء دون اسم KazSocial"))
    custom_domain = F(
        "custom_domain", B("The web app on the organisation's own domain", "التطبيق على نطاق الجهة الخاص")
    )
    pwa = F(
        "pwa",
        B("Installable web app", "تطبيق ويب قابل للتثبيت"),
        "A progressive web app with an offline shell.",
    )
    responsive = F("responsive", B("Works on phones and tablets", "يعمل على الهواتف والأجهزة اللوحية"))
    mobile_app = F(
        "mobile_app",
        B("Mobile app for iOS and Android", "تطبيق الجوال لنظامي iOS وأندرويد"),
        "A native shell around the web app; push through the notify.mobile options.",
    )
    realtime = F(
        "realtime",
        B("Live updates without reloading", "تحديثات فورية دون إعادة التحميل"),
        "Server-Sent Events from /v1/events/stream.",
    )
    command_palette = F("command_palette", B("Command palette", "لوحة الأوامر"))
    keyboard_shortcuts = F("keyboard_shortcuts", B("Keyboard shortcuts", "اختصارات لوحة المفاتيح"))
    bulk_actions = F("bulk_actions", B("Act on many items at once", "تنفيذ إجراء على عدة عناصر معًا"))
    saved_views = F("saved_views", B("Saved filters and views", "المرشّحات والعروض المحفوظة"))
    table_export = F("table_export", B("Export any table", "تصدير أي جدول"))
    post_preview = F(
        "post_preview", B("Preview a post as it will look on X", "معاينة المنشور كما سيظهر على إكس")
    )
    draft_diff = F("draft_diff", B("See what changed between draft versions", "عرض الفروق بين نسخ المسودة"))
    print_views = F(
        "print_views",
        B("Print and PDF views of approvals and reports", "عروض للطباعة وPDF للاعتمادات والتقارير"),
        "For bodies that file paper records of approvals.",
    )
    guided_tour = F("guided_tour", B("Guided tour for new members", "جولة إرشادية للأعضاء الجدد"))
    embed_teams_tab = F(
        "embed_teams_tab",
        B("Approvals queue as a Microsoft Teams tab", "قائمة الاعتمادات كتبويب في مايكروسوفت تيمز"),
    )
    embed_slack_home = F(
        "embed_slack_home",
        B("Approvals in the Slack app's home", "الاعتمادات في الصفحة الرئيسية لتطبيق سلاك"),
    )
    session_banners = F(
        "session_banners",
        B(
            "Clear banners during emergency access or acting as a member",
            "تنبيهات واضحة أثناء الوصول الطارئ أو التصرّف بصفة عضو",
        ),
    )
    safe_rendering = F(
        "safe_rendering",
        B("Outside text shown as text, never as markup", "عرض النصوص الخارجية كنص لا كترميز"),
        "Posts, mentions and DMs are escaped; links are shown with their real address.",
    )
    content_security_policy = F(
        "content_security_policy", B("Strict content security policy", "سياسة أمان محتوى صارمة")
    )


#: Every feature.
UI_FEATURES: tuple[UiFeature, ...] = tuple(v for v in vars(UiFeatures).values() if isinstance(v, UiFeature))
