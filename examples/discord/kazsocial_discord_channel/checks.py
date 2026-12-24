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


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, SIGNATURE_HEADER) is True
    assert header_absent({SIGNATURE_HEADER: ""}, SIGNATURE_HEADER) is False
    assert header({"X-Signature-Ed25519": "aa"}, SIGNATURE_HEADER) == "aa"


if __name__ == "guide_example":
    demo_secret()
