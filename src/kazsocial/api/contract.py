"""What a route is, and the rules every route follows.

* **Versioning.** Every path starts with ``/v1``. A breaking change is a new
  major version beside the old one; a route on its way out says so in the
  ``Deprecation`` (RFC 9745) and ``Sunset`` (RFC 8594) headers.
* **Pagination.** Lists take ``cursor`` and ``limit`` and return
  ``next_cursor``; cursors are opaque and never offsets.
* **Idempotency.** Every ``POST`` that changes something takes an
  ``Idempotency-Key``; a repeat returns the first answer (the effects
  area's ``idempotency_keys``).
* **Rate limits.** Per credential and per route class, announced in the
  ``RateLimit-Policy`` and ``RateLimit`` headers.
* **Scopes.** An API key or OAuth token carries scopes, which are permission
  ids or ``<subject>.*`` wildcards; a call needs both the scope and the
  permission.
* **Errors.** ``application/problem+json`` (RFC 9457) with the stable
  ``KazSocialError.code`` and a safe message in the caller's language, never an
  exception's text.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Bilingual

API_VERSION = "v1"
BASE_PATH = "/v1"
PROBLEM_JSON = "application/problem+json"
IDEMPOTENCY_HEADER = "Idempotency-Key"
REQUEST_ID_HEADER = "X-Request-Id"
RATE_LIMIT_HEADERS: tuple[str, ...] = ("RateLimit-Policy", "RateLimit", "Retry-After")
DEPRECATION_HEADERS: tuple[str, ...] = ("Deprecation", "Sunset", "Link")
LOCALE_HEADERS: tuple[str, ...] = ("Accept-Language", "Content-Language")
CONCURRENCY_HEADERS: tuple[str, ...] = ("ETag", "If-Match", "If-None-Match")
#: Outgoing webhooks follow the Standard Webhooks specification.
WEBHOOK_HEADERS: tuple[str, ...] = ("webhook-id", "webhook-timestamp", "webhook-signature")


class HttpMethod(StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


class RouteAuth(StrEnum):
    """Who may call a route, before its permission is checked."""

    MEMBER = "member"  # a member's session, a key or an OAuth token; the route's permission applies
    USER = "user"  # a signed-in person not yet acting in an organisation (accept an invitation, consent)
    PUBLIC = "public"  # no credential: sign-in steps, health, metadata
    WEBHOOK = "webhook"  # an outside service's signed webhook, verified by its adapter
    SCIM = "scim"  # a SCIM bearer token
    OAUTH_CLIENT = "oauth_client"  # client authentication at the token endpoints


class RateClass(StrEnum):
    """The bucket a route draws its rate limit from."""

    READ = "read"
    WRITE = "write"
    AUTH = "auth"  # sign-in steps: strict, per address and per network
    BULK = "bulk"
    WEBHOOK = "webhook"
    STREAM = "stream"


class BulkFormat(StrEnum):
    CSV = "csv"
    JSONL = "jsonl"
    XLSX = "xlsx"


@dataclass(frozen=True, slots=True)
class Route:
    """One route of the REST API."""

    method: HttpMethod
    path: str
    #: The permission the caller needs; ``None`` only when *auth* is not ``MEMBER``.
    permission: str | None
    #: The option this route belongs to (its group's ``api.v1.<group>``).
    option_id: str
    summary: Bilingual
    auth: RouteAuth = RouteAuth.MEMBER
    table: str | None = None
    paginated: bool = False
    rate: RateClass = RateClass.READ
    operation_id: str = ""

    @property
    def needs_idempotency_key(self) -> bool:
        """Whether the route takes an ``Idempotency-Key`` (every changing ``POST``)."""
        return self.method is HttpMethod.POST and self.auth is RouteAuth.MEMBER


@dataclass(frozen=True, slots=True)
class ListQuery:
    """What a list route accepts."""

    cursor: str | None = None
    limit: int = 50
    sort: str | None = None
    filters: Mapping[str, str] = field(default_factory=dict)
    fields: tuple[str, ...] = ()
    q: str | None = None  # free text, folded before matching


@dataclass(frozen=True, slots=True)
class Problem:
    """An error answer (RFC 9457)."""

    code: str  # KazSocialError.code
    title: str  # safe, in the caller's language
    status: int
    request_id: str
    detail: str = ""
    errors: tuple[Mapping[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class Operation:
    """A long-running request (an export, an import, a compliance job): 202 Accepted, then polled."""

    id: str
    status: str
    progress: float = 0.0
    result_ref: str | None = None
    problem: Problem | None = None


@dataclass(frozen=True, slots=True)
class SdkTarget:
    """A client library generated from the OpenAPI document."""

    language: str
    package: str
    generator: str
    title: Bilingual


class Sdks:
    """The client libraries, each one option."""

    python = SdkTarget(
        "python", "kazsocial-client", "openapi-python-client",
            Bilingual("Python SDK", "حزمة تطوير بلغة بايثون")
    )
    typescript = SdkTarget(
        "typescript",
        "@kazsocial/client",
        "openapi-typescript",
        Bilingual("TypeScript SDK", "حزمة تطوير بلغة تايب سكريبت"),
    )
    go = SdkTarget(
        "go", "github.com/kazsocial/kazsocial-go", "oapi-codegen", Bilingual("Go SDK", "حزمة تطوير بلغة Go")
    )
    java = SdkTarget(
        "java", "ai.kazsocial:kazsocial-client", "openapi-generator",
            Bilingual("Java SDK", "حزمة تطوير بلغة جافا")
    )
    dotnet = SdkTarget("csharp", "KazSocial.Client", "NSwag",
        Bilingual(".NET SDK", "حزمة تطوير لمنصّة ‎.NET"))


def scope_allows(scopes: frozenset[str], permission: str) -> bool:
    """Whether *scopes* cover *permission*: exactly, by ``<subject>.*``, or by ``*``."""
    if "*" in scopes or permission in scopes:
        return True
    subject = permission.split(".", 1)[0]
    return f"{subject}.*" in scopes


def encode_cursor(position: Mapping[str, object]) -> str:
    """An opaque, signed cursor for a position in a list."""
    not_wired("api.pagination")


def decode_cursor(cursor: str) -> Mapping[str, object]:
    """The position a cursor stands for; a tampered cursor is refused."""
    not_wired("api.pagination")


def idempotency_key(headers: Mapping[str, str]) -> str | None:
    """The request's idempotency key, checked for shape."""
    not_wired("api.idempotency")


