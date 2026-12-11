"""No inference of sensitive traits about a person (``SENSITIVE_CATEGORIES``).

The guard runs before a fact is stored; the database also refuses an inferred fact in these categories
(``memory_facts`` check constraint).
"""

from __future__ import annotations

import logging

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.modules.privacy.ports import SENSITIVE_CATEGORIES

logger = logging.getLogger(__name__)

__all__ = ["SENSITIVE_CATEGORIES", "SensitiveInferenceGuard"]


class SensitiveInferenceGuard:
    """Refuses a model's inference about health, religion, politics and the other sensitive traits."""

    async def check(self, ctx: Context, *, category: str, provenance: str) -> None:
        """Raise ``PolicyRefused`` when an inferred fact falls in a sensitive category."""
        not_wired("privacy.no_sensitive_inference")
