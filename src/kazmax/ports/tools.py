"""Tools: what the agent may call, each with a tier, and the providers behind them.

Every tool is an adapter that implements :class:`ToolPort`. A family with
several providers (web search, translation, image description, ticketing,
CRM) also implements the family's port, so a service can use the provider
directly. MCP servers are reached through :class:`McpClientPort`, and each
of their tools is registered like a built-in one.

Which tools a tenant may use, and when a person must approve a call, is
decided in one place, the tool registry (``kazmax.services.agent.tools``):

* a tool with no policy is denied (default deny);
* a ``safe`` tool runs;
* a ``gated`` tool asks a person unless a policy allows it;
* a ``danger`` tool asks a person every time, on every path.

What a tool returns is outside text: it reaches a model inside the data
fence. A tool that acts outside KazmaX (a ticket, a CRM record) goes through
the effect journal and returns an :class:`~kazmax.kernel.effects.EffectResult`;
an unknown outcome is never retried blindly.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any, Final, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.effects import EffectResult
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.ids import WorkspaceId
from kazmax.kernel.base import Port, tenantless
from kazmax.modules.models.ports import MediaRef, ProviderHealth
from kazmax.modules.jobs.ports import CalendarDate, CalendarSystem
from kazmax.modules.security.ports import SecretRef
from kazmax.ports.x import XAccountId

ToolCallId = NewType("ToolCallId", UUID)
McpServerId = NewType("McpServerId", UUID)


class ToolTier(StrEnum):
    SAFE = "safe"
    GATED = "gated"
    DANGER = "danger"


class ToolDecision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class ToolEffect(StrEnum):
    READ_ONLY = "read_only"
    WRITES_INSIDE = "writes_inside"
    ACTS_OUTSIDE = "acts_outside"  # through the effect journal


class SearchFreshness(StrEnum):
    ANY = "any"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class TicketStatus(StrEnum):
    NEW = "new"
    OPEN = "open"
    PENDING = "pending"
    ON_HOLD = "on_hold"
    SOLVED = "solved"
    CLOSED = "closed"


class TicketPriority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class McpTransport(StrEnum):
    STREAMABLE_HTTP = "streamable_http"
    SSE = "sse"  # the older HTTP transport
    STDIO = "stdio"  # a local process, in the sandbox


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ToolSpec:
    """A tool as KazmaX registers it."""

    name: str
    title: Bilingual
    description: str
    parameters: Mapping[str, object]  # JSON Schema
    tier: ToolTier
    effect: ToolEffect
    option_id: str
    timeout_s: float = 30.0
    #: The result is outside text and is fenced before a model reads it.
    returns_outside_text: bool = True


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: ToolCallId
    name: str
    arguments: Mapping[str, object]
    run_id: UUID | None = None
    idempotency_key: str | None = None


@dataclass(frozen=True, slots=True)
class ToolResult:
    call_id: ToolCallId
    ok: bool
    #: Outside text for the model, fenced by the agent before it is read.
    content: str = ""
    data: Mapping[str, object] | None = None
    #: True when the tool refused before doing anything.
    refused: bool = False
    refusal_reason: str = ""
    effect: EffectResult | None = None
    source_urls: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    """Whether a tool may run for a tenant, a workspace or one X account (``tool_policies``)."""

    tool_name: str
    tier: ToolTier
    decision: ToolDecision
    workspace_id: WorkspaceId | None = None
    x_account_id: XAccountId | None = None
    max_calls_per_run: int | None = None
    approver_role: str | None = None


@dataclass(frozen=True, slots=True)
class McpServerConfig:
    id: McpServerId
    name: str
    transport: McpTransport
    url: str | None = None
    command: tuple[str, ...] = ()  # stdio only
    #: A reference into the vault, never the credential itself.
    secret_ref: SecretRef | None = None
    allowed_tools: tuple[str, ...] = ()  # empty: none until a policy allows them
    default_tier: ToolTier = ToolTier.GATED


@dataclass(frozen=True, slots=True)
class McpTool:
    name: str
    description: str
    input_schema: Mapping[str, object]
    read_only_hint: bool = False
    destructive_hint: bool = True


@dataclass(frozen=True, slots=True)
class McpResource:
    uri: str
    name: str
    mime_type: str | None = None


@dataclass(frozen=True, slots=True)
class McpPrompt:
    name: str
    description: str
    arguments: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WebSearchQuery:
    text: str
    language: str | None = None
    region: str | None = None
    freshness: SearchFreshness = SearchFreshness.ANY
    limit: int = 10
    safe_search: bool = True
    sites: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WebHit:
    url: str
    title: str
    snippet: str
    source: str
    published_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FetchedPage:
    url: str
    final_url: str
    status: int
    mime_type: str
    title: str
    text: str
    fetched_at: datetime
    language: str | None = None
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class TranslationRequest:
    text: str
    target: str  # BCP 47
    source: str | None = None
    formal: bool = True
    glossary_id: str | None = None


@dataclass(frozen=True, slots=True)
class Translation:
    text: str
    source_language: str
    target_language: str
    provider: str


@dataclass(frozen=True, slots=True)
class ImageDescription:
    text: str
    language: str
    text_in_image: str = ""
    labels: tuple[str, ...] = ()
    unsafe: bool = False


@dataclass(frozen=True, slots=True)
class TicketDraft:
    subject: str
    description: str
    priority: TicketPriority = TicketPriority.NORMAL
    requester_x_user_id: str | None = None
    requester_handle: str | None = None
    tags: tuple[str, ...] = ()
    fields: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Ticket:
    external_id: str
    subject: str
    status: TicketStatus
    priority: TicketPriority
    url: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class TicketEvent:
    """A change a ticketing system reports through its webhook."""

    external_id: str
    status: TicketStatus | None
    public_comment: str | None
    at: datetime


@dataclass(frozen=True, slots=True)
class CrmContact:
    external_id: str
    name: str
    x_user_id: str | None = None
    company: str | None = None
    owner: str | None = None
    url: str | None = None
    segment: str | None = None


@dataclass(frozen=True, slots=True)
class CrmInteraction:
    kind: str  # reply, dm, mention, escalation
    summary: str
    at: datetime
    x_post_id: str | None = None


# -- ports ------------------------------------------------------------------

class ToolPort(Port):
    """One tool the agent can call."""

    @abstractmethod
    async def describe(self, ctx: Context) -> ToolSpec:
        """The tool as the tenant sees it: name, schema, tier and effect."""

    @abstractmethod
    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        """Run the tool once. The registry has already decided it may run."""


class ToolPolicyStorePort(Port):
    """Tool policies and MCP server connections (``tool_policies``)."""

    @abstractmethod
    async def tool_policies(self, ctx: Context, workspace_id: WorkspaceId | None) -> tuple[ToolPolicy, ...]:
        """Every policy of the tenant, or of one workspace."""

    @abstractmethod
    async def save_tool_policy(self, ctx: Context, policy: ToolPolicy) -> None:
        """Add or change a policy."""

    @abstractmethod
    async def remove_tool_policy(
        self, ctx: Context, tool_name: str, workspace_id: WorkspaceId | None
    ) -> None:
        """Remove a policy: the tool is denied again."""

    @abstractmethod
    async def mcp_servers(self, ctx: Context) -> tuple[McpServerConfig, ...]:
        """The MCP servers the tenant connected."""

    @abstractmethod
    async def save_mcp_server(self, ctx: Context, server: McpServerConfig) -> McpServerId:
        """Add or change an MCP server connection."""

    @abstractmethod
    async def remove_mcp_server(self, ctx: Context, server_id: McpServerId) -> None:
        """Remove an MCP server and its tools."""


class McpClientPort(Port):
    """A Model Context Protocol client: any MCP server's tools, resources and prompts."""

    @abstractmethod
    async def list_mcp_tools(self, ctx: Context, server: McpServerConfig) -> tuple[McpTool, ...]:
        """The server's tools."""

    @abstractmethod
    async def call_mcp_tool(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        """Call one tool of the server."""

    @abstractmethod
    async def list_mcp_resources(self, ctx: Context, server: McpServerConfig) -> tuple[McpResource, ...]:
        """The server's resources."""

    @abstractmethod
    async def read_mcp_resource(self, ctx: Context, server: McpServerConfig, uri: str) -> str:
        """One resource's text (outside text)."""

    @abstractmethod
    async def list_mcp_prompts(self, ctx: Context, server: McpServerConfig) -> tuple[McpPrompt, ...]:
        """The server's prompts."""

    @abstractmethod
    async def get_mcp_prompt(
        self, ctx: Context, server: McpServerConfig, name: str, arguments: Mapping[str, str]
    ) -> str:
        """One prompt, filled in (outside text)."""

    @abstractmethod
    async def ping_mcp(self, ctx: Context, server: McpServerConfig) -> ProviderHealth:
        """Whether the server answers."""


class WebSearchPort(Port):
    """A web search engine."""

    @abstractmethod
    async def search_web(self, ctx: Context, query: WebSearchQuery) -> tuple[WebHit, ...]:
        """Results for *query*."""


class UrlReaderPort(Port):
    """Reading one web page, only through a fetch pinned to a checked address (no SSRF)."""

    @abstractmethod
    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        """The page's main text."""


class TranslationPort(Port):
    """Machine translation."""

    @abstractmethod
    async def translate(self, ctx: Context, request: TranslationRequest) -> Translation:
        """*request*'s text in the target language."""

    @abstractmethod
    async def supported_languages(self, ctx: Context) -> tuple[str, ...]:
        """The languages it translates between."""


class HijriCalendarPort(Port):
    """Hijri and Gregorian dates, in the calendar systems of ``kazmax.modules.jobs.ports``."""

    @abstractmethod
    async def to_hijri(self, ctx: Context, day: date, system: CalendarSystem) -> CalendarDate:
        """The Hijri date of *day*."""

    @abstractmethod
    async def to_gregorian(self, ctx: Context, day: CalendarDate) -> date:
        """The Gregorian date of a Hijri date."""

    @abstractmethod
    async def month_length(self, ctx: Context, year: int, month: int, system: CalendarSystem) -> int:
        """How many days a Hijri month has."""


class ImageDescriptionPort(Port):
    """Describing a picture in words, and reading the text in it."""

    @abstractmethod
    async def describe_image(self, ctx: Context, image: MediaRef, language: str) -> ImageDescription:
        """A description in *language*."""


class TicketingPort(Port):
    """A customer-service ticketing system."""

    @abstractmethod
    async def create_ticket(self, ctx: Context, draft: TicketDraft, idempotency_key: str) -> EffectResult:
        """Open a ticket; ``external_id`` is the ticket's id."""

    @abstractmethod
    async def get_ticket(self, ctx: Context, external_id: str) -> Ticket:
        """One ticket."""

    @abstractmethod
    async def find_tickets(
        self, ctx: Context, requester_x_user_id: str, status: TicketStatus | None
    ) -> tuple[Ticket, ...]:
        """The tickets a person on X has."""

    @abstractmethod
    async def add_comment(
        self, ctx: Context, external_id: str, text: str, public: bool, idempotency_key: str
    ) -> EffectResult:
        """Add a comment to a ticket."""

    @abstractmethod
    async def update_status(
        self, ctx: Context, external_id: str, status: TicketStatus, idempotency_key: str
    ) -> EffectResult:
        """Change a ticket's status."""

    @tenantless
    @abstractmethod
    async def parse_ticket_webhook(self, headers: Mapping[str, str], body: bytes) -> TicketEvent:
        """Read a webhook the ticketing system sent, before the tenant is known."""


class CrmPort(Port):
    """A customer relationship management system."""

    @abstractmethod
    async def find_contact(self, ctx: Context, x_user_id: str, handle: str | None) -> CrmContact | None:
        """The contact that matches a person on X, by X user id first."""

    @abstractmethod
    async def get_contact(self, ctx: Context, external_id: str) -> CrmContact:
        """One contact."""

    @abstractmethod
    async def create_contact(self, ctx: Context, contact: CrmContact, idempotency_key: str) -> EffectResult:
        """Create a contact."""

    @abstractmethod
    async def log_interaction(
        self, ctx: Context, external_id: str, interaction: CrmInteraction, idempotency_key: str
    ) -> EffectResult:
        """Record an interaction on X against a contact."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    ToolTier: {
        ToolTier.SAFE: B("Safe", "آمنة"),
        ToolTier.GATED: B("Needs approval", "تحتاج إلى موافقة"),
        ToolTier.DANGER: B("Dangerous: approval every time", "خطرة: موافقة في كل مرة"),
    },
    ToolDecision: {
        ToolDecision.ALLOW: B("Allow", "سماح"),
        ToolDecision.ASK: B("Ask a person", "سؤال شخص"),
        ToolDecision.DENY: B("Deny", "رفض"),
    },
    ToolEffect: {
        ToolEffect.READ_ONLY: B("Reads only", "قراءة فقط"),
        ToolEffect.WRITES_INSIDE: B("Changes data inside KazmaX", "يغيّر بيانات داخل KazmaX"),
        ToolEffect.ACTS_OUTSIDE: B("Acts outside KazmaX", "يتصرّف خارج KazmaX"),
    },
    SearchFreshness: {
        SearchFreshness.ANY: B("Any time", "أي وقت"),
        SearchFreshness.DAY: B("Past day", "آخر يوم"),
        SearchFreshness.WEEK: B("Past week", "آخر أسبوع"),
        SearchFreshness.MONTH: B("Past month", "آخر شهر"),
        SearchFreshness.YEAR: B("Past year", "آخر سنة"),
    },
    TicketStatus: {
        TicketStatus.NEW: B("New", "جديدة"),
        TicketStatus.OPEN: B("Open", "مفتوحة"),
        TicketStatus.PENDING: B("Waiting for the customer", "بانتظار العميل"),
        TicketStatus.ON_HOLD: B("On hold", "معلّقة"),
        TicketStatus.SOLVED: B("Solved", "محلولة"),
        TicketStatus.CLOSED: B("Closed", "مغلقة"),
    },
    TicketPriority: {
        TicketPriority.LOW: B("Low", "منخفضة"),
        TicketPriority.NORMAL: B("Normal", "عادية"),
        TicketPriority.HIGH: B("High", "مرتفعة"),
        TicketPriority.URGENT: B("Urgent", "عاجلة"),
    },
    McpTransport: {
        McpTransport.STREAMABLE_HTTP: B("Streamable HTTP", "HTTP متدفق"),
        McpTransport.SSE: B("Server-sent events (older)", "أحداث مرسلة من الخادم (قديم)"),
        McpTransport.STDIO: B("Local process", "عملية محلية"),
    },
}
