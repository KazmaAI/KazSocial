"""Settings the runtime declares.

``runtime.worker.idle_s`` is the longest the worker sleeps without looking at
storage again. Work stored by another process wakes nobody here, so the sleep
is bounded: at least one second, at most five minutes.

``runtime.worker.units`` is how many organisations' units run together. Never
more than the database pool can serve; the composition lowers it to that.

``runtime.worker.maintenance_s`` is how often each organisation's housekeeping
runs (clearing expired private text). A failure is retried on its own
increasing wait and never holds back the organisation's work.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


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
    Setting(
        "runtime.worker.maintenance_s",
        Bilingual("Worker housekeeping interval", "فترة صيانة العامل"),
        "How often each organisation's housekeeping runs (clearing expired "
        "private text). A failure is retried on its own increasing wait and "
        "never holds back the organisation's work.",
        minimum=1,
        maximum=3600,
    ),
    Setting(
        "runtime.poll.interval_s",
        Bilingual("Polling interval", "فترة الاستطلاع"),
        "How often each connected account of a polled network is read for new "
        "messages. A network that declares a longer interval gets that one.",
        minimum=10,
        maximum=3600,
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

MAINTENANCE_SETTING = "runtime.worker.maintenance_s"
MAINTENANCE_MIN_S = 1.0
MAINTENANCE_MAX_S = 3600.0
MAINTENANCE_DEFAULT_S = 60.0


POLL_SETTING = "runtime.poll.interval_s"
POLL_MIN_S = 10.0
POLL_MAX_S = 3600.0
POLL_DEFAULT_S = 60.0


def poll_seconds(value: object = None) -> float:
    """The polling interval, kept between the declared minimum and maximum."""
    try:
        seconds = POLL_DEFAULT_S if value is None else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return POLL_DEFAULT_S
    if seconds != seconds:
        return POLL_DEFAULT_S
    return max(POLL_MIN_S, min(seconds, POLL_MAX_S))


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


def maintenance_seconds(value: object = None) -> float:
    """The housekeeping interval, kept between the declared minimum and maximum."""
    try:
        seconds = (
            MAINTENANCE_DEFAULT_S if value is None else float(value)  # type: ignore[arg-type]
        )
    except (TypeError, ValueError):
        seconds = MAINTENANCE_DEFAULT_S
    return min(max(seconds, MAINTENANCE_MIN_S), MAINTENANCE_MAX_S)
