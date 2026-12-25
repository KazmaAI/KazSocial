"""What the core stops while one permitted call runs, whatever the adapter does.

The dispatcher opens a guard with the call's permit (:func:`during`). The HTTP
client the core gives an adapter asks it before every request leaves:

* the send is still allowed: asked once for each delivery write, as late as
  can be, of whoever opened the guard (approval, account, organisation,
  revocations, draft, opt-out). No answer is a refusal;
* the permit still allows, by the real clock;
* after a request that can write got no definite answer (a timeout, a lost
  connection, a 5xx), no further request that can write leaves;
* a request that can write and was answered with success does not leave again,
  also with a renewed credential.

A 4xx is a definite refusal: that request wrote nothing. A status that is
neither that, a success nor a redirect leaves the write unknown. Once any request
that can write was answered with success, or with a redirect, "nothing was
done" is never believed (:attr:`CallGuard.refusal_stands`). A 307 or 308 that
the client follows takes the answer of its target instead.

Once the call has returned, nothing that can write leaves under its guard.

"Can write" is every method but GET, HEAD and OPTIONS, unless the request says
it delivers nothing (``OutboundRequest.delivers_nothing``). No rule guesses
which request is the delivery. What the guard refused is remembered, so an
adapter that catches the error cannot report the call as sent.

It stops a careless adapter, not a harmful one: a request made with another
client is never seen here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from urllib.parse import unquote_plus, urlsplit

from kazsocial.kernel.errors import DeliveryUnknown, RefusedBeforeEffect
from kazsocial.kernel.permit import Permit

_READS = frozenset({"GET", "HEAD", "OPTIONS"})
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
#: Headers that say which operation or which part of a file this is.
_NAMING = frozenset({
    "content-range", "soapaction", "upload-offset", "x-amz-target", "x-http-method-override",
})

#: Query, form and JSON names that carry a credential.
_CREDENTIALS = frozenset({
    "access_token", "api_key", "apikey", "authorization", "client_secret", "password",
    "refresh_token", "secret", "sig", "signature", "token",
})
_BOT_TOKEN = re.compile(r"/bot[^/]+")
#: The longest "still allowed?" may take.
_ASK_S = 5.0

logger = logging.getLogger(__name__)

_NOT_ALLOWED = (
    "It could not be confirmed that this send is still allowed, so it did not leave. "
    "تعذّر التأكد من أن هذا الإرسال ما زال مسموحا، فلم يخرج."
)
_EXPIRED = "The permit ran out. انتهى التصريح."
_LOST = (
    "An earlier request of this call got no answer, so nothing more is written. "
    "طلب سابق في هذا النداء بلا جواب، فلا يُكتب شيء بعده."
)
_OVER = (
    "The send this task was started in is over, so it writes nothing. Start a "
    "long-lived task outside a send. انتهى الإرسال الذي بدأت فيه هذه المهمة "
    "فلا تكتب شيئا. ابدأ المهمة طويلة العمر خارج الإرسال."
)
_AGAIN = (
    "This request was already sent in this call. أُرسل هذا الطلب من قبل في هذا النداء."
)


def writes(method: str, delivers_nothing: bool = False) -> bool:
    """Whether a request can write. The one rule, for the guard and the module check."""
    return method.upper() not in _READS and not delivers_nothing


def _plain_pairs(text: str) -> str:
    """A query or a form body without its credentials."""
    return "&".join(
        pair for pair in text.split("&")
        if unquote_plus(pair.split("=", 1)[0]).lower() not in _CREDENTIALS
    )


def _plain_url(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    host = parts.netloc.rpartition("@")[2]
    path = _BOT_TOKEN.sub("/bot", parts.path)
    return f"{parts.scheme}://{host}{path}?{_plain_pairs(parts.query)}"


def _plain_body(body: bytes) -> bytes:
    """*body* without its credentials, where it is a JSON object or a form."""
    try:
        if body[:1] == b"{":
            found = json.loads(body)
            if not any(name.lower() in _CREDENTIALS for name in found):
                return body
            return json.dumps({
                name: value for name, value in found.items() if name.lower() not in _CREDENTIALS
            }, sort_keys=True).encode("ascii")
        # latin-1 keeps every byte, so what is no credential stays as it was.
        return _plain_pairs(body.decode("latin-1")).encode("latin-1")
    except (ValueError, RecursionError):
        return body


def _identity(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> bytes:
    """What makes two writes the same delivery. A credential is no part of it."""
    named = sorted(
        f"{name.lower()}:{value}" for name, value in headers.items() if name.lower() in _NAMING
    )
    found = hashlib.sha256()
    for part in (method.upper(), _plain_url(url), "\n".join(named), _plain_body(body or b"")):
        raw = part.encode("utf-8", "surrogatepass") if isinstance(part, str) else bytes(part)
        found.update(len(raw).to_bytes(8, "big"))
        found.update(raw)
    return found.digest()


class CallGuard:
    """What one permitted call has sent, and whether the guard had to refuse it."""

    def __init__(
        self, permit: Permit, still_allowed: Callable[[], Awaitable[bool]] | None,
    ) -> None:
        self.permit = permit
        #: Asked before a delivery write leaves. None allows no write.
        self.still_allowed = still_allowed
        #: The dispatcher's call has returned.
        self.ended = False
        #: A request that can write ended without a definite answer.
        self.lost = False
        #: The guard refused something, so the call must not be recorded as sent.
        self.broke = False
        #: Every request that can write which left, or may be leaving, in order.
        self._writes: list[Departure] = []
        self._done: set[bytes] = set()
        self._flying: set[bytes] = set()

    @property
    def saw_write(self) -> bool:
        """Whether a request that can write left, or may have."""
        return bool(self._writes)

    @property
    def wrote(self) -> bool:
        """Whether a request that can write may have done something."""
        return any(not item.refused for item in self._writes)

    @property
    def refusal_stands(self) -> bool:
        """Whether "nothing was done" can still be said of the whole call."""
        if self.lost or self._flying:
            return False
        return not any(item.accepted for item in self._writes)

    def live(self) -> bool:
        permit = self.permit
        return permit.allows(
            permit.tenant_id, permit.action, permit.network, permit.account,
            datetime.now(timezone.utc),
        )

    def check(self, write: bool) -> None:
        """Refuse when the call has returned, or the permit no longer allows.

        After the call, a read passes: the call has nothing more to do with it.
        """
        if self.ended:
            if write:
                # This request has not left, whatever the call itself sent.
                raise RefusedBeforeEffect(_OVER, reason="could_not_tell")
            return
        if not self.live():
            self._refuse(write, _EXPIRED)

    def departs(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None,
        delivers_nothing: bool = False,
    ) -> Departure:
        """Ask before a request leaves. Raises, and nothing leaves, when it may not."""
        write = writes(method, delivers_nothing)
        self.check(write)
        if not write:
            return Departure(self, None)
        if self.lost:
            self._refuse(True, _LOST)
        key = _identity(method, url, headers, body)
        if key in self._done or key in self._flying:
            self._refuse(True, _AGAIN)
        self._flying.add(key)
        departure = Departure(self, key)
        self._writes.append(departure)
        return departure

    async def _confirmed(self) -> bool:
        ask = self.still_allowed
        if ask is None:
            return False
        # Outside the guard: what the question itself sends is not the adapter's.
        token = _ACTIVE.set(None)
        try:
            return await asyncio.wait_for(ask(), _ASK_S) is True
        except Exception as exc:  # no answer is not a yes
            logger.warning("A send could not be confirmed: %s", type(exc).__name__)
            return False
        finally:
            _ACTIVE.reset(token)

    def _refuse(self, write: bool, message: str) -> None:
        # A read refused after the delivery takes nothing from what was sent.
        if write or not self.wrote:
            self.broke = True
        if self.wrote:
            raise DeliveryUnknown(message)
        raise RefusedBeforeEffect(message, reason="could_not_tell")


class Departure:
    """One request the guard let through. Exactly one of the three is called."""

    def __init__(self, guard: CallGuard, key: bytes | None) -> None:
        self.guard = guard
        #: None for a request that cannot write: its end changes nothing.
        self.key = key
        #: Answered with success, or with a 4xx.
        self.accepted = False
        self.refused = False

    @property
    def write(self) -> bool:
        return self.key is not None

    async def ask(self) -> None:
        """Before a delivery write leaves: is the send still allowed?

        The client awaits this once the connection is made, and calls
        :meth:`recheck` after it. A read, and a request that delivers nothing,
        are not asked about.
        """
        if not self.write or await self.guard._confirmed():
            return
        # This request has not left, so it does not count against itself.
        self.withdrawn()
        self.guard._refuse(True, _NOT_ALLOWED)

    def recheck(self) -> None:
        """Ask again at the last moment: connecting took time."""
        guard = self.guard
        if self.write:
            late = guard.ended or guard.lost or not guard.live()
        else:
            late = not guard.ended and not guard.live()
        if not late:
            return
        # This request has not left, so it does not count against itself.
        self.withdrawn()
        guard.check(self.write)
        guard._refuse(True, _LOST)

    def answered(self, status: int) -> None:
        """The other side answered. A 4xx is a definite refusal and changes nothing.

        A redirect counts as accepted: the other side may have done the write
        before pointing elsewhere (:meth:`passed_on` takes that back).
        """
        if not self._over():
            return
        if 400 <= status < 500:
            self.refused = True
        elif 200 <= status < 300 or status in _REDIRECTS:
            self.guard._done.add(self.key)  # type: ignore[arg-type]
            self.accepted = True
        else:
            # A 5xx, or a status nothing is known of: it may have written.
            self.guard.lost = True

    def passed_on(self) -> None:
        """A redirect the client followed with the same write, and it was refused there."""
        self.accepted = False
        self.refused = True
        self.guard._done.discard(self.key)  # type: ignore[arg-type]

    def lost(self) -> None:
        """It left and no answer says what happened."""
        if self._over():
            self.guard.lost = True

    def withdrawn(self) -> None:
        """It never left."""
        if self in self.guard._writes:
            self.guard._writes.remove(self)
            self.guard._flying.discard(self.key)  # type: ignore[arg-type]

    def _over(self) -> bool:
        if self.key is None:
            return False
        self.guard._flying.discard(self.key)
        return True


_ACTIVE: ContextVar[CallGuard | None] = ContextVar("kazsocial_call_guard", default=None)


def current() -> CallGuard | None:
    """The guard of the permitted call this code runs in, if any.

    A task the adapter started inside the call keeps the guard, also after the
    call has returned: it may read, and it may never write with it.
    """
    return _ACTIVE.get()


@contextmanager
def during(
    permit: Permit, still_allowed: Callable[[], Awaitable[bool]] | None,
) -> Iterator[CallGuard]:
    """Guard what is sent while the block runs, under *permit*.

    *still_allowed* answers, without a transaction left open, whether the send
    may still leave. It has no default: a caller says what it asks.
    """
    guard = CallGuard(permit, still_allowed)
    token = _ACTIVE.set(guard)
    try:
        yield guard
    finally:
        guard.ended = True
        _ACTIVE.reset(token)
