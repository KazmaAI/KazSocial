"""Checks that run with no network and no database.

The developer guide quotes the secret block. It is the same check a network uses.
"""

from __future__ import annotations


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, "x-place-secret") is True
    assert header_absent({"x-place-secret": ""}, "x-place-secret") is False


if __name__ == "guide_example":
    demo_secret()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazmax.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.channel")
    except NotWired as exc:
        assert exc.option_id == "place.channel"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "guide_example":
    demo_stub()
