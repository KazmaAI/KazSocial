"""Options of the runtime module."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option

OPTIONS: tuple[Option, ...] = (
    Option("runtime.table.runtime_jobs", "runtime", B("Table: periodic jobs", "جدول: المهام الدورية"),
           "table:runtime_jobs", notes="The runtime_jobs table (docs/06-architecture.md)."),
)
