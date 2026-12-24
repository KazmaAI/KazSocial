"""Options of the flows module. Every one is a stub."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "flows"
_P = "py:kazsocial.modules.flows"


def _table(option_id: str, table: str, en: str, ar: str) -> Option:
    return Option(option_id, _M, B(f"Table: {en}", f"جدول: {ar}"), f"table:{table}")


OPTIONS: tuple[Option, ...] = (
    Option("flows.store.postgres", _M, B("Flows in Postgres", "التدفقات في Postgres"),
           f"{_P}.adapters.postgres:PostgresFlowStore", status=Status.WIRED,
           notes="flows, flow_runs and flow_answers. One answer per interaction."),
    Option("flows.create", _M, B("Create a flow", "إنشاء تدفق"),
           f"{_P}.services.loop:FlowService.create", status=Status.WIRED),
    Option("flows.update", _M, B("Update a flow", "تحديث تدفق"),
           f"{_P}.services.loop:FlowService.update"),
    Option("flows.pause", _M, B("Pause a flow", "إيقاف تدفق"),
           f"{_P}.services.loop:FlowService.pause"),
    Option("flows.resume", _M, B("Resume a flow", "استئناف تدفق"),
           f"{_P}.services.loop:FlowService.resume"),
    Option("flows.archive", _M, B("Archive a flow", "أرشفة تدفق"),
           f"{_P}.services.loop:FlowService.archive"),
    Option("flows.match", _M, B("Match flows to an interaction", "مطابقة التدفقات لتفاعل"),
           f"{_P}.services.loop:FlowService.match", status=Status.WIRED,
           notes="Any network. The network id is a condition, empty means any."),
    Option("flows.run", _M, B("Run the matching flows", "تشغيل التدفقات المطابقة"),
           f"{_P}.services.loop:FlowService.run", status=Status.WIRED,
           notes="Asks the governor. Automatic approval does not skip it."),
    Option("flows.reply_now", _M,
           B("Reply now with an approved template", "الرد الآن بقالب معتمد"),
           f"{_P}.services.loop:FlowService.reply_now", status=Status.WIRED,
           notes="Sends. Flows asks the governor, then the network. Any network."),
    Option("flows.quote_now", _M,
           B("Quote now with an approved template", "الاقتباس الآن بقالب معتمد"),
           f"{_P}.services.loop:FlowService.quote_now",
           notes="Sends. The same path as a reply."),
    Option("flows.reply_private", _M,
           B("Send a private reply after a permit", "إرسال رد خاص بعد تصريح"),
           f"{_P}.services.loop:FlowService.reply_private",
           notes="Any network. The draft is the wording. Asks conversations to clear expired text."),
    Option("flows.draft_template", _M,
           B("Draft a private message from an approved template",
             "إعداد مسودة رسالة خاصة من قالب معتمد"),
           f"{_P}.services.loop:FlowService.draft_template", status=Status.WIRED,
           notes="Sends nothing. send_private sends it, with the same floors and approval."),
    Option("flows.send_private", _M,
           B("Send a private message after a permit", "إرسال رسالة خاصة بعد تصريح"),
           f"{_P}.services.loop:FlowService.send_private", status=Status.WIRED,
           notes="Only after the person wrote. The opt-out floor applies to every network."),
    Option("flows.draft_from_brief", _M,
           B("Draft a post from a brief", "صياغة منشور من موجز"),
           f"{_P}.services.loop:FlowService.draft_from_brief",
           notes="The agent writes it. Any network."),
    Option("flows.draft_thread", _M,
           B("Draft a thread from a brief", "صياغة سلسلة منشورات من موجز"),
           f"{_P}.services.loop:FlowService.draft_thread"),
    Option("flows.draft_variants", _M,
           B("Suggest alternative wordings", "اقتراح صياغات بديلة"),
           f"{_P}.services.loop:FlowService.draft_variants"),
    Option("flows.translate_draft", _M,
           B("Translate a draft between English and Arabic", "ترجمة مسودة بين العربية والإنجليزية"),
           f"{_P}.services.loop:FlowService.translate_draft"),
    Option("flows.deletion.answer", _M,
           B("Drop the answer slot when the post is deleted", "إسقاط خانة الإجابة عند حذف المنشور"),
           f"{_P}.kinds:on_network_deletion",
           notes="The payload has no content."),
    _table("flows.table.flows", "flows", "flows", "التدفقات"),
    _table("flows.table.runs", "flow_runs", "flow runs", "تشغيل التدفقات"),
    _table("flows.table.answers", "flow_answers", "answer slots", "خانات الإجابة"),
    _table("flows.table.reconciliations", "flow_reconciliations",
           "questions about unsettled sends", "السؤال عن الإرسال غير المحسوم"),
)
