"""Outbound HTTP: pinned to checked addresses, optionally through an egress proxy."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime
from urllib.parse import SplitResult, urljoin, urlsplit

from kazsocial.kernel import callguard
from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.effects import request_exceeds_delivery
from kazsocial.kernel.errors import (
    ConfigError,
    DeliveryNotStarted,
    DeliveryUnknown,
    RefusedBeforeEffect,
)
from kazsocial.modules.security.adapters._page_text import page_text
from kazsocial.modules.security.ports import (
    AddressVerdict,
    FetchedPage,
    HttpClientPort,
    OutboundRequest,
    OutboundResponse,
    UrlReaderPort,
    redact_secrets,
    safe_url,
    without_query,
)

_PRIVATE = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
)
_METADATA = {
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("169.254.170.2"),
    ipaddress.ip_address("fd00:ec2::254"),
    ipaddress.ip_address("fd20:ce::254"),
    ipaddress.ip_address("168.63.129.16"),
    ipaddress.ip_address("100.100.100.200"),
    ipaddress.ip_address("192.0.0.192"),
}
#: Ordinary public IPv6 unicast is in this range and outside the tunnels below.
#: NAT64, IPv4-compatible, site-local and multicast addresses are all outside it.
_GLOBAL_UNICAST = ipaddress.ip_network("2000::/3")
#: Tunnels and relays that carry an IPv4 address of the sender's choosing.
_TUNNELS = (
    ipaddress.ip_network("2002::/16"),
    ipaddress.ip_network("2001::/32"),
    ipaddress.ip_network("192.88.99.0/24"),
    ipaddress.ip_network("3fff::/20"),
)
#: The request headers another origin may see. Every other one is dropped.
_PLAIN_HEADERS = frozenset({"accept", "accept-encoding", "accept-language", "user-agent"})
_PORTS = {"http": 80, "https": 443}
_REDIRECTS = {301, 302, 303, 307, 308}
_HOPS = 5
#: A page read for knowledge: its largest size and the longest one request may take.
_PAGE_BYTES = 5 * 1024 * 1024
_PAGE_SECONDS = 20.0


class _Redact(logging.Filter):
    """A log record must not carry a token in a path, including inside an httpx URL."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name.startswith("httpcore") and record.levelno < logging.WARNING:
            return False  # Its details print whole response headers: cookies, redirect targets.
        record.msg = _redact_value(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact_value(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: _redact_value(value) for key, value in record.args.items()}
        return True


def _redact_value(value: object) -> object:
    if isinstance(value, bool | int | float) or value is None:
        return value
    return without_query(redact_secrets(value if isinstance(value, str) else str(value)))


def _arm_logs() -> logging.Logger:
    log = logging.getLogger("kazsocial.http")
    redact = _Redact()
    # A logger's filter does not see its children's records, so each is named.
    for name in (
        "kazsocial.http", "httpx", "httpcore", "httpcore.connection", "httpcore.http11",
        "httpcore.http2", "httpcore.proxy", "httpcore.socks",
    ):
        logger = logging.getLogger(name)
        if not any(isinstance(item, _Redact) for item in logger.filters):
            logger.addFilter(redact)
    return log


def _kind(text: str) -> str:
    try:
        ip = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return "unresolved"
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip in _METADATA:
        return "metadata"
    if ip.is_loopback:
        return "loopback"
    if ip.is_link_local:
        return "link-local"
    if any(ip in network for network in _PRIVATE):
        return "private"
    if ip.is_multicast or ip.is_reserved or any(ip in network for network in _TUNNELS):
        return "reserved"
    if isinstance(ip, ipaddress.IPv6Address) and ip not in _GLOBAL_UNICAST:
        return "reserved"
    if ip.is_global:
        return "public"
    return "reserved"


def _permitted(kind: str, *, allow_private: bool, local_only: bool) -> bool:
    if kind in {"metadata", "link-local", "reserved", "unresolved"}:
        return False
    if local_only:
        return kind == "loopback" or (kind == "private" and allow_private)
    if kind == "public":
        return True
    return kind in {"private", "loopback"} and allow_private


def _scrub(exc: BaseException) -> None:
    """Drop a token in a path from an exception before it is discarded or chained."""
    request = getattr(exc, "request", None)
    url = getattr(request, "url", None)
    if url is not None:
        path = url.raw_path.decode("ascii", "replace").split("?", 1)[0]
        request.url = url.copy_with(
            raw_path=redact_secrets(path).encode("ascii"), userinfo=b"", fragment=None,
        )
    if exc.args:
        exc.args = tuple(_redact_value(arg) if isinstance(arg, str) else arg for arg in exc.args)
    if exc.__cause__ is not None:
        _scrub(exc.__cause__)
    if exc.__context__ is not None and exc.__context__ is not exc.__cause__:
        _scrub(exc.__context__)


async def _resolve(host: str) -> tuple[str, ...] | None:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return (host,)

    def lookup() -> list[str]:
        import socket

        found: list[str] = []
        for row in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM):
            addr = row[4][0].split("%", 1)[0]
            if addr not in found:
                found.append(addr)
        return found

    try:
        found = await asyncio.to_thread(lookup)
    except (OSError, ValueError):
        return None
    return tuple(found) if found else None


