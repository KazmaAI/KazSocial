"""Settings this network owns. A profile may set a lower maximum. Not a higher one.

The maxima are the numbers on the rate limits page, read 17 December 2026.
https://bsky.network/docs/rate-limits
"""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the floor on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""


_FLOOR = "bluesky.floor.no_rate_abuse"
_PAGE = "Rate limits page, read 17 December 2026. https://bsky.network/docs/rate-limits"

SETTINGS = (
    Setting(
        "bluesky.write.points_per_hour",
        Bilingual("Write points per hour", "نقاط الكتابة في الساعة"),
        _PAGE + " 5,000 points per hour. CREATE is 3, UPDATE is 2, DELETE is 1.",
        maximum=5000,
        minimum=1,
        floor=_FLOOR,
    ),
    Setting(
        "bluesky.write.points_per_day",
        Bilingual("Write points per day", "نقاط الكتابة في اليوم"),
        _PAGE + " 35,000 points per day.",
        maximum=35000,
        minimum=1,
        floor=_FLOOR,
    ),
    Setting(
        "bluesky.http.requests_per_5_min",
        Bilingual("HTTP requests per five minutes", "طلبات HTTP في خمس دقائق"),
        _PAGE + " 3,000 requests per 5 minutes, per IP, for hosted-account calls.",
        maximum=3000,
        minimum=1,
        floor=_FLOOR,
    ),
    Setting(
        "bluesky.session.creates_per_5_min",
        Bilingual("Session creates per five minutes", "إنشاء الجلسات في خمس دقائق"),
        _PAGE + " com.atproto.server.createSession: 30 per 5 minutes, per account.",
        maximum=30,
        minimum=1,
        floor=_FLOOR,
    ),
    Setting(
        "bluesky.session.creates_per_day",
        Bilingual("Session creates per day", "إنشاء الجلسات في اليوم"),
        _PAGE + " com.atproto.server.createSession: 300 per day, per account.",
        maximum=300,
        minimum=1,
        floor=_FLOOR,
    ),
    Setting(
        "bluesky.blob.max_bytes",
        Bilingual("Maximum blob bytes", "الحد الأقصى لبايتات الملف"),
        _PAGE + " A blob upload is at most 52,428,800 bytes.",
        maximum=52428800,
        minimum=1,
        floor=_FLOOR,
    ),
)
