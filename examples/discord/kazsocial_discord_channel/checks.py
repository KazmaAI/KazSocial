"""Checks that run with no network and no database.

Discord sends two signature headers on every interaction request. The
signature is Ed25519 over the timestamp and the raw body.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.modules.security.ports import (
    SignatureAlgorithm,
    SignatureEncoding,
    SignatureScheme,
)

SIGNATURE_HEADER = "x-signature-ed25519"
TIMESTAMP_HEADER = "x-signature-timestamp"

#: Discord signs the timestamp followed by the raw body with Ed25519, hex, and
#: sends the timestamp in its own header. The key is the application's public
#: key, also hex (Receiving and Responding).
DISCORD_SCHEME = SignatureScheme(
    algorithm=SignatureAlgorithm.ED25519,
    signature_header=SIGNATURE_HEADER,
    timestamp_header=TIMESTAMP_HEADER,
    message_id_header=None,
    signed="{timestamp}{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="",
    secret_encoding=SignatureEncoding.HEX,
    secret_prefix="",
)

#: Discord custom ids are 1-100 characters (Component Reference).
CUSTOM_ID_MAX = 100
#: A message's content is at most 2000 characters (Message Resource).
MESSAGE_TEXT_MAX = 2000

_DECISIONS = ("approve", "reject")


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return header(headers, name) is None


def header(headers: Mapping[str, str], name: str) -> str | None:
    """The header's value, whatever its case. None when it is absent."""
    if not isinstance(headers, Mapping):
        return None
    wanted = name.lower()
    for key, value in headers.items():
        if isinstance(key, str) and key.lower() == wanted:
            return value if isinstance(value, str) else None
    return None


def parse_custom_id(custom_id: object) -> tuple[str, str, str] | None:
    """(draft id, draft version, decision) from a component custom id.

    The binding is the part before the version. Every button of one card must
    name the same draft and version, or the card is not bound to what it
    shows. A trailing decision word is optional. None when the id is not bound.
    """
    if not isinstance(custom_id, str):
        return None
    if not custom_id or len(custom_id) > CUSTOM_ID_MAX:
        return None
    parts = custom_id.split(":")
    if parts[0] == "kazsocial":
        parts = parts[1:]
    decision = ""
    if len(parts) > 1 and parts[-1].lower() in _DECISIONS:
        decision = parts[-1].lower()
        parts = parts[:-1]
    version = ""
    if len(parts) > 1 and parts[-1].isdigit() and int(parts[-1]) > 0:
        version = parts[-1]
        parts = parts[:-1]
    draft = ":".join(parts)
    if not draft or not version:
        return None
    return draft, version, decision


def card_binding(buttons: object) -> tuple[str, str] | None:
    """The draft id and version every button names, or None when they differ.

    A card with no buttons, a blank label, or a button that is not bound is
    not bound.
    """
    if not buttons:
        return None
    binding: tuple[str, str] | None = None
    for button in buttons:
        label = getattr(button, "label", "")
        custom_id = getattr(button, "payload", "")
        if not isinstance(label, str) or not label.strip():
            return None
        parsed = parse_custom_id(custom_id)
        if parsed is None:
            return None
        found = (parsed[0], parsed[1])
        if binding is None:
            binding = found
        elif binding != found:
            return None
    return binding


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, SIGNATURE_HEADER) is True
    assert header_absent({SIGNATURE_HEADER: ""}, SIGNATURE_HEADER) is False
    assert header({"X-Signature-Ed25519": "aa"}, SIGNATURE_HEADER) == "aa"


def demo_binding() -> None:
    """Buttons that name two versions do not bind a card."""
    assert parse_custom_id("kazsocial:draft-1:1:approve") == ("draft-1", "1", "approve")
    assert parse_custom_id("approve:2") == ("approve", "2", "")
    assert parse_custom_id("") is None
    assert parse_custom_id("no-version") is None
    assert parse_custom_id("kazsocial:draft-1:0:approve") is None


if __name__ == "guide_example":
    demo_secret()
    demo_binding()
