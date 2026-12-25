"""What a stranger's platform needs without a change to the core.

Deletions a platform only tells when asked, a module's own job, and proofs by
public key and signed token. Every name here is made up.
"""

from __future__ import annotations

import asyncio
import base64
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel import callguard
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import CredentialsRefused, NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.jobs import Job, JobRun
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, DeletionKind, EventEffect, NetworkDeletion,
    NetworkId,
)
from kazsocial.modules.runtime.services.deletions import ask_deletions
from kazsocial.modules.runtime.services.jobs import OwnSecrets, confined
from kazsocial.modules.security.ports import (
    PublicKeyAlgorithm, SignatureEncoding, SignatureScheme, TokenAlgorithm, TokenScheme,
    keys_as, verify_signed_request,
)

run = asyncio.run
NOW = 1_800_000_000


def _ctx():
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="strangers")


def _account(status=AccountStatus.CONNECTED, closed=False, network="river.network"):
    return ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=WorkspaceId(uuid4()),
        network=NetworkId(network), external_id=str(uuid4()), handle="made-up", status=status,
        connected_at=datetime(2026, 1, 1, tzinfo=timezone.utc), closed=closed,
    )


# --- deletions that are only told when asked ---------------------------------


class _Store:
    def __init__(self, *accounts):
        self._accounts = accounts
        self.marks: dict = {}
        self.events: list = []

    async def accounts(self, ctx, workspace_id, network):
        return self._accounts

    async def intake_cursor(self, ctx, account_id, stream):
        assert stream == "deletions"
        return self.marks.get(account_id)

    async def advance_intake(self, ctx, cursor, interactions, **kept):
        assert interactions == ()
        self.marks[cursor.account_id] = cursor
        self.events.extend((cursor.account_id, event) for event in kept["events"])


class _Network:
    def __init__(self, answers):
        self.answers = answers
        self.asked: list = []

    async def deletions(self, ctx, account_id, since):
        self.asked.append((account_id, since))
        answer = self.answers.get(account_id, ())
        if isinstance(answer, Exception):
            raise answer
        return answer


def _ask(store, adapter, **extra):
    async def usable(account):
        return account.status is AccountStatus.CONNECTED

    async def refused(account, exc):
        extra.setdefault("refused", []).append(account.id)

    at = datetime.fromtimestamp(NOW, timezone.utc)
    return run(ask_deletions(
        _ctx(), store, {"river.network": adapter}.get, usable=usable, refused=refused,
        clock=lambda: at, after=extra.get("after", "")))


def test_what_is_told_goes_the_way_of_a_webhook_deletion_and_moves_the_mark() -> None:
    account = _account()
    when = datetime(2026, 2, 2, tzinfo=timezone.utc)
    store = _Store(account)
    adapter = _Network({account.id: (
        NetworkDeletion(DeletionKind.CONTENT, "post-1", when),
        NetworkDeletion(DeletionKind.PERSON, "person-1", when),
    )})
    assert _ask(store, adapter) == ""
    told = [(e.effect, e.external_id, e.external_user_id) for _, e in store.events]
    assert told == [
        (EventEffect.DELETES, "post-1", ""), (EventEffect.DELETES_PERSON, "", "person-1")]
    assert adapter.asked == [(account.id, account.connected_at)]
    mark = datetime.fromisoformat(store.marks[account.id].cursor)
    assert mark <= datetime.fromtimestamp(NOW, timezone.utc)
    _ask(store, adapter)
    assert adapter.asked[1][1] == mark


@pytest.mark.parametrize("fault", [TimeoutError(), ValueError("made up"), NotWired("river.network")])
def test_a_read_that_fails_is_no_deletion_and_moves_no_mark(fault) -> None:
    broken, fine = _account(), _account()
    store = _Store(broken, fine)
    adapter = _Network({broken.id: fault})
    _ask(store, adapter)
    assert broken.id not in store.marks and fine.id in store.marks
    assert store.events == []


def test_closed_and_unusable_accounts_are_not_asked() -> None:
    store = _Store(_account(closed=True), _account(AccountStatus.DISCONNECTED))
    adapter = _Network({})
    _ask(store, adapter)
    assert adapter.asked == []


def test_a_refused_sign_in_is_told_and_moves_no_mark() -> None:
    account = _account()
    store = _Store(account)
    _ask(store, _Network({account.id: CredentialsRefused("made up")}))
    assert account.id not in store.marks


# --- a module's own job ------------------------------------------------------


