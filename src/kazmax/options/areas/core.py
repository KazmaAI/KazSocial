"""Options of the core."""

from __future__ import annotations

from kazmax.core.i18n import Bilingual as B
from kazmax.options.model import Area, Option, Status

OPTIONS: tuple[Option, ...] = (
    Option("core.ids.uuid7", Area.CORE,
           B("Time-sorted identifiers (UUID v7)", "معرّفات مرتبة زمنيًا (UUID v7)"),
           "py:kazmax.core.ids:new_id", Status.WIRED),
    Option("core.context", Area.CORE,
           B("Request context with a required organisation", "سياق الطلب مع جهة إلزامية"),
           "py:kazmax.core.context:Context", Status.WIRED),
    Option("core.errors", Area.CORE,
           B("Safe, coded errors", "أخطاء آمنة برموز ثابتة"),
           "py:kazmax.core.errors:KazmaXError", Status.WIRED),
    Option("core.errors.not_wired", Area.CORE,
           B("Declared-but-not-wired signal", "إشارة خيار معلن وغير موصول"),
           "py:kazmax.core.errors:NotWired", Status.WIRED),
    Option("core.i18n.bilingual", Area.CORE,
           B("English and Arabic text pairs", "نصوص مزدوجة بالعربية والإنجليزية"),
           "py:kazmax.core.i18n:Bilingual", Status.WIRED),
    Option("core.effects.result", Area.CORE,
           B("Action outcome: done, refused or unknown", "نتيجة الإجراء: تم أو رُفض أو غير معروف"),
           "py:kazmax.core.effects:EffectResult", Status.WIRED),
    Option("core.text.fold", Area.CORE,
           B("One text normaliser for English and Arabic", "موحِّد نصوص واحد للعربية والإنجليزية"),
           "py:kazmax.core.text:fold",
           notes="Port from Kazma's fold_for_search and word_search.fold."),
    Option("core.text.same_name", Area.CORE,
           B("Name matching without the prefix trap", "مطابقة الأسماء دون فخ السوابق"),
           "py:kazmax.core.text:same_name", requires=("core.text.fold",),
           notes="Port from Kazma's memory/mention_match.py."),
    Option("core.text.direction", Area.CORE,
           B("Text direction from its own language", "اتجاه النص حسب لغته"),
           "py:kazmax.core.text:direction_of_text"),
    Option("core.options.registry", Area.CORE,
           B("Catalogue of every option", "فهرس كل الخيارات"),
           "py:kazmax.options.registry:all_options", Status.WIRED),
    Option("core.options.gates", Area.CORE,
           B("Gates holding catalogue, code and schema together", "بوابات تربط الفهرس بالشيفرة والمخطط"),
           "py:kazmax.options.gates:stub_problems", Status.WIRED),
    Option("core.ports.base", Area.CORE,
           B("Port and adapter contracts", "عقود المنافذ والمحوّلات"),
           "py:kazmax.ports.base:Port", Status.WIRED),
)
