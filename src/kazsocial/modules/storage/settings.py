"""Settings the storage module declares.

The connection pool's bounds. Each has a minimum and a maximum, and the
Postgres adapter refuses a value outside them (``adapters/postgres.py``).
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title and its declared bounds."""

    id: str
    title: Bilingual
    notes: str = ""
    value_type: str = ""
    choices: tuple[str, ...] = ()
    maximum: int | None = None
    minimum: int | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "storage.pool.min_size",
        Bilingual("Connections kept ready", "اتصالات تبقى جاهزة"),
        "0 to 100. It cannot exceed the maximum size.",
        value_type="integer",
        minimum=0,
        maximum=100,
    ),
    Setting(
        "storage.pool.max_size",
        Bilingual("Largest connection pool", "أكبر حجم لمجمّع الاتصالات"),
        "1 to 100.",
        value_type="integer",
        minimum=1,
        maximum=100,
    ),
    Setting(
        "storage.pool.acquire_timeout_s",
        Bilingual("Wait for a free connection", "الانتظار لاتصال متاح"),
        "Seconds, 1 to 600. A longer wait ends in a clear refusal.",
        value_type="integer",
        minimum=1,
        maximum=600,
    ),
    Setting(
        "storage.pool.idle_timeout_s",
        Bilingual("Idle connection lifetime", "عمر الاتصال الخامل"),
        "Seconds, 10 to 3600. Connections above the minimum size are closed after it.",
        value_type="integer",
        minimum=10,
        maximum=3600,
    ),
    Setting(
        "storage.pool.max_lifetime_s",
        Bilingual("Longest connection lifetime", "أطول عمر للاتصال"),
        "Seconds, 60 to 86400. A connection is replaced after it.",
        value_type="integer",
        minimum=60,
        maximum=86400,
    ),
)
