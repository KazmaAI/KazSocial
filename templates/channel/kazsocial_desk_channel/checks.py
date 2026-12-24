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
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("desk.channel")
    except NotWired as exc:
        assert exc.option_id == "desk.channel"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "guide_example":
    demo_stub()


def demo_hmac() -> None:
    """RFC 4231, case 2: HMAC-SHA256("Jefe", "what do ya want for nothing?")."""
    from kazsocial.modules.security.ports import (
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    headers = {
        "x-signature": "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
    }
    body = b"what do ya want for nothing?"
    assert verify_signed_request(
        scheme, "Jefe", headers, body, now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, "Jefe", headers, body + b" ", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_hmac()


def demo_ed25519() -> None:
    """RFC 8032, section 7.1, test 1: the public key, the empty message, the signature."""
    from kazsocial.modules.security.ports import (
        SignatureAlgorithm,
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        algorithm=SignatureAlgorithm.ED25519,
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.HEX,
        secret_prefix="",
    )
    public_key = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    signature = (
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )
    headers = {"x-signature": signature}
    assert verify_signed_request(
        scheme, public_key, headers, b"", now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, public_key, headers, b"x", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_ed25519()
