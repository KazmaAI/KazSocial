"""Values the module check inserts instead of its synthetic ones.

``bucket`` is a closed set, so the check's text stand-in ("check") is not a
row it can insert. This is a value, not a limit: nothing here is read at run
time. The check's stand-in database answers a statement on a table with its
row here.
"""

from __future__ import annotations

ROWS = {
    "bluesky_rate_counts": {"bucket": "points_hour", "used": 1, "limit_now": 5000},
}
