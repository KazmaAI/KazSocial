"""Options of the flows module. Every one is a stub."""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_M = "flows"
_P = "py:kazmax.modules.flows"


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _M, B(f"Table: {en}", f"جدول: {ar}"), f"table:{table}")


OPTIONS: tuple[Option, ...] = (
    Option("flows.store.postgres", _M, B("Flows in Postgres", "التدفقات في Postgres"),
           f"{_P}.adapters.postgres:PostgresFlowStore",
           notes="flows, flow_runs and flow_answers. One answer per interaction."),
    Option("flows.create", _M, B("Create a flow", "إنشاء تدفق"),
           f"{_P}.services.loop:FlowService.create"),
    Option("flows.update", _M, B("Update a flow", "تحديث تدفق"),
           f"{_P}.services.loop:FlowService.update"),
    Option("flows.pause", _M, B("Pause a flow", "إيقاف تدفق"),
           f"{_P}.services.loop:FlowService.pause"),
    Option("flows.resume", _M, B("Resume a flow", "استئناف تدفق"),
           f"{_P}.services.loop:FlowService.resume"),
    Option("flows.archive", _M, B("Archive a flow", "أرشفة تدفق"),
           f"{_P}.services.loop:FlowService.archive"),
    Option("flows.match", _M, B("Match flows to an interaction", "مطابقة التدفقات لتفاعل"),
           f"{_P}.services.loop:FlowService.match",
           notes="Any network. The network id is a condition, empty means any."),
    Option("flows.run", _M, B("Run the matching flows", "تشغيل التدفقات المطابقة"),
           f"{_P}.services.loop:FlowService.run",
           notes="Asks the governor. Automatic approval does not skip it."),
    Option("flows.reply_now", _M,
           B("Reply now with an approved template", "الرد الآن بقالب معتمد"),
           f"{_P}.services.loop:FlowService.reply_now",
           notes="Sends. Flows asks the governor, then the network. Any network."),
    Option("flows.quote_now", _M,
           B("Quote now with an approved template", "الاقتباس الآن بقالب معتمد"),
           f"{_P}.services.loop:FlowService.quote_now",
           notes="Sends. The same path as a reply."),
    _table("flows.table.flows", "flows", "flows", "التدفقات"),
    _table("flows.table.runs", "flow_runs", "flow runs", "تشغيل التدفقات"),
    _table("flows.table.answers", "flow_answers", "answer slots", "خانات الإجابة"),
)