async def open_local_stream(
    host: str, port: int, *, timeout_s: float = 10.0
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """A TCP connection to a local service, such as a malware scanner; public addresses are refused.

    The connection goes to the address that was checked. A module outside this
    one is handed it, and never opens its own.
    """
    hosts = await _resolve(host)
    if not hosts or not all(
        _permitted(_kind(address), allow_private=True, local_only=True) for address in hosts
    ):
        raise DeliveryNotStarted("The address was refused. رُفض العنوان.")
    async with asyncio.timeout(timeout_s):
        return await asyncio.open_connection(hosts[0], port)


def _split(url: str) -> SplitResult | None:
    """The parts of *url*, or None when it is malformed, its port included."""
    try:
        parsed = urlsplit(url)
        _ = parsed.port
    except ValueError:
        return None
    return parsed


def _origin(url: str) -> tuple[str, str, int | None]:
    parsed = urlsplit(url)
    return parsed.scheme, parsed.hostname or "", parsed.port or _PORTS.get(parsed.scheme)


async def _verdict(url: str, *, allow_private: bool, local_only: bool) -> AddressVerdict:
    parsed = _split(url)
    if parsed is None:
        return AddressVerdict(False, "unresolved", ())
    if parsed.username or parsed.password or not parsed.hostname:
        return AddressVerdict(False, "unresolved", ())
    if parsed.scheme not in {"http", "https"}:
        return AddressVerdict(False, "unresolved", ())
    hosts = await _resolve(parsed.hostname)
    if not hosts:
        return AddressVerdict(False, "unresolved", ())
    kinds = [_kind(host) for host in hosts]
    for kind in kinds:
        if not _permitted(kind, allow_private=allow_private, local_only=local_only):
            return AddressVerdict(False, kind, tuple(hosts))
    return AddressVerdict(True, "", tuple(hosts))


def _retarget(request: object, address: str) -> None:
    """Point the socket at *address* and keep the original Host and SNI."""
    url = request.url  # type: ignore[attr-defined]
    host, port, scheme = url.host, url.port, url.scheme
    default = (scheme == "https" and port == 443) or (scheme == "http" and port == 80)
    shown = host if port is None or default else f"{host}:{port}"
    request.headers["host"] = shown  # type: ignore[attr-defined]
    request.extensions["sni_hostname"] = host  # type: ignore[attr-defined]
    request.url = url.copy_with(host=address)  # type: ignore[attr-defined]


async def _exchange(
    request: OutboundRequest, address: str, left: list[bool],
) -> OutboundResponse:
    import time

    import httpx

    log = _arm_logs()
    shown = safe_url(request.url)
    log.info("http %s %s", request.method, shown)
    # The path alone, masked by the same function.
    log.info("metric http_request target=%s", urlsplit(shown).path or "/")
    timeout = httpx.Timeout(request.timeout_s)
    started = time.perf_counter()
    # During a permitted call the guard is asked before anything leaves, and is
    # told how the request ended. Without a permit there is none.
    guard = callguard.current()
    departure = None if guard is None else guard.departs(
        request.method, request.url, request.headers, request.body, request.delivers_nothing,
    )
    gone = False  # this hop's request left
    blocked = False  # the guard stopped it at the last moment
    status: int | None = None
    unclear = False
    whole = False  # the answer's body was read to its end
    if departure is not None and departure.write:
        left.append(departure)

    async def trace(event: str, info: object) -> None:
        nonlocal gone, blocked
        del info
        # From here on the other side may have the request.
        if event.endswith("send_request_headers.started"):
            if departure is not None:
                try:
                    await departure.ask()
                    departure.recheck()
                except BaseException:
                    blocked = True
                    raise
            left[0] = gone = True

    class _Pin(httpx.AsyncBaseTransport):
        def __init__(self) -> None:
            self._inner = httpx.AsyncHTTPTransport(verify=True, retries=0, trust_env=False)

        async def handle_async_request(self, outgoing: httpx.Request) -> httpx.Response:
            _retarget(outgoing, address)
            outgoing.extensions["trace"] = trace
            return await self._inner.handle_async_request(outgoing)

        async def aclose(self) -> None:
            await self._inner.aclose()

    try:
        async with httpx.AsyncClient(
            transport=_Pin(), timeout=timeout, follow_redirects=False, trust_env=False,
        ) as client:
            async with client.stream(
                request.method, request.url, headers=dict(request.headers), content=request.body,
            ) as response:
                status = response.status_code
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > request.max_bytes:
                    raise DeliveryUnknown("The response is too large. الاستجابة أكبر من الحد.")
                chunks: list[bytes] = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > request.max_bytes:
                        raise DeliveryUnknown("The response is too large. الاستجابة أكبر من الحد.")
                    chunks.append(chunk)
                whole = True
                headers = {key.lower(): value for key, value in response.headers.items()}
                return OutboundResponse(
                    status=response.status_code, headers=headers, body=b"".join(chunks),
                    peer_ip=address, elapsed_ms=(time.perf_counter() - started) * 1000,
                )
    except DeliveryUnknown:
        unclear = True
        raise
    except (DeliveryNotStarted, RefusedBeforeEffect):
        raise
    except Exception as exc:
        _scrub(exc)
        name = type(exc).__name__
        if "ConnectError" in name or "ConnectTimeout" in name:
            raise DeliveryNotStarted("The connection failed. فشل الاتصال.") from None
        unclear = True
        if "Timeout" in name:
            raise DeliveryUnknown("The request timed out. انتهت مهلة الطلب.") from None
        raise DeliveryUnknown("The connection failed. فشل الاتصال.") from None
    except BaseException:
        # A cancel: a status whose answer was not read whole says nothing.
        if not whole:
            status = None
        raise
    finally:
        # Also on a cancel: a request that left and was not answered is lost.
        if departure is not None:
            if status is not None and (status < 500 and not (unclear and status < 400)):
                departure.answered(status)
            elif status is not None or gone or (unclear and not blocked):
                departure.lost()
            else:
                departure.withdrawn()


async def _open_socket(request: OutboundRequest):
    """The upgrade, over a connection to the checked address. httpx hands it over."""
    import httpx

    from kazsocial.modules.security.adapters import websocket

    parsed = _split(request.url)
    scheme = "" if parsed is None else {"wss": "https", "ws": "http"}.get(parsed.scheme, "")
    if not scheme or callguard.current() is not None or request.timeout_s <= 0:
        raise DeliveryNotStarted("The connection was refused. رُفض الاتصال.")
    if scheme == "http" and not request.allow_http:
        raise DeliveryNotStarted("Plain ws is not allowed. لا يُسمح بـ ws دون تشفير.")
    url = parsed._replace(scheme=scheme).geturl()
    key = websocket.new_key()
    log = _arm_logs()
    log.info("socket %s", safe_url(url))
    client = None
    try:
        async with asyncio.timeout(request.timeout_s):
            verdict = await _verdict(
                url, allow_private=request.allow_private, local_only=request.local_only)
            if not verdict.allowed or not verdict.addresses:
                raise DeliveryNotStarted("The address was refused. رُفض العنوان.")
            address = verdict.addresses[0]

            class _Pin(httpx.AsyncHTTPTransport):
                async def handle_async_request(self, outgoing):
                    _retarget(outgoing, address)
                    return await super().handle_async_request(outgoing)

            client = httpx.AsyncClient(
                transport=_Pin(verify=True, retries=0, trust_env=False),
                timeout=httpx.Timeout(request.timeout_s), follow_redirects=False, trust_env=False,
            )
            headers = {
                **dict(request.headers), "connection": "Upgrade", "upgrade": "websocket",
                "sec-websocket-version": "13", "sec-websocket-key": key,
            }
            response = await client.send(client.build_request("GET", url, headers=headers), stream=True)
            if (
                response.status_code != 101
                or response.headers.get("sec-websocket-accept") != websocket.accept_for(key)
            ):
                raise DeliveryNotStarted("The platform refused the connection. رفضت المنصة الاتصال.")
            opened = websocket.Socket(
                response.extensions["network_stream"], max_bytes=request.max_bytes,
                closers=(response, client),
            )
            client = None
            return opened
    except (DeliveryNotStarted, asyncio.CancelledError):
        raise
    except Exception as exc:
        _scrub(exc)
        raise DeliveryNotStarted("The connection failed. فشل الاتصال.") from None
    finally:
        if client is not None:
            await client.aclose()


class PinnedHttpClient(Adapter, HttpClientPort):
    """HTTP client pinned to the address ``check_address`` allowed.

    httpx 0.29.0 (BSD-3-Clause). TLS is verified for https. A timeout is always
    set. Redirects are not followed unless asked. A response body has a size
    limit. The socket connects to the checked address and keeps Host and SNI.
    There is no ambient proxy. A bot token in a URL path is masked in every
    log line, exception, metric label and repr.
    """

    option_id = "security.http.pinned"

    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        del ctx
        return await self._send(request)

    async def stream(self, ctx: Context, request: OutboundRequest) -> AsyncIterator[bytes]:
        del ctx
        response = await self._send(request)
        view = response.body
        for start in range(0, len(view), 65536):
            yield view[start:start + 65536]

    async def socket(self, ctx: Context, request: OutboundRequest):
        del ctx
        return await _open_socket(request)

    async def fetch_public(self, request: OutboundRequest) -> OutboundResponse:
        public = replace(request, allow_private=False, local_only=False)
        return await self._send(public)

    async def check_address(
        self, url: str, *, allow_private: bool = False, local_only: bool = False,
    ) -> AddressVerdict:
        return await _verdict(url, allow_private=allow_private, local_only=local_only)

    async def _send(self, request: OutboundRequest) -> OutboundResponse:
        """The checked request. Only a failure proven before sending raises DeliveryNotStarted.

        ``timeout_s`` is one deadline for the whole exchange: the address checks,
        every redirect and the body. A socket timeout alone restarts with each
        byte, so a slow server could hold a request far past it.
        """
        if request.client_certificate is not None:
            raise DeliveryNotStarted("A client certificate is not wired. شهادة العميل غير موصولة.")
        if request.timeout_s <= 0:
            raise DeliveryNotStarted("A timeout is required. المهلة مطلوبة.")
        if request_exceeds_delivery(request.timeout_s):
            raise DeliveryNotStarted(
                "A request must end before a delivery is stale. "
                "يجب أن ينتهي الطلب قبل أن يبلى التسليم."
            )
        if request.max_bytes <= 0:
            raise DeliveryNotStarted("The response limit is not set. حد الاستجابة غير محدد.")
        # First: set once any hop's request may have reached the other side.
        # After it: the guard's departures of the write being redirected.
        left = [False]
        try:
            async with asyncio.timeout(request.timeout_s):
                return await self._follow(request, left)
        except TimeoutError:
            if left[0]:
                raise DeliveryUnknown("The request timed out. انتهت مهلة الطلب.") from None
            raise DeliveryNotStarted("The request timed out. انتهت مهلة الطلب.") from None
        except (DeliveryNotStarted, RefusedBeforeEffect) as exc:
            # A caller takes either as proof that nothing left. After a redirect
            # an earlier hop's request did, whatever stopped this one.
            if left[0]:
                raise DeliveryUnknown(exc.safe_message) from None
            raise

    async def _follow(self, request: OutboundRequest, left: list[bool]) -> OutboundResponse:
        current = request
        for hop in range(_HOPS + 1):
            parsed = _split(current.url)
            if parsed is None:
                refusal = DeliveryNotStarted if hop == 0 else DeliveryUnknown
                raise refusal("The URL is malformed. الرابط غير صحيح.")
            if parsed.scheme == "http" and not current.allow_http:
                raise DeliveryNotStarted("Plain HTTP is refused. HTTP غير المشفّر مرفوض.")
            verdict = await self.check_address(
                current.url, allow_private=current.allow_private, local_only=current.local_only,
            )
            if not verdict.allowed:
                if hop == 0:
                    raise DeliveryNotStarted(
                        f"The address was refused ({verdict.reason}). رُفض العنوان."
                    )
                raise DeliveryUnknown(
                    f"The redirect address was refused ({verdict.reason}). رُفض عنوان التحويل."
                )
            response = await _exchange(current, verdict.addresses[0], left)
            # An answer proves the request left, whatever the transport reported.
            left[0] = True
            if 400 <= response.status < 500:
                # Refused where 307 or 308 sent it: the redirects wrote nothing.
                for departure in left[1:]:
                    departure.passed_on()
            followed = current.follow_checked_redirects and response.status in _REDIRECTS
            location = response.headers.get("location", "")
            if not followed or not location or hop == _HOPS:
                if followed and location and hop == _HOPS:
                    raise DeliveryUnknown("Too many redirects. تحويلات كثيرة.")
                return response
            method, body, headers = current.method, current.body, dict(current.headers)
            if response.status in {301, 302, 303}:
                # Not the same write any more: what was redirected stays accepted.
                del left[1:]
                method, body = "GET", None
                headers = {
                    key: value for key, value in headers.items()
                    if not key.lower().startswith("content-")
                }
            try:
                url = urljoin(current.url, location)
                crossed = _origin(url) != _origin(current.url)
            except ValueError:
                raise DeliveryUnknown(
                    "The redirect URL is malformed. رابط التحويل غير صحيح."
                ) from None
            if crossed:
                if body is not None:
                    raise DeliveryUnknown(
                        "A body is not carried to another origin. "
                        "لا يُنقل المحتوى إلى أصل آخر."
                    )
                headers = {
                    key: value for key, value in headers.items()
                    if key.lower() in _PLAIN_HEADERS
                }
            current = replace(current, method=method, url=url, body=body, headers=headers)
        raise DeliveryUnknown("Too many redirects. تحويلات كثيرة.")


class EgressProxyHttpClient(Adapter, HttpClientPort):
    """HTTP through an egress proxy. Stub: every method raises NotWired.

    httpx through the organisation's forward proxy (CONNECT); addresses are checked before the proxy is
    asked, and the proxy's own policy applies after.
    """

    option_id = "security.http.egress_proxy"

    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def stream(self, ctx: Context, request: OutboundRequest) -> AsyncIterator[bytes]:
        self._not_wired()

    async def fetch_public(self, request: OutboundRequest) -> OutboundResponse:
        self._not_wired()

    async def check_address(
        self, url: str, *, allow_private: bool = False, local_only: bool = False,
    ) -> AddressVerdict:
        self._not_wired()


def _read_page(mime: str, content_type: str, body: bytes) -> tuple[str, str, str | None]:
    if mime not in ("text/html", "application/xhtml+xml", "text/plain", "text/markdown"):
        return "", "", None
    named = re.search(r"charset=[\"']?([\w.:-]+)", content_type, re.IGNORECASE) or re.search(
        r"<meta[^>]+charset=[\"']?([\w.:-]+)", body[:4096].decode("ascii", "replace"), re.IGNORECASE)
    try:
        decoded = body.decode(named.group(1) if named else "utf-8-sig", "replace")
    except LookupError:
        decoded = body.decode("utf-8", "replace")
    decoded = decoded.lstrip("\ufeff").replace("\x00", "")
    if mime.endswith("html") or mime.endswith("xml"):
        return page_text(decoded)
    return "", decoded.strip(), None


class PinnedPageReader(Adapter, UrlReaderPort):
    """One web page's visible text, read through the pinned HTTP client.

    Public https addresses only; every redirect is followed here, so that each
    hop is checked and the page says where it came from. A page over the size
    limit is refused by the client, and content that is not text has none.
    """

    option_id = "security.read_url.pinned"

    async def read_url(self, ctx: Context, url: str, max_chars: int) -> FetchedPage:
        http = self.config.get("http") or PinnedHttpClient()
        at = url
        for _ in range(_HOPS + 1):
            answer = await http.request(ctx, OutboundRequest(
                "GET", at, headers={"accept": "text/html, text/plain;q=0.9"}, timeout_s=_PAGE_SECONDS,
                max_bytes=_PAGE_BYTES))
            location = answer.headers.get("location", "")
            if answer.status not in _REDIRECTS or not location:
                break
            try:
                at = urljoin(at, location)
            except ValueError:
                raise RefusedBeforeEffect(
                    "The redirect address is malformed. عنوان التحويل غير صحيح.",
                    reason="bad_address") from None
        else:
            raise RefusedBeforeEffect("Too many redirects. تحويلات كثيرة.", reason="too_many_redirects")
        kind = answer.headers.get("content-type", "")
        mime = kind.split(";", 1)[0].strip().lower()
        title, text, language = "", "", None
        if 200 <= answer.status < 300:
            title, text, language = await asyncio.to_thread(_read_page, mime, kind, answer.body)
        cut = max(0, max_chars)
        return FetchedPage(
            url=url, final_url=at, status=answer.status, mime_type=mime, title=title[:300], text=text[:cut],
            fetched_at=datetime.now(UTC), language=language, truncated=len(text) > cut)