def test_a_strangers_job_gets_its_own_parts_and_cannot_send() -> None:
    seen = {}

    async def step(ctx, job_run):
        seen.update(job_run.parts)
        guard = callguard.current()
        guard.departs("GET", "https://river.example/x", {}, None)
        with pytest.raises(RefusedBeforeEffect):
            guard.departs("POST", "https://river.example/x", {}, b"{}")
        job_run.bookmark = "2"

    job = confined(Job("river.tidy", 600, step), lambda: {"adapters": {}})
    job_run = JobRun({"database": "db", "channels": "not yours"}, "1")
    run(job.step(_ctx(), job_run))
    assert seen == {"database": "db", "adapters": {}}
    assert job_run.bookmark == "2"
    assert callguard.current() is None


class _Vault:
    def __init__(self):
        self.purposes, self.values = {}, {}

    async def put(self, ctx, name, value, *, purpose):
        ref = SimpleNamespace(id=uuid4())
        self.purposes[ref.id], self.values[ref.id] = purpose, value
        return ref

    async def describe(self, ctx, ref):
        return SimpleNamespace(purpose=self.purposes[ref.id])

    async def resolve(self, ctx, ref):
        return self.values[ref.id]

    async def delete(self, ctx, ref):
        del self.values[ref.id]


def test_a_job_reads_only_secrets_of_its_own_module() -> None:
    vault, ctx = _Vault(), _ctx()
    mine = OwnSecrets(vault, ("river.",))
    other = run(vault.put(ctx, "n", "theirs", purpose="x.token"))
    own = run(mine.put(ctx, "n", "mine", purpose="river.token"))
    assert run(mine.resolve(ctx, own)) == "mine"
    for call in (mine.resolve(ctx, other), mine.delete(ctx, other),
                 mine.put(ctx, "n", "v", purpose="x.token")):
        with pytest.raises(Exception) as caught:
            run(call)
        assert caught.type.__name__ == "NotPermitted"


# --- proofs ------------------------------------------------------------------


def _pem(private):
    from cryptography.hazmat.primitives import serialization

    return private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def _scheme(algorithm, **extra):
    return SignatureScheme(
        algorithm=algorithm, signature_header="x-sig", timestamp_header=None,
        message_id_header=None, signed="{body}", signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT, secret_prefix="", **extra)


def _proves(scheme, key, signature, body=b"hello"):
    headers = {"x-sig": base64.b64encode(signature).decode()}
    return verify_signed_request(scheme, key, headers, body, now=NOW, tolerance_s=300)


@pytest.mark.parametrize("algorithm", [
    PublicKeyAlgorithm.RSA_PKCS1V15, PublicKeyAlgorithm.RSA_PSS])
def test_an_rsa_signature_is_proved(algorithm) -> None:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pad = padding.PKCS1v15() if algorithm is PublicKeyAlgorithm.RSA_PKCS1V15 else padding.PSS(
        padding.MGF1(hashes.SHA256()), padding.PSS.DIGEST_LENGTH)
    signature = private.sign(b"hello", pad, hashes.SHA256())
    scheme = _scheme(algorithm)
    assert _proves(scheme, _pem(private), signature) is True
    assert _proves(scheme, _pem(private), signature, b"hello ") is False
    assert _proves(scheme, "not a key", signature) is False
    assert _proves(scheme, _pem(private), signature[:-1]) is False


@pytest.mark.parametrize("raw", [False, True])
def test_an_ecdsa_signature_is_proved_in_both_forms(raw) -> None:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    private = ec.generate_private_key(ec.SECP256R1())
    signature = private.sign(b"hello", ec.ECDSA(hashes.SHA256()))
    if raw:
        r, s = decode_dss_signature(signature)
        signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    scheme = _scheme(PublicKeyAlgorithm.ECDSA_P256, ecdsa_raw=raw)
    assert _proves(scheme, _pem(private), signature) is True
    assert _proves(scheme, _pem(private), signature, b"other") is False
    other = ec.generate_private_key(ec.SECP384R1())
    assert _proves(scheme, _pem(other), signature) is False


def _b64(data) -> str:
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _token(private, claims, header=None):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    head = header or {"alg": "RS256", "kid": "k1"}
    signed = f"{_b64(head)}.{_b64(claims)}"
    signature = private.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signed}.{_b64(signature)}"


