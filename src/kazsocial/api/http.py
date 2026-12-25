"""The ASGI application that serves :data:`kazsocial.api.routes.ROUTES`, standard library only.

Who is calling is a session cookie or a bearer key, and the organisation comes
from that alone. A request that changes something and comes from a browser must
carry this site's ``Origin`` and, with a body, ``application/json``: another
site's form can send neither. Webhooks are verified by their adapters instead.

A log line holds the method, the route's template, the status and the request
id: never an address, a query, a header or a body.
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timezone
from enum import Enum
from urllib.parse import parse_qsl
from uuid import UUID, uuid4

from kazsocial.api import web
from kazsocial.api.contract import HttpMethod, PROBLEM_JSON, RateClass, Route, RouteAuth, scope_allows
from kazsocial.api.routes import ROUTES
from kazsocial.kernel import errors
from kazsocial.kernel.context import Actor, ActorKind, Context, bind_log
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.effects.ports import StoredResponse
from kazsocial.modules.identity.ports import Session
from kazsocial.modules.security.ports import RateRule
from kazsocial.modules.tenancy.ports import MemberStatus

logger = logging.getLogger(__name__)

COOKIE = "__Host-kazsocial_session"
BODY_LIMIT = 64 * 1024
WEBHOOK_LIMIT = 1024 * 1024

#: Calls a minute for one credential; the address alone gets twice this.
_RATES = {
    RateClass.READ: 600, RateClass.WRITE: 120, RateClass.AUTH: 30, RateClass.BULK: 10,
    RateClass.WEBHOOK: 3000, RateClass.STREAM: 10,
}
#: Seconds for a body to arrive and for a read to answer; the longest query.
BODY_SECONDS, UPLOAD_SECONDS, READ_SECONDS = 30, 300, 60
QUERY_LIMIT = 8192
_NOT_PERMITTED = "You do not have permission to do this. لا تملك صلاحية لذلك."
_SECURITY_HEADERS = (
    ("strict-transport-security", "max-age=31536000; includeSubDomains"),
    ("x-content-type-options", "nosniff"),
    ("x-frame-options", "DENY"),
    ("referrer-policy", "no-referrer"),
    ("content-security-policy", "default-src 'none'; frame-ancestors 'none'"),
    ("cache-control", "no-store"),
)
_TITLES = {
    400: ("The request is not valid.", "الطلب غير صالح."),
    401: ("Sign in first.", "سجّل الدخول أولا."),
    403: ("This is not allowed.", "هذا غير مسموح."),
    404: ("Not found.", "غير موجود."),
    408: ("The request took too long to arrive.", "تأخر وصول الطلب كثيرا."),
    405: ("That method is not served here.", "هذه الطريقة غير متاحة هنا."),
    409: ("This cannot be done now.", "لا يمكن تنفيذ ذلك الآن."),
    412: ("This changed since you read it.", "تغيّر هذا منذ قرأته."),
    413: ("The request is too large.", "الطلب كبير جدا."),
    415: ("Send JSON.", "أرسل بصيغة JSON."),
    422: ("The value is refused.", "القيمة مرفوضة."),
    429: ("Too many requests. Try again later.", "طلبات كثيرة. حاول لاحقا."),
    500: ("Something went wrong.", "حدث خطأ."),
    501: ("This is not built yet.", "هذا غير مبني بعد."),
    503: ("Not ready. Try again shortly.", "غير جاهز. حاول بعد قليل."),
    502: ("It may or may not have happened. Check before trying again.",
          "قد يكون حدث وقد لا. تحقق قبل إعادة المحاولة."),
}
_ARABIC = re.compile("[\u0600-\u06ff]")


class ApiError(Exception):
    #: An answer of this kind is given before anything is done.
    did_nothing = True

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status, self.code = status, code


@dataclass
class Response:
    status: int = 200
    body: bytes = b""
    content_type: str = "application/json"
    headers: list[tuple[str, str]] = field(default_factory=list)
    #: Holds something shown once: it is never kept for a repeat of the request.
    secret: bool = False
    #: Run after the answer has left, so the answer's time tells nothing.
    after: Callable[[], Awaitable[None]] | None = None


def plain(value: object) -> object:
    """A record as JSON values."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [plain(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value


def reply(value: object = None, status: int = 200, **more) -> Response:
    if value is None and status == 200:
        return Response(status=204, **more)
    return Response(status, json.dumps(plain(value), ensure_ascii=False).encode(), **more)


