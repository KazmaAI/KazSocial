"""Values the module check inserts instead of its synthetic ones.

``bucket`` is a closed set, so the check's text stand-in ("check") is not a
row it can insert. This is a value, not a limit: nothing here is read at run
time.
"""

from __future__ import annotations

ROWS = {
    "bluesky_rate_counts": {"bucket": "points_hour"},
}
