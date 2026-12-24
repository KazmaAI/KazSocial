"""Request signatures: published vectors, every failure false, secrets from the store.

The vectors are published: RFC 4231 (HMAC-SHA-256) and RFC 8032 (Ed25519).
The helper is data-driven: a platform's headers, signed text and encodings are
a ``SignatureScheme`` a module declares.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.security.adapters.signing import Ed25519Signer, HmacSha256Signer
from kazsocial.modules.security.ports import (
    RequestSignerPort,
    SecretRef,
    SecretValue,
    SignatureAlgorithm,
    SignatureEncoding,
    SignatureScheme,
    verify_signed_request,
)

# RFC 4231, section 4.2 and 4.3.
_RFC4231_KEY_1 = bytes([0x0B]) * 20
_RFC4231_DATA_1 = b"Hi There"
_RFC4231_MAC_1 = "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"
_RFC4231_KEY_2 = b"Jefe"
_RFC4231_DATA_2 = b"what do ya want for nothing?"
_RFC4231_MAC_2 = "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"

# RFC 8032, section 7.1, test 1 and test 2.
_ED_PUBLIC_1 = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
_ED_MESSAGE_1 = b""
_ED_SIGNATURE_1 = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)
_ED_PUBLIC_2 = "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"
_ED_MESSAGE_2 = bytes([0x72])
_ED_SIGNATURE_2 = (
    "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
    "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
)

_HEX_HMAC = SignatureScheme(
    signature_header="x-signature",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="",
    secret_encoding=SignatureEncoding.HEX,
    secret_prefix="",
)
_TEXT_HMAC = SignatureScheme(
    signature_header="x-signature",
    timestamp_header=None,
    message_id_header=None,
    signed="{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)
_HEX_ED25519 = SignatureScheme(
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
_TIMED = SignatureScheme(
    signature_header="x-signature",
    timestamp_header="x-timestamp",
    message_id_header=None,
    signed="{timestamp}{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)

_REF = SecretRef(UUID("00000000-0000-7000-8000-0000000000aa"))


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="signing",
    )


class _Store:
    def __init__(self, value: str) -> None:
        self.value = value
        self.refs: list[SecretRef] = []

    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        del ctx
        self.refs.append(ref)
        return SecretValue(self.value)


class _FailingStore:
    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        del ctx, ref
        raise RuntimeError("the vault is sealed")


def test_rfc_4231_hmac_sha256_vectors() -> None:
    """RFC 4231, cases 1 and 2. Source: rfc-editor.org/rfc/rfc4231."""
    assert verify_signed_request(
        _HEX_HMAC, _RFC4231_KEY_1.hex(), {"x-signature": _RFC4231_MAC_1},
        _RFC4231_DATA_1, now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        _TEXT_HMAC, _RFC4231_KEY_2.decode(), {"x-signature": _RFC4231_MAC_2},
        _RFC4231_DATA_2, now=0, tolerance_s=0,
    ) is True


def test_rfc_8032_ed25519_vectors() -> None:
    """RFC 8032, section 7.1, tests 1 and 2. Source: rfc-editor.org/rfc/rfc8032."""
    assert verify_signed_request(
        _HEX_ED25519, _ED_PUBLIC_1, {"x-signature": _ED_SIGNATURE_1},
        _ED_MESSAGE_1, now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        _HEX_ED25519, _ED_PUBLIC_2, {"x-signature": _ED_SIGNATURE_2},
        _ED_MESSAGE_2, now=0, tolerance_s=0,
    ) is True


def test_every_failure_is_false() -> None:
    mac = _RFC4231_MAC_2
    body = _RFC4231_DATA_2
    secret = _RFC4231_KEY_2.decode()
    good = {"x-signature": mac}
    cases = {
        "missing header": ({}, secret, body),
        "repeated header": ({"x-signature": mac, "X-Signature": mac}, secret, body),
        "empty header": ({"x-signature": ""}, secret, body),
        "bad encoding": ({"x-signature": "zz" + mac[2:]}, secret, body),
        "odd length": ({"x-signature": mac[:-1]}, secret, body),
        "wrong length": ({"x-signature": mac[:-2]}, secret, body),
        "empty secret": (good, "", body),
        "blank secret": (good, "   ", body),
        "unresolved secret": (good, "secret://00000000-0000-7000-8000-0000000000aa", body),
        "changed body": (good, secret, body + b" "),
        "not a mapping": ("not-a-mapping", secret, body),  # type: ignore[arg-type]
        "body is text": (good, secret, "what do ya want for nothing?"),  # type: ignore[arg-type]
    }
    for name, (headers, key, payload) in cases.items():
        assert verify_signed_request(
            _TEXT_HMAC, key, headers, payload, now=0, tolerance_s=0,
        ) is False, name


def test_a_stale_or_future_timestamp_is_false() -> None:
    from kazsocial.modules.security.ports import sign_request_headers

    headers = sign_request_headers(
        _TIMED, "s3cret", b"{}", message_id="m-1",
        timestamp=datetime.fromtimestamp(1000, timezone.utc),
    )
    assert verify_signed_request(_TIMED, "s3cret", headers, b"{}", now=1000, tolerance_s=300) is True
    assert verify_signed_request(
        _TIMED, "s3cret", headers, b"{}", now=1000 + 301, tolerance_s=300,
    ) is False
    assert verify_signed_request(
        _TIMED, "s3cret", headers, b"{}", now=1000 - 301, tolerance_s=300,
    ) is False
    assert verify_signed_request(_TIMED, "s3cret", headers, b"{}", now=1300, tolerance_s=300) is True
    for bad in ("", "later", " 1000", "1_000", "١٠٠٠"):
        changed = dict(headers)
        changed["x-timestamp"] = bad
        assert verify_signed_request(
            _TIMED, "s3cret", changed, b"{}", now=1000, tolerance_s=300,
        ) is False, bad
    assert verify_signed_request(
        _TIMED, "s3cret", {"x-signature": headers["x-signature"]}, b"{}",
        now=1000, tolerance_s=300,
    ) is False


_BAD_VALUES: list[object] = [
    "9" * 400, "", " ", "\t", "\x00", "١٢٣", "é", 123, None, b"raw", ["v"],
]


def test_no_header_or_secret_value_raises() -> None:
    """The contract is False for every failure, for every scheme: never a raise."""
    from dataclasses import replace

    from kazsocial.modules.security.ports import sign_request_headers

    timed = SignatureScheme(
        signature_header="x-signature",
        timestamp_header="x-timestamp",
        message_id_header="x-id",
        signed="{message_id}.{timestamp}.{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    shared = SignatureScheme(
        shared_token=True,
        signature_header="x-token",
        timestamp_header=None,
        message_id_header=None,
        signed="",
        signature_encoding=SignatureEncoding.TEXT,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    cases = [
        (
            timed,
            "s3cret",
            sign_request_headers(
                timed, "s3cret", b"{}", message_id="m-1",
                timestamp=datetime.fromtimestamp(1000, timezone.utc),
            ),
            b"{}",
        ),
        (_HEX_HMAC, _RFC4231_KEY_1.hex(), {"x-signature": _RFC4231_MAC_1}, _RFC4231_DATA_1),
        (_HEX_ED25519, _ED_PUBLIC_1, {"x-signature": _ED_SIGNATURE_1}, _ED_MESSAGE_1),
        (shared, "hook", {"x-token": "hook"}, b"anything"),
        (replace(timed, algorithm=SignatureAlgorithm.ED25519), "00" * 32,
         {"x-signature": "00" * 64, "x-timestamp": "1000", "x-id": "m-1"}, b"{}"),
    ]
    for scheme, secret, headers, body in cases:
        names = [scheme.signature_header]
        if scheme.timestamp_header is not None:
            names.append(scheme.timestamp_header)
        if scheme.message_id_header is not None:
            names.append(scheme.message_id_header)
        for name in names:
            for bad in _BAD_VALUES:
                changed = dict(headers)
                changed[name] = bad
                assert verify_signed_request(
                    scheme, secret, changed, body, now=1000, tolerance_s=300,
                ) is False, (scheme.algorithm, name, bad)
        for bad in _BAD_VALUES:
            assert verify_signed_request(
                scheme, bad, headers, body, now=1000, tolerance_s=300,
            ) is False, (scheme.algorithm, "secret", bad)


def test_a_scheme_that_proves_nothing_is_refused_at_construction() -> None:
    """A declaration whose template leaves a live header out proves nothing."""
    from dataclasses import replace

    from kazsocial.kernel.errors import ConfigError

    shared = SignatureScheme(
        shared_token=True,
        signature_header="x-token",
        timestamp_header=None,
        message_id_header=None,
        signed="",
        signature_encoding=SignatureEncoding.TEXT,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    cases = [
        # The review: a changed body was accepted with only the timestamp signed.
        ("template without the body", _TIMED, {"signed": "v0:{timestamp}"}),
        ("template with no field at all", _HEX_HMAC, {"signed": ""}),
        ("declared timestamp header not signed", _TIMED, {"signed": "{body}"}),
        ("declared message id header not signed", _HEX_HMAC,
         {"message_id_header": "x-id", "signed": "{body}"}),
        ("template timestamp with no header", _HEX_HMAC, {"signed": "{timestamp}{body}"}),
        ("template message id with no header", _HEX_HMAC, {"signed": "{message_id}{body}"}),
        ("unknown field", _HEX_HMAC, {"signed": "{body}{nonce}"}),
        ("unclosed brace", _HEX_HMAC, {"signed": "{body"}),
        ("empty signature header", _HEX_HMAC, {"signature_header": ""}),
        ("empty separator", _HEX_HMAC, {"signature_separator": ""}),
        ("empty timestamp header", _TIMED, {"timestamp_header": ""}),
        ("shared token with a timestamp", shared, {"timestamp_header": "x-timestamp"}),
        ("shared token with a message id", shared, {"message_id_header": "x-id"}),
        ("shared token with a template", shared, {"signed": "{body}"}),
    ]
    for name, base, changes in cases:
        with pytest.raises(ConfigError) as caught:
            replace(base, **changes)
        message = str(caught.value)
        assert any("\u0600" <= char <= "\u06ff" for char in message), (name, message)
        assert any("a" <= char.lower() <= "z" for char in message), (name, message)
    # The valid declarations still construct.
    assert SignatureScheme() is not None
    assert shared is not None


def test_a_shared_token_scheme() -> None:
    scheme = SignatureScheme(
        shared_token=True,
        signature_header="x-token",
        timestamp_header=None,
        message_id_header=None,
        signed="",
        signature_encoding=SignatureEncoding.TEXT,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    assert verify_signed_request(
        scheme, "hook", {"x-token": "hook"}, b"anything", now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, "hook", {"x-token": "other"}, b"", now=0, tolerance_s=0,
    ) is False
    assert verify_signed_request(scheme, "", {"x-token": ""}, b"", now=0, tolerance_s=0) is False
    assert verify_signed_request(scheme, "hook", {}, b"", now=0, tolerance_s=0) is False


def test_a_platform_is_declared_as_data() -> None:
    """The same helper reads Slack's prefixed, timestamped text signature."""
    from kazsocial.modules.security.ports import sign_request_headers

    slack = SignatureScheme(
        signature_header="X-Slack-Signature",
        timestamp_header="X-Slack-Request-Timestamp",
        message_id_header=None,
        signed="v0:{timestamp}:{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="v0=",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    headers = sign_request_headers(
        slack, "s3cret", b"{}", message_id="ignored",
        timestamp=datetime.fromtimestamp(1000, timezone.utc),
    )
    assert set(headers) == {"X-Slack-Signature", "X-Slack-Request-Timestamp"}
    assert headers["X-Slack-Signature"].startswith("v0=")
    assert verify_signed_request(slack, "s3cret", headers, b"{}", now=1000, tolerance_s=300) is True
    no_prefix = dict(headers)
    no_prefix["X-Slack-Signature"] = headers["X-Slack-Signature"].removeprefix("v0=")
    assert verify_signed_request(
        slack, "s3cret", no_prefix, b"{}", now=1000, tolerance_s=300,
    ) is False


