"""Outside approval systems an organisation already uses."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.modules.governor.ports import ApprovalBridgePort, ApprovalRequest, BridgeTicket, DecisionKind
from kazsocial.kernel.base import Adapter


class ServiceNowBridge(Adapter, ApprovalBridgePort):
    """ServiceNow approvals, through the Table API (sysapproval_approver) and outbound REST callbacks.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "approvals.bridge.servicenow"

    async def submit(self, ctx: Context, request: ApprovalRequest, text: str) -> BridgeTicket:
        self._not_wired()

    async def fetch_decision(self, ctx: Context, ticket: BridgeTicket) -> DecisionKind | None:
        self._not_wired()

    async def cancel(self, ctx: Context, ticket: BridgeTicket, reason: str) -> None:
        self._not_wired()

    async def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[str, DecisionKind] | None:
        self._not_wired()

    async def verify_callback(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        self._not_wired()


class JiraServiceBridge(Adapter, ApprovalBridgePort):
    """Jira Service Management approvals, through the Jira Service Management REST API and webhooks.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "approvals.bridge.jira"

    async def submit(self, ctx: Context, request: ApprovalRequest, text: str) -> BridgeTicket:
        self._not_wired()

    async def fetch_decision(self, ctx: Context, ticket: BridgeTicket) -> DecisionKind | None:
        self._not_wired()

    async def cancel(self, ctx: Context, ticket: BridgeTicket, reason: str) -> None:
        self._not_wired()

    async def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[str, DecisionKind] | None:
        self._not_wired()

    async def verify_callback(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        self._not_wired()


class PowerAutomateBridge(Adapter, ApprovalBridgePort):
    """Microsoft Power Automate approvals, started by an HTTP-triggered flow that calls back when decided.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "approvals.bridge.power_automate"

    async def submit(self, ctx: Context, request: ApprovalRequest, text: str) -> BridgeTicket:
        self._not_wired()

    async def fetch_decision(self, ctx: Context, ticket: BridgeTicket) -> DecisionKind | None:
        self._not_wired()

    async def cancel(self, ctx: Context, ticket: BridgeTicket, reason: str) -> None:
        self._not_wired()

    async def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[str, DecisionKind] | None:
        self._not_wired()

    async def verify_callback(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        self._not_wired()


class WebhookBridge(Adapter, ApprovalBridgePort):
    """Any approval or correspondence system, through a signed webhook out and a signed callback in.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "approvals.bridge.webhook"

    async def submit(self, ctx: Context, request: ApprovalRequest, text: str) -> BridgeTicket:
        self._not_wired()

    async def fetch_decision(self, ctx: Context, ticket: BridgeTicket) -> DecisionKind | None:
        self._not_wired()

    async def cancel(self, ctx: Context, ticket: BridgeTicket, reason: str) -> None:
        self._not_wired()

    async def parse_callback(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[str, DecisionKind] | None:
        self._not_wired()

    async def verify_callback(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        self._not_wired()