@dataclass
class Request:
    route: Route
    method: str
    path: str
    params: Mapping[str, str]
    query: Mapping[str, str]
    headers: Mapping[str, str]
    body: bytes
    ip: str
    request_id: str
    locale: Locale
    #: Set for a signed-in person (cookie) and for a key respectively.
    session: Session | None = None
    token: str = ""
    ctx: Context | None = None

    def json(self) -> dict:
        if not self.body:
            return {}
        try:
            found = json.loads(self.body)
        except (ValueError, RecursionError):
            raise ApiError(400, "bad_json") from None
        if not isinstance(found, dict):
            raise ApiError(400, "bad_json")
        return found

    def text(self, name: str, limit: int = 500, *, required: bool = True) -> str:
        value = self.json().get(name, "" if not required else None)
        if not isinstance(value, str) or len(value) > limit or (required and not value):
            raise ApiError(400, f"field.{name}")
        return value

    def texts(self, name: str, limit: int = 50) -> tuple[str, ...]:
        value = self.json().get(name)
        if not isinstance(value, list) or not 0 < len(value) <= limit or not all(
            isinstance(item, str) and 0 < len(item) <= 200 for item in value
        ):
            raise ApiError(400, f"field.{name}")
        return tuple(value)

    def id(self, name: str = "id") -> UUID:
        try:
            return UUID(self.params[name])
        except (KeyError, ValueError):
            raise ApiError(404, "not_found") from None

    def uuid_field(self, name: str, *, required: bool = True) -> UUID | None:
        value = self.json().get(name)
        if value is None and not required:
            return None
        try:
            return UUID(str(value))
        except ValueError:
            raise ApiError(400, f"field.{name}") from None

    def page(self) -> PageRequest:
        try:
            limit = int(self.query.get("limit", "50"))
        except ValueError:
            raise ApiError(400, "field.limit") from None
        return PageRequest(cursor=self.query.get("cursor") or None, limit=max(1, min(limit, 200)))


def _status_of(exc: errors.KazSocialError) -> int:
    if isinstance(exc, errors.NotWired):
        return 501
    if isinstance(exc, (errors.NotPermitted, errors.NoTenant)):
        return 403
    if isinstance(exc, errors.QuotaExceeded):
        return 429
    if isinstance(exc, errors.PolicyRefused):
        policy = exc.policy_id
        if policy.endswith("not_found"):
            return 404
        if policy.endswith("rate_limited"):
            return 429
        return 422 if "password" in policy else 409
    if isinstance(exc, (errors.DeliveryUnknown, errors.UnknownOutcome, errors.NotRecorded)):
        return 502
    if isinstance(exc, errors.DeliveryNotStarted):
        return 502
    if isinstance(exc, (errors.RefusedBeforeEffect, errors.KillSwitchEngaged)):
        return 409
    if isinstance(exc, errors.ConfigError):
        # What is not there and what may not be seen are said with the same words.
        return 404 if " is not stored." in exc.safe_message else 400
    return 500


def _in(locale: Locale, message: str) -> str:
    """The half of a two-language message the caller reads, when it has one."""
    found = _ARABIC.search(message)
    if found is None:
        return "" if locale is Locale.AR else message
    return message[found.start():] if locale is Locale.AR else message[:found.start()].strip()


def problem(status: int, code: str, locale: Locale, request_id: str, detail: str = "",
            option_id: str = "") -> Response:
    english, arabic = _TITLES.get(status, _TITLES[500])
    body = {
        "type": "about:blank", "title": arabic if locale is Locale.AR else english,
        "status": status, "code": code, "request_id": request_id,
    }
    if detail:
        body["detail"] = detail
    if option_id:
        body["option_id"] = option_id
    return Response(status, json.dumps(body, ensure_ascii=False).encode(), PROBLEM_JSON)


def session_cookie(token: str, expires_at: datetime) -> tuple[str, str]:
    age = max(0, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    return "set-cookie", f"{COOKIE}={token}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Lax"


CLEAR_COOKIE = ("set-cookie", f"{COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax")


def _pattern(path: str) -> re.Pattern:
    return re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(path)) + r"\Z")


#: What a person who has not passed the second step may still do in an organisation that
#: asks one: see who they are and set up the app. Then they sign in again with its code.
_BEFORE_SECOND_STEP = frozenset({"/v1/me", "/v1/me/totp", "/v1/me/totp/confirm"})


