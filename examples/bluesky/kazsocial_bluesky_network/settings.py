"""Settings this network owns. A profile may set a lower maximum. Not a higher one.

Numbers are the ones Bluesky stated on 2026-12-17. No post-length maximum
was stated, so the sample character setting is not declared.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the floor on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""


_RATE = "bluesky.floor.rate_limits"
_SIZE = "bluesky.floor.stated_maxima"
_READ = "Read 2026-12-17."

SETTINGS = (
    Setting(
        "bluesky.write.points_per_hour",
        Bilingual("Maximum write points per hour", "الحد الأقصى لنقاط الكتابة في الساعة"),
        _READ + " https://bsky.network/docs/rate-limits/ 5000 points per hour.",
        maximum=5000,
        minimum=0,
        floor=_RATE,
    ),
    Setting(
        "bluesky.write.points_per_day",
        Bilingual("Maximum write points per day", "الحد الأقصى لنقاط الكتابة في اليوم"),
        _READ + " https://bsky.network/docs/rate-limits/ 35000 points per day.",
        maximum=35000,
        minimum=0,
        floor=_RATE,
    ),
    Setting(
        "bluesky.api.requests_per_5_min",
        Bilingual(
            "Maximum API requests per 5 minutes",
            "الحد الأقصى لطلبات الواجهة كل 5 دقائق",
        ),
        _READ + " https://bsky.network/docs/rate-limits/ 3000 per 5 minutes per IP.",
        maximum=3000,
        minimum=0,
        floor=_RATE,
    ),
    Setting(
        "bluesky.session.per_5_min",
        Bilingual(
            "Maximum sessions per 5 minutes",
            "الحد الأقصى للجلسات كل 5 دقائق",
        ),
        _READ + " https://bsky.network/docs/rate-limits/"
        " com.atproto.server.createSession: 30 per 5 minutes per account.",
        maximum=30,
        minimum=0,
        floor=_RATE,
    ),
    Setting(
        "bluesky.session.per_day",
        Bilingual("Maximum sessions per day", "الحد الأقصى للجلسات في اليوم"),
        _READ + " https://bsky.network/docs/rate-limits/"
        " com.atproto.server.createSession: 300 per day per account.",
        maximum=300,
        minimum=0,
        floor=_RATE,
    ),
    Setting(
        "bluesky.image.max_bytes",
        Bilingual("Maximum bytes in one image", "الحد الأقصى لبايتات الصورة"),
        _READ + " https://bsky.network/docs/about-bluesky-content/posts/"
        " Prose says 1000000 bytes. That page's code says 2000000, and"
        " https://bsky.network/docs/bluesky-api/creating-a-post/ says 2 megabytes."
        " The stricter number is the maximum.",
        maximum=1_000_000,
        minimum=0,
        floor=_SIZE,
    ),
    Setting(
        "bluesky.post.max_images",
        Bilingual("Maximum images in one post", "الحد الأقصى للصور في المنشور"),
        _READ + " https://bsky.network/docs/about-bluesky-content/posts/ At most 4.",
        maximum=4,
        minimum=0,
        floor=_SIZE,
    ),
    Setting(
        "bluesky.thread_gate.max_rules",
        Bilingual("Maximum thread-gate rules", "الحد الأقصى لقواعد بوابة الخيط"),
        _READ + " https://bsky.network/docs/about-bluesky-content/thread-gates/"
        " At most 5 rules.",
        maximum=5,
        minimum=0,
        floor=_SIZE,
    ),
    Setting(
        "bluesky.blob.max_bytes",
        Bilingual("Maximum bytes in one blob", "الحد الأقصى لبايتات الملف"),
        _READ + " https://bsky.network/docs/rate-limits/ 52428800 bytes.",
        maximum=52_428_800,
        minimum=0,
        floor=_SIZE,
    ),
)