def etag_for(version: str) -> str:
    """The ETag of a resource version, for ``If-Match`` on changes (two people editing one draft)."""
    not_wired("api.concurrency")


def cors_allowed(origin: str, allowed: tuple[str, ...]) -> bool:
    """Whether a browser origin may call the API (the organisation's own origins only)."""
    not_wired("api.cors")


def run_batch(requests: tuple[Mapping[str, object], ...]) -> tuple[Mapping[str, object], ...]:
    """Several calls in one request, each checked and answered on its own."""
    not_wired("api.batch")


def event_stream(last_event_id: str | None) -> object:
    """A Server-Sent Events stream of the organisation's events the caller may see, resumable by id."""
    not_wired("api.events_stream")


def openapi_document(routes: tuple[Route, ...]) -> Mapping[str, object]:
    """The OpenAPI 3.1 document for *routes*, with English and Arabic summaries."""
    not_wired("api.openapi")


def graphql_schema(routes: tuple[Route, ...]) -> str:
    """A GraphQL schema over the same resources and permissions."""
    not_wired("api.graphql")


def mcp_tools(routes: tuple[Route, ...]) -> tuple[Mapping[str, object], ...]:
    """KazSocial's actions as Model Context Protocol tools, for other agents, under the same permissions."""
    not_wired("api.mcp")


def a2a_agent_card() -> Mapping[str, object]:
    """The Agent2Agent protocol card describing what KazSocial's agent offers other agents."""
    not_wired("api.a2a")
