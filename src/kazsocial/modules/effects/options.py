"""Options of the effects module.

Moved from ``kazsocial/options/areas/platform.py``; the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "effects"

OPTIONS: tuple[Option, ...] = (
    # --- effects --------------------------------------------------------------------------------------------
    Option(
        "effects.api_idempotency", _M,
        B("Idempotency-Key on the API", "مفتاح منع التكرار في الواجهة البرمجية"),
        "py:kazsocial.modules.effects.services.idempotency:IdempotencyService.run",
        requires=("effects.idempotency.postgres",),
        status=Status.WIRED,
    ),
    Option(
        "effects.idempotency.postgres", _M,
        B("Idempotency keys in Postgres", "مفاتيح منع التكرار في بوستغريس"),
        "py:kazsocial.modules.effects.adapters.effects:PostgresIdempotencyStore",
        requires=("storage.postgres",),
        status=Status.WIRED,
    ),
    Option(
        "effects.idempotency_records", _M,
        B("Stored idempotency keys", "مفاتيح منع التكرار المخزنة"),
        "table:idempotency_keys",
    ),
    Option(
        "effects.journal.postgres", _M,
        B("Effect journal in Postgres", "دفتر الإجراءات الخارجية في بوستغريس"),
        "py:kazsocial.modules.effects.adapters.effects:PostgresEffectJournal",
        status=Status.WIRED,
        requires=("storage.postgres",),
    ),
    Option(
        "effects.journal_records", _M, B("Effect journal records", "سجلات دفتر الإجراءات"),
        "table:effect_journal",
    ),
    Option(
        "effects.outbox", _M,
        B("Run recorded actions after commit", "تنفيذ الإجراءات المسجّلة بعد الحفظ"),
        "py:kazsocial.modules.effects.services.service:EffectService.dispatch_pending",
    ),
    Option(
        "effects.perform", _M, B("One door for every outward action", "باب واحد لكل إجراء خارجي"),
        "py:kazsocial.modules.effects.services.service:EffectService.perform",
        status=Status.WIRED,
        requires=("effects.journal.postgres",),
        notes="Asks the governor's KillSwitchPort.engaged_for before acting, then journals the action.",
    ),
    Option(
        "effects.reconcile", _M, B("Reconcile unknown outcomes", "حسم النتائج غير المعروفة"),
        "py:kazsocial.modules.effects.services.service:EffectService.reconcile_unknown",
        status=Status.WIRED,
        notes="Checks the other side; never retries blindly.",
    ),
    Option(
        "effects.resolve_by_person", _M,
        B("A person decides an unknown outcome", "شخص يحسم نتيجة غير معروفة"),
        "py:kazsocial.modules.effects.services.service:EffectService.resolve_by_person",
        status=Status.WIRED,
    ),
)
