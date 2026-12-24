"""Preset plans. An install edits its own catalogue (``plans``, under the platform tenant)."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.metering.ports import Limit, Metric, Period, PlanSpec

_M, _T = Period.MONTH, Period.TOTAL

#: Starting plans; prices are zero until an install sets them.
DEFAULT_PLANS: dict[str, PlanSpec] = {p.code: p for p in (
    PlanSpec("self_hosted", B("Self-hosted, no limits", "استضافة ذاتية دون حدود")),
    PlanSpec("individual", B("Individual", "فردي"), (
        Limit(Metric.CONNECTED_ACCOUNTS, _T, hard=1),
        Limit(Metric.MEMBERS, _T, hard=1),
        Limit(Metric.POSTS, _M, hard=500, soft=400),
        Limit(Metric.MODEL_OUTPUT_TOKENS, _M, hard=2_000_000, soft=1_600_000),
    )),
    PlanSpec("team", B("Team", "فريق"), (
        Limit(Metric.CONNECTED_ACCOUNTS, _T, hard=5),
        Limit(Metric.MEMBERS, _T, hard=25),
        Limit(Metric.POSTS, _M, hard=5_000, soft=4_000),
        Limit(Metric.MODEL_OUTPUT_TOKENS, _M, hard=20_000_000, soft=16_000_000),
    )),
    PlanSpec("enterprise", B("Enterprise", "مؤسسات"), (
        Limit(Metric.CONNECTED_ACCOUNTS, _T, hard=50),
        Limit(Metric.MEMBERS, _T, hard=1_000),
    )),
    PlanSpec("government", B("Government", "جهات حكومية"), features=("on_premises", "manual_invoicing")),
)}