def test_the_signer_reads_the_secret_from_the_store() -> None:
    from kazsocial.modules.security.ports import STANDARD_WEBHOOKS, sign_request_headers

    store = _Store(_RFC4231_KEY_2.decode())
    signer = HmacSha256Signer({"secrets": store, "now": 1700000000})
    assert isinstance(signer, RequestSignerPort)
    headers = sign_request_headers(
        STANDARD_WEBHOOKS, _RFC4231_KEY_2.decode(), b"{}", message_id="m-1",
        timestamp=datetime.fromtimestamp(1700000000, timezone.utc),
    )
    assert asyncio.run(
        signer.verify(_ctx(), _REF, headers, b"{}", tolerance_s=300)
    ) is True
    assert store.refs == [_REF]
    assert asyncio.run(
        signer.verify(_ctx(), _REF, headers, b"{}", tolerance_s=300)
    ) is True
    assert store.refs == [_REF, _REF]


def test_the_ed25519_public_key_is_read_through_the_store_too() -> None:
    store = _Store(_ED_PUBLIC_1)
    signer = Ed25519Signer({"secrets": store})
    headers = {"webhook-signature": "v1," + _base64(bytes.fromhex(_ED_SIGNATURE_1))}
    from kazsocial.modules.security.ports import STANDARD_WEBHOOKS

    scheme = SignatureScheme(
        algorithm=SignatureAlgorithm.ED25519,
        signature_header=STANDARD_WEBHOOKS.signature_header,
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.BASE64,
        signature_prefix="v1,",
        secret_encoding=SignatureEncoding.HEX,
        secret_prefix="",
    )
    assert asyncio.run(
        signer.verify(_ctx(), _REF, headers, b"", tolerance_s=0, scheme=scheme)
    ) is True
    assert store.refs == [_REF]


