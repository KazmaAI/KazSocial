"""Customer relationship management systems.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import (
    CrmContact,
    CrmInteraction,
    CrmPort,
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
)


class SalesforceCrm(Adapter, ToolPort, CrmPort):
    """CRM: Salesforce. Stub: every method raises NotWired.

    The Salesforce REST API (Contact, Case, Task). Tier: gated.
    """

    option_id = "tool.crm.salesforce"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def find_contact(
        self, ctx: Context, external_user_id: str, handle: str | None,
    ) -> CrmContact | None:
        self._not_wired()

    async def get_contact(self, ctx: Context, external_id: str) -> CrmContact:
        self._not_wired()

    async def create_contact(self, ctx: Context, contact: CrmContact, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def log_interaction(
        self, ctx: Context, external_id: str, interaction: CrmInteraction, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()


class HubSpotCrm(Adapter, ToolPort, CrmPort):
    """CRM: HubSpot. Stub: every method raises NotWired.

    The HubSpot CRM API v3 (contacts, engagements). Tier: gated.
    """

    option_id = "tool.crm.hubspot"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def find_contact(
        self, ctx: Context, external_user_id: str, handle: str | None,
    ) -> CrmContact | None:
        self._not_wired()

    async def get_contact(self, ctx: Context, external_id: str) -> CrmContact:
        self._not_wired()

    async def create_contact(self, ctx: Context, contact: CrmContact, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def log_interaction(
        self, ctx: Context, external_id: str, interaction: CrmInteraction, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()


class Dynamics365Crm(Adapter, ToolPort, CrmPort):
    """CRM: Microsoft Dynamics 365. Stub: every method raises NotWired.

    The Dataverse Web API (contact, activity). Tier: gated.
    """

    option_id = "tool.crm.dynamics365"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def find_contact(
        self, ctx: Context, external_user_id: str, handle: str | None,
    ) -> CrmContact | None:
        self._not_wired()

    async def get_contact(self, ctx: Context, external_id: str) -> CrmContact:
        self._not_wired()

    async def create_contact(self, ctx: Context, contact: CrmContact, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def log_interaction(
        self, ctx: Context, external_id: str, interaction: CrmInteraction, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()


class ZohoCrm(Adapter, ToolPort, CrmPort):
    """CRM: Zoho. Stub: every method raises NotWired.

    The Zoho CRM API v7. Tier: gated.
    """

    option_id = "tool.crm.zoho"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def find_contact(
        self, ctx: Context, external_user_id: str, handle: str | None,
    ) -> CrmContact | None:
        self._not_wired()

    async def get_contact(self, ctx: Context, external_id: str) -> CrmContact:
        self._not_wired()

    async def create_contact(self, ctx: Context, contact: CrmContact, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def log_interaction(
        self, ctx: Context, external_id: str, interaction: CrmInteraction, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()
