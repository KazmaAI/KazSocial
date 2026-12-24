"""The built-in roles every organisation starts with.

Built-in roles are fixed: an organisation that needs another mix makes a
custom role from the same permissions (``authz.roles.custom``). A role is
held at a scope (the organisation, a unit, a workspace or one X account), so
"publisher of this one account" is a grant, not a role. Each built-in role is
one option (``authz.role.<key>``).
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.modules.tenancy.services.permissions import OPERATOR_PERMISSIONS, PERMISSIONS, SELF_PERMISSIONS
from kazsocial.kernel.i18n import Bilingual as B


@dataclass(frozen=True, slots=True)
class BuiltinRole:
    key: str
    title: B
    description: B
    permissions: frozenset[str]

    @property
    def option_id(self) -> str:
        return f"authz.role.{self.key}"


def _all_but(*excluded: str) -> frozenset[str]:
    return frozenset(PERMISSIONS) - OPERATOR_PERMISSIONS - frozenset(excluded)


_READ_ONLY = frozenset(p for p in PERMISSIONS if p.endswith(".view")) - OPERATOR_PERMISSIONS

_VIEWER = SELF_PERMISSIONS | {
    "tenant.view",
    "workspace.view",
    "network_account.view",
    "post.view",
    "draft.view",
    "schedule.view",
    "campaign.view",
    "notification.view",
    "kill_switch.view",
    "approval.view",
    "api_key.own",
}

_DRAFTER = _VIEWER | {
    "member.view",
    "draft.create",
    "draft.edit",
    "draft.delete",
    "draft.comment",
    "media.view",
    "media.upload",
    "media.delete",
    "mention.view",
    "mention.manage",
    "dm.view",
    "list.view",
    "space.view",
    "community.view",
    "bookmark.view",
    "behaviour.view",
    "approval.request",
    "agent.view",
    "agent.run",
    "audience.view",
    "audience.note",
    "memory.view",
    "knowledge.view",
    "moderation.view",
    "monitor.view",
    "quota.view",
    "network_note.view",
}

_REVIEWER = _VIEWER | {
    "member.view",
    "draft.edit",
    "media.view",
    "mention.view",
    "dm.view",
    "behaviour.view",
    "approval.decide",
    "approval.edit_and_approve",
    "agent.view",
    "audience.view",
    "memory.view",
    "knowledge.view",
    "moderation.view",
    "quota.view",
    "escalation.view",
    "draft.comment",
}

_PUBLISHER = (
    _REVIEWER
    | _DRAFTER
    | {
        "post.publish",
        "post.schedule",
        "post.edit",
        "post.delete",
        "post.pin",
        "reply.publish",
        "quote.publish",
        "repost.manage",
        "dm.send",
        "like.manage",
        "follow.manage",
        "bookmark.manage",
        "list.manage",
        "community.post",
        "schedule.manage",
        "campaign.manage",
        "campaign.launch",
        "kill_switch.engage",
        "escalation.manage",
    }
)

_ANALYST = _VIEWER | {
    "analytics.view",
    "report.view",
    "report.manage",
    "saved_view.manage",
    "quota.view",
    "audience.view",
    "mention.view",
    "monitor.view",
    "model.view",
    "data.export",
}

_AUDITOR = SELF_PERMISSIONS | _READ_ONLY | {"audit.export"}

_PRIVACY_OFFICER = _VIEWER | {
    "privacy.view",
    "retention.manage",
    "legal_hold.place",
    "legal_hold.release",
    "dsr.manage",
    "consent.manage",
    "processing_record.manage",
    "audience.view",
    "audience.export",
    "memory.view",
    "memory.forget",
    "memory.export",
    "audit.view",
    "audit.export",
    "compliance.view",
    "compliance.manage",
    "breach.manage",
}

_SECURITY_OFFICER = _VIEWER | {
    "member.view",
    "role.view",
    "security.view",
    "security_policy.view",
    "security_policy.manage",
    "session.manage",
    "api_key.view",
    "secret.view",
    "key.rotate",
    "audit.view",
    "audit.export",
    "alert.view",
    "access_review.manage",
    "elevation.approve",
    "sso.manage",
    "health.view",
    "siem.manage",
    "backup.view",
    "privacy.view",
    "breach.manage",
}

_CRISIS_MANAGER = _VIEWER | {
    "kill_switch.engage",
    "kill_switch.release",
    "crisis.activate",
    "mention.view",
    "approval.decide",
    "escalation.view",
    "escalation.manage",
}

R = BuiltinRole


class BuiltinRoles:
    """Every built-in role, by key."""

    owner = R(
        "owner",
        B("Owner", "المالك"),
        B("Everything, including deleting the organisation", "كل الصلاحيات، بما فيها حذف الجهة"),
        _all_but(),
    )
    admin = R(
        "admin",
        B("Administrator", "المسؤول"),
        B(
            "Everything except deleting or transferring the organisation and emergency access",
            "كل الصلاحيات عدا حذف الجهة ونقل ملكيتها والوصول الطارئ",
        ),
        _all_but("tenant.delete", "tenant.transfer", "break_glass.use", "member.impersonate"),
    )
    drafter = R(
        "drafter",
        B("Drafter", "المحرّر"),
        B("Writes drafts and submits them for approval", "يكتب المسودات ويرسلها للاعتماد"),
        frozenset(_DRAFTER),
    )
    reviewer = R(
        "reviewer",
        B("Reviewer", "المراجع"),
        B(
            "Reviews drafts, comments, and approves or rejects them",
            "يراجع المسودات ويعلّق عليها ويعتمدها أو يرفضها",
        ),
        frozenset(_REVIEWER),
    )
    publisher = R(
        "publisher",
        B("Publisher", "الناشر"),
        B(
            "Publishes and schedules approved posts, and can stop all posting",
            "ينشر المنشورات المعتمدة ويجدولها، ويستطيع إيقاف كل النشر",
        ),
        frozenset(_PUBLISHER),
    )
    analyst = R(
        "analyst",
        B("Analyst", "المحلّل"),
        B("Reads analytics and builds reports", "يطّلع على التحليلات ويُعدّ التقارير"),
        frozenset(_ANALYST),
    )
    auditor = R(
        "auditor",
        B("Auditor", "المدقّق"),
        B(
            "Sees everything and changes nothing; exports the audit log",
            "يطّلع على كل شيء دون أن يغيّر شيئًا، ويصدّر سجل التدقيق",
        ),
        frozenset(_AUDITOR),
    )
    viewer = R(
        "viewer",
        B("Viewer", "المطّلع"),
        B(
            "Sees accounts, posts, drafts and the calendar",
            "يطّلع على الحسابات والمنشورات والمسودات والتقويم",
        ),
        frozenset(_VIEWER),
    )
    privacy_officer = R(
        "privacy_officer",
        B("Privacy officer", "مسؤول الخصوصية"),
        B(
            "Handles retention, legal holds and data subject requests",
            "يتولّى الاحتفاظ بالبيانات والتحفّظات القانونية وطلبات أصحاب البيانات",
        ),
        frozenset(_PRIVACY_OFFICER),
    )
    security_officer = R(
        "security_officer",
        B("Security officer", "مسؤول الأمن"),
        B(
            "Sets sign-in policies, reviews access and watches security events",
            "يضبط سياسات الدخول ويراجع الصلاحيات ويتابع الأحداث الأمنية",
        ),
        frozenset(_SECURITY_OFFICER),
    )
    crisis_manager = R(
        "crisis_manager",
        B("Crisis manager", "مدير الأزمات"),
        B("Can stop and resume all posting in a crisis", "يستطيع إيقاف كل النشر واستئنافه في الأزمات"),
        frozenset(_CRISIS_MANAGER),
    )
    operator = R(
        "operator",
        B("Install operator", "مشغّل المنصّة"),
        B(
            "Runs a multi-tenant install; exists only in the operator's own organisation",
            "يدير منصّة متعددة الجهات، ولا يوجد إلا في جهة المشغّل نفسها",
        ),
        OPERATOR_PERMISSIONS | SELF_PERMISSIONS | {"health.view", "alert.view", "alert.manage"},
    )


#: Every built-in role.
BUILTIN_ROLES: tuple[BuiltinRole, ...] = tuple(
    v for v in vars(BuiltinRoles).values() if isinstance(v, BuiltinRole)
)

#: The built-in roles, by key.
ROLES_BY_KEY: dict[str, BuiltinRole] = {role.key: role for role in BUILTIN_ROLES}
