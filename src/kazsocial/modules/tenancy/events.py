"""The event types this module writes for the organisation and its members."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

EVENTS = (
    Declaration("tenancy.organisation_created", B("Organisation created", "أُنشئت جهة")),
    Declaration("tenancy.workspace_created", B("Workspace created", "أُنشئت مساحة عمل")),
    Declaration("tenancy.member_invited", B("Member invited", "دُعي عضو")),
    Declaration("tenancy.member_joined", B("Member joined", "انضم عضو")),
    Declaration("tenancy.member_removed", B("Member removed", "أُزيل عضو")),
    Declaration("tenancy.role_changed", B("Role changed", "تغيّر دور")),
    Declaration("tenancy.setting_changed", B("Setting changed", "تغيّر إعداد")),
    Declaration("tenancy.feature_flag_changed", B("Feature flag changed", "تغيّر مفتاح ميزة")),
)
