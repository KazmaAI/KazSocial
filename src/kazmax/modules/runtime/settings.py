"""Settings the runtime declares.

``runtime.worker.idle_s`` is the longest the worker sleeps without looking at
storage again. Work stored by another process wakes nobody here, so the sleep
is bounded: at least one second, at most five minutes.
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
)

IDLE_SETTING = "runtime.worker.idle_s"
IDLE_MIN_S = 1.0
IDLE_MAX_S = 300.0
IDLE_DEFAULT_S = 30.0


def idle_seconds(value: object = None) -> float:
    """The idle wait, kept between the declared minimum and maximum."""
    try:
        seconds = IDLE_DEFAULT_S if value is None else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        seconds = IDLE_DEFAULT_S
    return min(max(seconds, IDLE_MIN_S), IDLE_MAX_S)
