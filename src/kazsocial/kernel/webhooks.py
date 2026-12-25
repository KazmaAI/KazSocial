"""What a platform needs of the webhook entry, declared as data the core runs.

A module says what its platform expects; the core does the reading, the proof
and the answer. A declaration that cannot be understood is refused where it is
written. The signature itself is a ``SignatureScheme`` of the security module,
and the public address a signature may cover is the one configured here, never
one a request names.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from types import MappingProxyType
from urllib.parse import urlsplit

from kazsocial.kernel.errors import ConfigError

_PLAIN = "text/plain; charset=utf-8"
_TYPES = ("text/plain", "application/json", "text/xml", "application/xml")
#: A challenge is small. A longer body is a delivery.
_MAX_CHALLENGE_BODY = 65_536
_MAX_ECHO = 4_096


def _refuse(english: str, arabic: str):
    raise ConfigError(f"{english} {arabic}")


@dataclass(frozen=True, slots=True)
class DeliveryAnswer:
    """The words a platform expects in the answer to a delivery that was taken."""

    words: str
    content_type: str = _PLAIN

    def __post_init__(self) -> None:
        if not isinstance(self.words, str) or not self.words:
            _refuse("A delivery answer needs words.", "جواب التسليم يحتاج كلمات.")
        kind, _, rest = str(self.content_type).partition(";")
        if kind not in _TYPES or rest.strip().lower() not in ("", "charset=utf-8"):
            _refuse(
                "A delivery answer is plain text, JSON or XML in UTF-8.",
                "جواب التسليم نص عادي أو JSON أو XML بترميز UTF-8.",
            )


@dataclass(frozen=True, slots=True)
class BodyChallenge:
    """A platform that confirms an address by POSTing a JSON body.

    ``when`` names top-level fields of the body, and ``when_header`` request
    headers, with their exact text, that mark a request as the challenge. All
    of them must match, and at least one is needed. A header only marks: it is
    not the proof. The answer is the text of the body's ``echo`` field, or the
    fixed ``words``; exactly one of the two. ``answer_field`` puts it in a JSON
    object under that name; without it the answer is plain text.

    The proof comes first. With ``token_field`` empty the body must carry the
    signature ``verify_webhook`` proves. A platform that signs no challenge
    sends a token in the body: name its field, and it is compared with the
    account's challenge secret.
    """

    when: Mapping[str, str] = field(default_factory=dict)
    echo: str = ""
    words: str = ""
    answer_field: str = ""
    token_field: str = ""
    when_header: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        when, headers = self.when, self.when_header
        good = all(
            isinstance(marks, Mapping) and all(
                isinstance(key, str) and key and isinstance(value, str)
                for key, value in marks.items()
            )
            for marks in (when, headers)
        )
        # Header names reach the core in lower case. An empty value marks nothing.
        lowered = {key.lower(): value for key, value in headers.items()} if good else {}
        if (
            not good or not (when or headers) or len(lowered) != len(headers)
            or not all(lowered.values())
        ):
            _refuse(
                "A body challenge names the fields or the headers that mark it.",
                "تحدي المتن يسمي الحقول أو الترويسات التي تميزه.",
            )
        object.__setattr__(self, "when", MappingProxyType(dict(when)))
        object.__setattr__(self, "when_header", MappingProxyType(lowered))
        named = (self.echo, self.words, self.answer_field, self.token_field)
        if not all(isinstance(item, str) for item in named) or bool(self.echo) == bool(self.words):
            _refuse(
                "A body challenge answers either one field of the body or fixed words.",
                "تحدي المتن يجيب إما بحقل من المتن أو بكلمات ثابتة.",
            )

    def read(
        self, body: bytes, headers: Mapping[str, str],
    ) -> Mapping[str, object] | None:
        """The body's fields when it is this challenge, else None.

        *headers* have their names in lower case.
        """
        if any(headers.get(k) != v for k, v in self.when_header.items()):
            return None
        if len(body) > _MAX_CHALLENGE_BODY:
            return None
        try:
            found = json.loads(body)
        except (ValueError, RecursionError):
            return None
        if not isinstance(found, dict):
            return None
        return found if all(found.get(k) == v for k, v in self.when.items()) else None

    def answer(self, fields: Mapping[str, object]) -> tuple[bytes, str] | None:
        """The answer and its content type, or None when the echo is not text."""
        said = self.words or fields.get(self.echo)
        if not isinstance(said, str) or not said or len(said) > _MAX_ECHO:
            return None
        try:
            if self.answer_field:
                return json.dumps({self.answer_field: said}).encode(), "application/json"
            return said.encode("utf-8"), _PLAIN
        except UnicodeError:
            return None


def check_address_template(template: str) -> None:
    """A public webhook address: https, a host, and ``{key}`` once in the path."""
    good = isinstance(template, str) and not any(ch.isspace() for ch in template)
    if good:
        try:
            parts = urlsplit(template)
        except ValueError:
            good = False
    if good:
        good = (
            parts.scheme == "https" and bool(parts.hostname)
            and not any(ch in parts.netloc for ch in "@{}")
            and parts.path.count("{key}") == 1 and template.count("{key}") == 1
            and "?" not in template and "#" not in template
        )
    if not good:
        _refuse(
            "A public webhook address is an https address with {key} once in its path, "
            "and no user name, query or fragment.",
            "عنوان الخطاف العام عنوان https فيه {key} مرة واحدة في المسار، "
            "بلا اسم مستخدم ولا استعلام ولا جزء.",
        )


_CHALLENGE_HEADERS: ContextVar[Mapping[str, str]] = ContextVar(
    "kazsocial_challenge_headers", default=MappingProxyType({}))


def challenge_headers() -> Mapping[str, str]:
    """The headers of the challenge being answered, names in lower case.

    For ``accept_challenge`` of a platform that signs its question. The port
    passes the query only, so an adapter that needs no header takes none.
    """
    return _CHALLENGE_HEADERS.get()


@contextmanager
def challenged_with(headers: Mapping[str, str]) -> Iterator[None]:
    """For the caller of ``accept_challenge``."""
    token = _CHALLENGE_HEADERS.set(MappingProxyType(dict(headers)))
    try:
        yield
    finally:
        _CHALLENGE_HEADERS.reset(token)


def address_of(template: str | None, key: str) -> str:
    """The public address of *key*, or empty when none is configured."""
    return "" if not template else template.replace("{key}", key)
