"""Customer-service ticketing systems.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tools.ports import (
    Ticket,
    TicketDraft,
    TicketEvent,
    TicketStatus,
    TicketingPort,
    ToolCall,
    ToolPort,
    ToolResult,
    ToolSpec,
)


class ZendeskTicketing(Adapter, ToolPort, TicketingPort):
    """Tickets: Zendesk. Stub: every method raises NotWired.

    The Zendesk Support API (tickets, comments, webhooks). Tier: gated.
    """

    option_id = "tool.ticketing.zendesk"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def create_ticket(self, ctx: Context, draft: TicketDraft, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def get_ticket(self, ctx: Context, external_id: str) -> Ticket:
        self._not_wired()

    async def find_tickets(
        self, ctx: Context, requester_external_user_id: str, status: TicketStatus | None
    ) -> tuple[Ticket, ...]:
        self._not_wired()

    async def add_comment(
        self, ctx: Context, external_id: str, text: str, public: bool, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def update_status(
        self, ctx: Context, external_id: str, status: TicketStatus, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def parse_ticket_webhook(self, headers: Mapping[str, str], body: bytes) -> TicketEvent:
        self._not_wired()


class FreshdeskTicketing(Adapter, ToolPort, TicketingPort):
    """Tickets: Freshdesk. Stub: every method raises NotWired.

    The Freshdesk API v2. Tier: gated.
    """

    option_id = "tool.ticketing.freshdesk"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def create_ticket(self, ctx: Context, draft: TicketDraft, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def get_ticket(self, ctx: Context, external_id: str) -> Ticket:
        self._not_wired()

    async def find_tickets(
        self, ctx: Context, requester_external_user_id: str, status: TicketStatus | None
    ) -> tuple[Ticket, ...]:
        self._not_wired()

    async def add_comment(
        self, ctx: Context, external_id: str, text: str, public: bool, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def update_status(
        self, ctx: Context, external_id: str, status: TicketStatus, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def parse_ticket_webhook(self, headers: Mapping[str, str], body: bytes) -> TicketEvent:
        self._not_wired()


class ServiceNowTicketing(Adapter, ToolPort, TicketingPort):
    """Tickets: ServiceNow. Stub: every method raises NotWired.

    The ServiceNow Table API (incident or Customer Service Management case). Tier: gated.
    """

    option_id = "tool.ticketing.servicenow"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def create_ticket(self, ctx: Context, draft: TicketDraft, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def get_ticket(self, ctx: Context, external_id: str) -> Ticket:
        self._not_wired()

    async def find_tickets(
        self, ctx: Context, requester_external_user_id: str, status: TicketStatus | None
    ) -> tuple[Ticket, ...]:
        self._not_wired()

    async def add_comment(
        self, ctx: Context, external_id: str, text: str, public: bool, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def update_status(
        self, ctx: Context, external_id: str, status: TicketStatus, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def parse_ticket_webhook(self, headers: Mapping[str, str], body: bytes) -> TicketEvent:
        self._not_wired()


class JiraServiceManagementTicketing(Adapter, ToolPort, TicketingPort):
    """Tickets: Jira Service Management. Stub: every method raises NotWired.

    The Jira Service Management REST API (customer requests). Tier: gated.
    """

    option_id = "tool.ticketing.jira_service_management"

    async def describe(self, ctx: Context) -> ToolSpec:
        self._not_wired()

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        self._not_wired()

    async def create_ticket(self, ctx: Context, draft: TicketDraft, idempotency_key: str) -> EffectResult:
        self._not_wired()

    async def get_ticket(self, ctx: Context, external_id: str) -> Ticket:
        self._not_wired()

    async def find_tickets(
        self, ctx: Context, requester_external_user_id: str, status: TicketStatus | None
    ) -> tuple[Ticket, ...]:
        self._not_wired()

    async def add_comment(
        self, ctx: Context, external_id: str, text: str, public: bool, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def update_status(
        self, ctx: Context, external_id: str, status: TicketStatus, idempotency_key: str
    ) -> EffectResult:
        self._not_wired()

    async def parse_ticket_webhook(self, headers: Mapping[str, str], body: bytes) -> TicketEvent:
        self._not_wired()
