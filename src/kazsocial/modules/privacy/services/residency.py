"""Data residency: where an organisation's data may be stored and sent.

Every outside destination (a model provider, an object store, a vector store, a SIEM, a billing
provider) is checked against the tenant's region before data goes to it.
"""

from __future__ import annotations

import logging

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired

logger = logging.getLogger(__name__)


class ResidencyService:
    """The one answer to "may this tenant's data go there?"."""

    async def region_of(self, ctx: Context) -> str:
        """The tenant's data region (``tenants.data_region``)."""
        not_wired("privacy.residency.region")

    async def check_destination(self, ctx: Context, option_id: str, region: str | None) -> None:
        """Refuse before anything is sent when *region* is outside what the tenant allows."""
        not_wired("privacy.residency.enforce")
