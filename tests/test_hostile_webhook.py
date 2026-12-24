"""A webhook adapter survives a hostile body, and an unsigned body is not parsed."""

from __future__ import annotations

import asyncio
import json

from kazsocial.kernel.errors import KazSocialError, RefusedBeforeEffect
from kazsocial.options.gates import hostile_webhook_problems

_DEEP = (b"[" * 64) + (b"]" * 64)
_LONE = b'{"name": "\\ud800"}'
_HUGE = b'{"n": ' + b"9" * 8000 + b"}"


class _Repeated(dict):
    """One header presented twice. A mapping of one key is not a repeat."""

    def items(self):  # type: ignore[override]
        yield ("x-signature", "one")
        yield ("x-signature", "two")

    def __iter__(self):
        yield "x-signature"
        yield "x-signature"


def _bodies() -> tuple[bytes, ...]:
    return (
        b"",
        b"\xff",
        b"[]",
        b'"nope"',
        b"1",
        b"null",
        b'{"a": []}',
        _DEEP,
        b"\x00{}",
        _LONE,
        _HUGE,
    )


def test_verification_is_false_for_a_hostile_body_and_an_unsigned_body_is_not_parsed() -> None:
    """Empty, bad UTF-8, wrong JSON, deep, NUL, a lone surrogate, a huge number, headers."""
    parsed: list[bytes] = []

    class Adapter:
        async def verify_webhook(self, headers, body):
            if body == b"\x00{}":
                raise RuntimeError("nul")
            return False

        async def receive(self, headers, body):
            parsed.append(body)
            return ()

    loop = asyncio.new_event_loop()
    try:
        found = hostile_webhook_problems(
            loop, Adapter().verify_webhook, Adapter().receive, "sample",
        )
    finally:
        loop.close()
    assert parsed == []
    assert any("nul" in item.lower() for item in found), found
    assert not any("parsed" in item for item in found), found


def test_a_signed_malformed_body_is_a_typed_refusal() -> None:
    """After a valid signature, a bad body is refused. It is not an arbitrary exception."""

    class Arbitrary:
        async def verify_webhook(self, headers, body):
            return headers.get("x-signature") == "good"

        async def receive(self, headers, body):
            json.loads(body.decode("utf-8"))
            return ()

    class Typed:
        async def verify_webhook(self, headers, body):
            return headers.get("x-signature") == "good"

        async def receive(self, headers, body):
            raise RefusedBeforeEffect("The body is not an event. الجسم ليس حدثا.", reason="bad_webhook")

    loop = asyncio.new_event_loop()
    try:
        bad = hostile_webhook_problems(
            loop, Arbitrary().verify_webhook, Arbitrary().receive, "sample",
            signed={"x-signature": "good"},
        )
        good = hostile_webhook_problems(
            loop, Typed().verify_webhook, Typed().receive, "sample",
            signed={"x-signature": "good"},
        )
    finally:
        loop.close()
    assert any("JSONDecodeError" in item or "arbitrary" in item for item in bad), bad
    assert good == [], good
    assert RefusedBeforeEffect.__mro__[1] is KazSocialError or issubclass(RefusedBeforeEffect, KazSocialError)
