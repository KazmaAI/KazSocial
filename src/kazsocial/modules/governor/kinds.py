"""Action kinds the governor owns, and the check that an id is registered.

A network registers its own kinds. This file is not a closed list of them.
"""

from __future__ import annotations

from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

ACTION_KINDS = (
    Declaration("governor.schedule", B("Schedule an action", "جدولة إجراء")),
    Declaration("governor.campaign_launch", B("Launch a campaign", "إطلاق حملة")),
    Declaration("governor.automated_reply_rule", B("Change an automatic-reply rule",
                                                   "تغيير قاعدة رد تلقائي")),
    Declaration("governor.approved_answer", B("Change an approved answer", "تغيير إجابة معتمدة")),
    Declaration("governor.persona_change", B("Change a persona", "تغيير شخصية")),
    Declaration("governor.stance_change", B("Change a stance", "تغيير موقف")),
    Declaration("governor.role_grant", B("Grant a role", "منح دور")),
    Declaration("governor.data_export", B("Export data", "تصدير بيانات")),
    Declaration("governor.memory_forget", B("Forget from memory", "حذف من الذاكرة")),
    Declaration("governor.retention_change", B("Change retention", "تغيير الاحتفاظ")),
    Declaration("governor.legal_hold_release", B("Release a legal hold", "رفع تحفّظ قانوني")),
    Declaration("governor.kill_switch_release", B("Release the stop-all switch",
                                                  "إلغاء الإيقاف الشامل")),
    Declaration("governor.account_connect", B("Connect an account", "ربط حساب")),
    Declaration("governor.webhook_create", B("Create a webhook", "إنشاء خطاف ويب")),
    Declaration("governor.model_route_change", B("Change a model route", "تغيير مسار نموذج")),
    Declaration("governor.plugin_install", B("Install a plugin", "تثبيت إضافة")),
)


def require_action(registries: object, action_id: str) -> None:
    """Refuse *action_id* unless ACTION_KINDS, in some installed module, registers it.

    approval_policies.action, governor_decisions.action, conv_drafts.action and
    conv_publications.action store this text. The check is
    ``kazsocial.kernel.registry.require``, on the registries passed in.
    """
    from kazsocial.kernel.registry import RegistryKind, require

    require(registries, RegistryKind.ACTION_KINDS, action_id,
            message="That action is not registered.", reason="unregistered_action")


def require_tool(registries: object, tool_id: str) -> None:
    """Refuse *tool_id* unless it is a declared tool option.

    ``tool_policies.tool`` stores this text. ``ToolPolicyService`` checks it.
    A tool id starts with ``tool.`` or contains ``.tool.``, so a network adds
    ``x.tool.*`` without editing the governor.
    """
    from kazsocial.kernel.registry import RegistryKind, require

    if not (tool_id.startswith("tool.") or ".tool." in tool_id):
        raise RefusedBeforeEffect("That tool is not registered.", reason="unregistered_tool")
    # One MCP server's tool is named ``tool.mcp.<name>``: no option of its own.
    declared = "tool.mcp" if tool_id.startswith("tool.mcp.") and tool_id != "tool.mcp." else tool_id
    require(registries, RegistryKind.OPTIONS, declared,
            message="That tool is not registered.", reason="unregistered_tool")