def test_a_signed_token_is_proved_and_every_unproved_one_is_false() -> None:
    from cryptography.hazmat.primitives.asymmetric import rsa

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private.public_key().public_numbers()
    keys = json.dumps({"keys": [{
        "kty": "RSA", "kid": "k1",
        "n": _b64(numbers.n.to_bytes(256, "big")), "e": _b64(numbers.e.to_bytes(3, "big")),
    }]})
    scheme = TokenScheme(
        algorithm=TokenAlgorithm.RS256, keys_url="https://river.example/keys",
        issuer="https://river.example")
    good = {"iss": "https://river.example", "aud": "app-1", "exp": NOW + 60}

    def proves(token, audience="app-1", held=keys):
        with keys_as(held):
            return verify_signed_request(
                scheme, audience, {"Authorization": f"Bearer {token}"}, b"{}",
                now=NOW, tolerance_s=30)

    assert proves(_token(private, good)) is True
    assert proves(_token(private, {**good, "aud": ["x", "app-1"]})) is True
    for claims in (
        {**good, "exp": NOW - 31}, {**good, "iss": "https://other.example"},
        {**good, "aud": "app-2"}, {**good, "nbf": NOW + 31},
        {k: v for k, v in good.items() if k != "exp"},
    ):
        assert proves(_token(private, claims)) is False
    for head in ({"alg": "none"}, {"alg": "HS256", "kid": "k1"}, {"alg": "RS256", "kid": "k2"},
                 {"alg": "RS256", "kid": "k1", "crit": ["x"]}):
        assert proves(_token(private, good, head)) is False
    for token in ("", "a.b", "a.b.c", _token(private, good)[:-2], "a" * 20_000):
        assert proves(token) is False
    assert proves(_token(private, good), held="") is False
    assert proves(_token(private, good), held="not json") is False
    assert proves(_token(private, good), audience="") is False


def test_a_token_scheme_that_proves_nothing_is_refused() -> None:
    from kazsocial.kernel.errors import ConfigError

    for url, issuer in (("http://river.example/keys", "i"), ("https://river.example/keys", "")):
        with pytest.raises(ConfigError):
            TokenScheme(algorithm=TokenAlgorithm.ES256, keys_url=url, issuer=issuer)


def test_the_key_set_is_fetched_once_and_again_only_after_a_while() -> None:
    from kazsocial.modules.security.ports import signing_keys

    scheme = TokenScheme(
        algorithm=TokenAlgorithm.RS256, keys_url="https://river.example/keys", issuer="i")

    class Http:
        asked = 0

        async def request(self, ctx, request):
            Http.asked += 1
            assert request.method == "GET" and request.url == scheme.keys_url
            return SimpleNamespace(status=200, body=b'{"keys": []}')

    http, at = Http(), [1000.0]

    def fetch(again=False):
        return run(signing_keys(_ctx(), http, scheme, again=again, clock=lambda: at[0]))

    assert fetch() == '{"keys": []}'
    fetch()
    fetch(again=True)
    assert Http.asked == 1
    at[0] += 301
    fetch()
    assert Http.asked == 1
    fetch(again=True)
    assert Http.asked == 2
    at[0] += 3601
    fetch()
    assert Http.asked == 3


def test_a_module_fixture_signs_with_a_made_up_key_without_a_signing_library() -> None:
    from kazsocial.modules.security.ports import (
        SignatureAlgorithm, fixture_public_key, fixture_signature, verify_signed_request,
    )

    seed = bytes(range(32)).hex()
    scheme = SignatureScheme(
        algorithm=SignatureAlgorithm.ED25519, signature_header="x-signature",
        timestamp_header=None, message_id_header=None, signed="{body}",
        signature_encoding=SignatureEncoding.HEX, signature_prefix="",
        secret_encoding=SignatureEncoding.HEX, secret_prefix="",
    )
    public = fixture_public_key(SignatureAlgorithm.ED25519, seed)
    signature = fixture_signature(SignatureAlgorithm.ED25519, seed, b"made up")
    headers = {"x-signature": signature.hex()}
    assert verify_signed_request(scheme, public, headers, b"made up", now=0, tolerance_s=0)
    assert not verify_signed_request(scheme, public, headers, b"made up!", now=0, tolerance_s=0)


@pytest.mark.parametrize("algorithm,kind", [
    ("rsa_pkcs1v15", "rsa"), ("rsa_pss", "rsa"), ("ecdsa_p256", "ec"),
])
def test_a_fixture_signs_with_a_made_up_pem_key(algorithm: str, kind: str) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec, rsa

    from kazsocial.modules.security.ports import (
        fixture_public_key, fixture_signature, verify_signed_request,
    )

    key = (rsa.generate_private_key(65537, 2048) if kind == "rsa"
           else ec.generate_private_key(ec.SECP256R1()))
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()).decode()
    scheme = SignatureScheme(
        algorithm=PublicKeyAlgorithm(algorithm), signature_header="x-signature",
        timestamp_header=None, message_id_header=None, signed="{body}",
        signature_encoding=SignatureEncoding.HEX, signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT, secret_prefix="",
    )
    headers = {"x-signature": fixture_signature(algorithm, pem, b"made up").hex()}
    public = fixture_public_key(algorithm, pem)
    assert verify_signed_request(scheme, public, headers, b"made up", now=0, tolerance_s=0)