def test_a_signer_without_a_store_or_a_resolvable_secret_is_false() -> None:
    assert asyncio.run(
        HmacSha256Signer().verify(_ctx(), _REF, {}, b"", tolerance_s=0)
    ) is False
    assert asyncio.run(
        HmacSha256Signer({"secrets": _FailingStore()}).verify(_ctx(), _REF, {}, b"", tolerance_s=0)
    ) is False
    assert asyncio.run(
        HmacSha256Signer({"secrets": _Store("  ")}).verify(_ctx(), _REF, {}, b"", tolerance_s=0)
    ) is False


def test_signing_hmac_returns_headers_that_verify() -> None:
    import base64

    store = _Store(base64.b64encode(b"s3cret").decode())
    signer = HmacSha256Signer({"secrets": store, "now": 1700000000})
    stamp = datetime.fromtimestamp(1700000000, timezone.utc)
    headers = asyncio.run(
        signer.sign(_ctx(), _REF, b"{}", message_id="m-1", timestamp=stamp)
    )
    assert set(headers) == {"webhook-id", "webhook-timestamp", "webhook-signature"}
    assert asyncio.run(
        signer.verify(_ctx(), _REF, headers, b"{}", tolerance_s=300)
    ) is True
    assert asyncio.run(
        signer.verify(_ctx(), _REF, headers, b"{} ", tolerance_s=300)
    ) is False


def test_ed25519_signing_is_not_wired() -> None:
    signer = Ed25519Signer({"secrets": _Store(_ED_PUBLIC_1)})
    with pytest.raises(NotWired) as caught:
        asyncio.run(
            signer.sign(
                _ctx(), _REF, b"{}", message_id="m-1",
                timestamp=datetime.fromtimestamp(1700000000, timezone.utc),
            )
        )
    assert caught.value.option_id == "security.signing.ed25519"


def _base64(raw: bytes) -> str:
    import base64

    return base64.b64encode(raw).decode()
