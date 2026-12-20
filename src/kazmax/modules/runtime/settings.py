"""Settings the runtime declares.

``runtime.worker.idle_s`` is the longest the worker sleeps without looking at
storage again. Work stored by another process wakes nobody here, so the sleep
is bounded: at least one second, at most five minutes.

``runtime.worker.units`` is how many organisations' units run together. Never
more than the database pool can serve; the composition lowers it to that.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the bounds on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    minimum: float | None = None
    maximum: float | None = None


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "runtime.worker.idle_s",
        Bilingual("Worker idle check", "فحص العامل عند الخمول"),
        "The longest the worker sleeps without looking at storage again. "
        "Work stored by another process is served within it.",
        minimum=1,
        maximum=300,
    ),
    Setting(
        "runtime.worker.units",
        Bilingual("Worker units at once", "وحدات العامل في آن"),
        "How many organisations' units run together. One organisation runs "
        "one unit at a time. The database pool is the upper bound.",
        minimum=1,
        maximum=32,
    ),
)

IDLE_SETTING = "runtime.worker.idle_s"
IDLE_MIN_S = 1.0
IDLE_MAX_S = 300.0
IDLE_DEFAULT_S = 30.0

UNITS_SETTING = "runtime.worker.units"
UNITS_MIN = 1
UNITS_MAX = 32
UNITS_DEFAULT = 4


def idle_seconds(value: object = None) -> float:
    """The idle wait, kept between the declared minimum and maximum."""
    try:
        seconds = IDLE_DEFAULT_S if value is None else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        seconds = IDLE_DEFAULT_S
    return min(max(seconds, IDLE_MIN_S), IDLE_MAX_S)


def units_at_once(value: object = None) -> int:
    """The unit bound, kept between the declared minimum and maximum."""
    try:
        units = UNITS_DEFAULT if value is None else int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        units = UNITS_DEFAULT
    return min(max(units, UNITS_MIN), UNITS_MAX)
