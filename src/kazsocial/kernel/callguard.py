"""What the core stops while one permitted call runs, whatever the adapter does.

The dispatcher opens a guard with the call's permit (:func:`during`). The HTTP
client the core gives an adapter asks it before every request leaves:

* the permit still allows, by the real clock;
* after a request that can write got no definite answer (a timeout, a lost
  connection, a 5xx), no further request that can write leaves;
* a request that can write and was answered with success does not leave again.

A 4xx is a definite refusal: that request wrote nothing. Once any request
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

import hashlib
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

from kazsocial.kernel.errors import DeliveryUnknown, RefusedBeforeEffect
from kazsocial.kernel.permit import Permit

_READS = frozenset({"GET", "HEAD", "OPTIONS"})
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
#: Credentials that stay the same from one request to the next, so a renewed one
#: makes a new request. A signature made per request is not among them.
_STABLE_SCHEMES = ("bearer ", "bot ", "basic ", "token ")
#: Headers that say which operation or which part of a file this is.
_NAMING = frozenset({
    "content-range", "soapaction", "upload-offset", "x-amz-target", "x-http-method-override",
})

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


def _identity(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> bytes:
    named = sorted(
        f"{name.lower()}:{value}" for name, value in headers.items()
        if name.lower() in _NAMING
        or (name.lower() == "authorization" and value.lower().startswith(_STABLE_SCHEMES))
    )
    found = hashlib.sha256()
    for part in (method.upper(), url, "\n".join(named), body or b""):
        raw = part.encode("utf-8", "surrogatepass") if isinstance(part, str) else bytes(part)
        found.update(len(raw).to_bytes(8, "big"))
        found.update(raw)
    return found.digest()


class CallGuard:
    """What one permitted call has sent, and whether the guard had to refuse it."""

    def __init__(self, permit: Permit) -> None:
        self.permit = permit
        #: The dispatcher's call has returned.
        self.ended = False
        #: A request that can write ended without a definite answer.
        self.lost = False
        #: The guard refused something, so the call must not be recorded as sent.
        self.broke = False
        #: A request that can write was offered to the guard during the call.
        self.saw_write = False
        #: Every request that can write which left, or may be leaving, in order.
        self._writes: list[Departure] = []
        self._done: set[bytes] = set()
        self._flying: set[bytes] = set()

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
        write = method.upper() not in _READS and not delivers_nothing
        self.check(write)
        if not write:
            return Departure(self, None)
        self.saw_write = True
        if self.lost:
            self._refuse(True, _LOST)
        key = _identity(method, url, headers, body)
        if key in self._done or key in self._flying:
            self._refuse(True, _AGAIN)
        self._flying.add(key)
        departure = Departure(self, key)
        self._writes.append(departure)
        return departure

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
        if status >= 500:
            self.guard.lost = True
        elif 400 <= status < 500:
            self.refused = True
        elif 200 <= status < 300 or status in _REDIRECTS:
            self.guard._done.add(self.key)  # type: ignore[arg-type]
            self.accepted = True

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
def during(permit: Permit) -> Iterator[CallGuard]:
    """Guard what is sent while the block runs, under *permit*."""
    guard = CallGuard(permit)
    token = _ACTIVE.set(guard)
    try:
        yield guard
    finally:
        guard.ended = True
        _ACTIVE.reset(token)