class Application:
    """``Application(deps, handlers)`` is the ASGI callable.

    *handlers* maps ``(method, path)`` of a route to a ``Handler``
    (kazsocial.api.handlers). A route without one answers 501 with its option id.
    """

    def __init__(self, deps, handlers: Mapping[tuple[str, str], object] | None = None) -> None:
        if handlers is None:
            from kazsocial.api.handlers import HANDLERS as handlers
        self.deps, self.handlers = deps, handlers
        # A fixed path wins over one with a parameter in the same place.
        self._routes = [
            (route, _pattern(route.path))
            for route in sorted(ROUTES, key=lambda r: (r.path.count("{"), r.path))
        ]
        self._tasks: set[asyncio.Task] = set()
        self._told_proxy = False

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                else:
                    if self._tasks:
                        await asyncio.wait(self._tasks, timeout=30)
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        if scope["type"] != "http" or await web.answer(scope, send):
            return
        request_id = uuid4().hex
        headers: dict[str, str] = {}
        for raw_name, raw_value in scope.get("headers", ()):
            name, value = raw_name.decode("latin-1").lower(), raw_value.decode("latin-1")
            joint = "; " if name == "cookie" else ", "
            headers[name] = f"{headers[name]}{joint}{value}" if name in headers else value
        arabic = headers.get("accept-language", "").strip().lower().startswith("ar")
        locale = Locale.AR if arabic else Locale.EN
        extra: list[tuple[str, str]] = []
        template = "-"
        try:
            route, params, template = self._match(scope["method"], scope["path"])
            response = await self._serve(
                route, params, scope, headers, receive, request_id, locale, extra)
        except ApiError as exc:
            response = problem(exc.status, exc.code, locale, request_id)
        except errors.KazSocialError as exc:
            said = _NOT_PERMITTED if isinstance(exc, errors.NotPermitted) else exc.safe_message
            response = problem(
                _status_of(exc), exc.code, locale, request_id,
                "" if isinstance(exc, errors.NotWired) else _in(locale, said),
                getattr(exc, "option_id", ""),
            )
        except Exception as exc:  # its words may hold anything: only the kind is logged
            logger.error("request %s failed: %s", request_id, type(exc).__name__)
            response = problem(500, "internal", locale, request_id)
        if response.after is not None:
            self._start(response.after, request_id)
        logger.info("%s %s %s %s", scope["method"], template, response.status, request_id)
        sent = [
            ("content-type", response.content_type),
            ("content-length", str(len(response.body))),
            ("x-request-id", request_id),
            ("content-language", locale.value),
            *_SECURITY_HEADERS, *extra, *response.headers,
        ]
        await send({
            "type": "http.response.start", "status": response.status,
            "headers": [(k.encode("latin-1"), v.encode("latin-1")) for k, v in sent],
        })
        await send({"type": "http.response.body", "body": response.body})

    def _start(self, work: Callable[[], Awaitable[None]], request_id: str) -> None:
        async def run() -> None:
            try:
                await work()
            except Exception as exc:
                logger.warning("work after request %s failed: %s", request_id, type(exc).__name__)

        if len(self._tasks) >= 500:
            logger.warning("work after request %s was dropped: too much is waiting", request_id)
            return
        task = asyncio.get_running_loop().create_task(run())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _match(self, method: str, path: str):
        known = False
        for route, pattern in self._routes:
            found = pattern.match(path)
            if found is None:
                continue
            if route.method.value == method:
                return route, found.groupdict(), route.path
            known = True
        raise ApiError(405 if known else 404, "method_not_allowed" if known else "not_found")

    async def _read(self, receive, headers: Mapping[str, str], limit: int, seconds: int) -> bytes:
        """A body that comes too slowly is given up."""
        try:
            return await asyncio.wait_for(self._body(receive, headers, limit), seconds)
        except TimeoutError:
            raise ApiError(408, "too_slow") from None

    async def _body(self, receive, headers: Mapping[str, str], limit: int) -> bytes:
        """Counted as it arrives: a length header is not believed."""
        parts, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                raise ApiError(400, "disconnected")
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > limit:
                raise ApiError(413, "too_large")
            parts.append(chunk)
            if not message.get("more_body"):
                return b"".join(parts)

    def _address(self, scope, headers: Mapping[str, str]) -> str:
        """The peer, or what a named proxy says of its own peer."""
        peer = (scope.get("client") or ("", 0))[0]
        proxies = self.deps.trusted_proxies
        if peer not in proxies:
            if "x-forwarded-for" in headers and not self._told_proxy:
                self._told_proxy = True
                logger.warning(
                    "A proxy not named in web.trusted_proxies is forwarding requests: all its "
                    "callers share one rate limit. وكيل غير مسمى في web.trusted_proxies: "
                    "يتشارك كل المتصلين عبره حدا واحدا.")
            return peer
        for item in reversed(headers.get("x-forwarded-for", "").split(",")):
            item = item.strip()
            if item and item not in proxies:
                return item[:64]
        return peer

    def _note_rate(self, extra, name: str, decision, window: int) -> None:
        extra[:] = [item for item in extra if not item[0].startswith("ratelimit")]
        wait = int(decision.retry_after_s) + 1 if not decision.allowed else window
        extra.append(("ratelimit-policy", f'"{name}";q={decision.limit};w={window}'))
        extra.append(("ratelimit", f'"{name}";r={decision.remaining};t={wait}'))
        if not decision.allowed:
            extra.append(("retry-after", str(wait)))
            raise ApiError(429, "rate_limited")

    async def _serve(self, route, params, scope, headers, receive, request_id, locale, extra):
        deps = self.deps
        method = scope["method"]
        webhook = route.auth is RouteAuth.WEBHOOK
        ip = self._address(scope, headers)
        if len(scope.get("query_string", b"")) > QUERY_LIMIT:
            raise ApiError(413, "too_large")
        limit = _RATES[route.rate]
        name = route.rate.value
        self._note_rate(extra, name, await deps.limiter.hit_anonymous(
            RateRule(f"api.{name}.address", limit * 2, 60), ip), 60)
        handler = self.handlers.get((method, route.path))
        # A large upload is read only once its sender is known and allowed.
        signed_in = route.auth in (RouteAuth.MEMBER, RouteAuth.USER)
        large = handler.body_limit if handler and signed_in else 0
        usual = WEBHOOK_LIMIT if webhook else BODY_LIMIT
        body = b"" if large else await self._read(receive, headers, usual, BODY_SECONDS)
        request = Request(
            route=route, method=method, path=scope["path"], params=params,
            query=dict(parse_qsl(scope.get("query_string", b"").decode("latin-1"),
                                 keep_blank_values=True)),
            headers=headers, body=body, ip=ip, request_id=request_id, locale=locale,
        )
        changes = method not in ("GET", "HEAD", "OPTIONS") and not webhook
        if changes:
            origin = headers.get("origin")
            if origin is not None and origin != deps.public_origin:
                raise ApiError(403, "csrf.origin")
            if (body or large) and headers.get("content-type", "").split(";")[0].strip().lower() != (
                    "application/json"):
                raise ApiError(415, "not_json")
        credential = ""
        if route.auth in (RouteAuth.MEMBER, RouteAuth.USER):
            credential = await self._authenticate(request, changes)
        if large:
            request.body = await self._read(receive, headers, large, UPLOAD_SECONDS)
        if handler is not None and handler.asks and request.ctx is not None:
            held = [p for p in handler.asks
                    if await self.deps.may(request.ctx, request.ctx.actor.id, p, None)]
            request.ctx = replace(request.ctx, permissions=frozenset(held))
        if handler is None:
            raise errors.NotWired(route.option_id)
        if credential and request.ctx is not None:
            self._note_rate(extra, name, await deps.limiter.hit(
                request.ctx, RateRule(f"api.{name}", limit, 60), credential), 60)

        if method == "GET":
            # Only a read is given up: a change that was cut off would be an unknown outcome.
            try:
                response = await asyncio.wait_for(self._checked(request, handler), READ_SECONDS)
            except TimeoutError:
                raise ApiError(503, "too_slow") from None
        elif route.needs_idempotency_key:
            response = await self._once(request, handler, credential)
        else:
            response = await self._checked(request, handler)
        if method == "GET" and response.status == 200 and not webhook:
            tag = dict(response.headers).get("etag")
            if tag is None:
                tag = f'"{hashlib.sha256(response.body).hexdigest()[:32]}"'
                response.headers.append(("etag", tag))
            if headers.get("if-none-match") == tag:
                return Response(304, headers=[("etag", tag)])
        return response

    async def _checked(self, request: Request, handler) -> Response:
        """``If-Match`` against the resource's own version, then the handler."""
        wanted = request.headers.get("if-match")
        if handler.seen:
            if wanted is None:
                raise ApiError(412, "version")
        elif handler.version is not None and request.method != "GET":
            if wanted is None or wanted != await handler.version(self.deps, request):
                raise ApiError(412, "version")
        elif wanted is not None:
            raise ApiError(412, "version")
        return await handler.run(self.deps, request)

    async def _once(self, request: Request, handler, credential: str) -> Response:
        key = request.headers.get("idempotency-key", "")
        if not re.fullmatch(r"[\x21-\x7e]{8,200}", key):
            raise ApiError(400, "idempotency_key")
        # A body that holds a password or a secret is not put in the digest.
        seen = b"" if handler.secret_body else request.body
        digest = hashlib.sha256(
            f"{request.method} {request.path}\n".encode() + seen).hexdigest()
        real: list[Response] = []

        async def run() -> StoredResponse:
            response = await self._checked(request, handler)
            real.append(response)
            if response.secret:
                kept = problem(409, "already_shown", request.locale, request.request_id)
                return StoredResponse(kept.status, kept.body, kept.content_type)
            return StoredResponse(response.status, response.body, response.content_type)

        stored = await self.deps.idempotency.run(
            request.ctx, f"{request.route.operation_id}:{credential}", key, digest, run)
        if real:
            return real[0]
        return Response(stored.status_code, stored.body, stored.content_type)

    async def _authenticate(self, request: Request, changes: bool) -> str:
        """Fill ``session`` and ``ctx``. What it returns names the credential for limits."""
        authorization = request.headers.get("authorization", "")
        if authorization:
            return await self._key(request, authorization)
        cookies = dict(
            item.strip().split("=", 1)
            for item in request.headers.get("cookie", "").split(";") if "=" in item
        )
        token = cookies.get(COOKIE, "")
        session = await self.deps.sessions.resolve(token) if token else None
        if session is None:
            raise ApiError(401, "no_session")
        if changes and request.headers.get("origin") != self.deps.public_origin:
            raise ApiError(403, "csrf.origin")
        request.session, request.token = session, token
        if request.route.auth is RouteAuth.USER:
            return str(session.id)
        if session.tenant_id is None:
            raise ApiError(403, "no_organisation")
        system = Context(
            tenant_id=session.tenant_id, actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id=request.request_id,
        )
        member = await self.deps.members.member_for_user(system, session.user_id)
        if member is None or member.status is not MemberStatus.ACTIVE:
            raise ApiError(403, "not_a_member")
        request.ctx = Context(
            tenant_id=session.tenant_id, actor=Actor(ActorKind.MEMBER, member.id),
            trace_id=request.request_id, locale=request.locale,
        )
        if (getattr(session, "second_factor_at", None) is None
                and request.route.path not in _BEFORE_SECOND_STEP
                and await self.second_step_required(system)):
            raise ApiError(403, "second_step_required")
        await self._permitted(request)
        return str(member.id)

    async def second_step_required(self, ctx: Context) -> bool:
        """Whether the organisation asks a second step of every member."""
        policies = getattr(self.deps.sign_in, "policies", None)
        return policies is not None and (await policies.get_policies(ctx)).mfa.required

    async def _key(self, request: Request, authorization: str) -> str:
        """A bearer key acts as its owner, within its scopes. Keys with no owner
        cannot act yet: the services act for a member."""
        scheme, _, presented = authorization.partition(" ")
        principal = None
        if scheme.lower() == "bearer" and self.deps.machine is not None:
            principal = await self.deps.machine.authenticate_api_key(presented.strip())
        if principal is None:
            raise ApiError(401, "bad_key")
        route = request.route
        if (route.auth is not RouteAuth.MEMBER or principal.member_id is None
                or route.path.startswith("/v1/me")
                or not scope_allows(principal.scopes, route.permission)):
            raise errors.NotPermitted(route.permission or "session")
        request.ctx = Context(
            tenant_id=principal.tenant_id, actor=Actor(ActorKind.MEMBER, principal.member_id),
            trace_id=request.request_id, locale=request.locale,
        )
        await self._permitted(request)
        await self.deps.machine.record_api_key_use(request.ctx, principal.key_id, request.ip)
        return str(principal.key_id)

    async def _permitted(self, request: Request) -> None:
        """The route's permission, held for the whole organisation."""
        bind_log(request.ctx)
        permission = request.route.permission
        if not await self.deps.may(request.ctx, request.ctx.actor.id, permission, None):
            raise errors.NotPermitted(permission)


__all__ = [
    "ApiError", "Application", "CLEAR_COOKIE", "COOKIE", "HttpMethod", "Request", "Response",
    "plain", "problem", "reply", "session_cookie",
]
