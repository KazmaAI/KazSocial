"""Round 6b: the network webhook entry, signature schemes, tenancy, identity and
the database's connection errors.

The platforms here are made up. Names that the repair adds are imported inside
the test that needs them, so that each test fails on its own without it.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import sys
from abc import abstractmethod
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.ids import MemberId
from kazsocial.modules.conversations.ports import webhook_secret
from kazsocial.modules.security.ports import (
    SignatureAlgorithm,
    SignatureEncoding,
    SignatureScheme,
    verify_signed_request,
)
from kazsocial.modules.storage.ports import StorageUnavailable
from kazsocial.modules.tenancy.ports import MemberStatus, Principal, PrincipalKind

import test_gap_webhook as hooks
import test_setup_calls as setup
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_start import run

_PUBLIC = "https://hooks.example.test/webhooks/network/{key}"


# --- isolation-0: who may take grants away ------------------------------------


async def _grants(s, ctx, member_id) -> int:
    return len(await s.roles.grants_of(ctx, Principal(PrincipalKind.MEMBER, member_id)))


def test_an_administrator_cannot_remove_or_suspend_the_owner(ready) -> None:
    async def scenario() -> None:
        s = setup._stores(ready)
        _, ctx, owner = await setup._organisation(s)
        first = MemberId(owner.actor.id)
        admin = await setup._member(s, owner, "admin")
        acting = setup._as(ctx, admin.id)
        for status in (MemberStatus.REMOVED, MemberStatus.SUSPENDED):
            with pytest.raises(NotPermitted):
                await s.members.set_member_status(acting, first, status, "x")
        assert await _grants(s, ctx, first) == 1
        assert await setup._may(ready, ctx, first, "tenant.delete")
        # The owner may take an administrator away, and may leave by themself.
        await s.members.set_member_status(owner, admin.id, MemberStatus.SUSPENDED, "x")
        await s.members.set_member_status(owner, admin.id, MemberStatus.REMOVED, "x")
        other = await setup._member(s, owner, "owner")
        await s.members.set_member_status(owner, first, MemberStatus.REMOVED, "x")
        assert await _grants(s, ctx, first) == 0 and await _grants(s, ctx, other.id) == 1

    run(scenario())


def test_a_right_that_ends_cannot_take_away_one_that_does_not(ready) -> None:
    async def scenario() -> None:
        s = setup._stores(ready)
        _, ctx, owner = await setup._organisation(s)
        lasting = await setup._member(s, owner, "admin")
        brief = await setup._member(s, owner)
        await setup._grant(
            s, owner, brief.id, (await s.roles.role_by_key(ctx, "admin")).id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
        acting = setup._as(ctx, brief.id)
        held = (await s.roles.grants_of(
            ctx, Principal(PrincipalKind.MEMBER, lasting.id)))[0]
        with pytest.raises(NotPermitted):
            await s.roles.revoke(acting, held.id)
        with pytest.raises(NotPermitted):
            await s.members.set_member_status(acting, lasting.id, MemberStatus.REMOVED, "x")
        assert await _grants(s, ctx, lasting.id) == 1

    run(scenario())


# --- isolation-4: two addresses are not one person ------------------------------


@pytest.mark.parametrize(("held", "other"), [
    ("info@strasse-{tag}.test", "info@straße-{tag}.test"),
    ("على-{tag}@example.test", "علي-{tag}@example.test"),
])
def test_a_lookalike_address_is_not_the_same_person(ready, held, other) -> None:
    async def scenario() -> None:
        s = setup._stores(ready)
        tag = uuid4().hex[:8]
        first, second = held.format(tag=tag), other.format(tag=tag)
        await s.users.create_user(first, "lee", Locale.EN)
        assert await s.users.find_by_email(second) is None
        assert (await s.users.find_by_email(first.upper())) is not None
        with pytest.raises(PolicyRefused) as refused:
            await setup._organisation(s, email=second)
        # Its own refusal: "already there" would send the operator to the short name.
        assert refused.value.policy_id == "tenancy.lookalike_address"
        assert second not in str(refused.value)
        assert await ready.migrator.fetch_text(
            "select count(*)::text from members m join users u on u.id = m.user_id "
            f"where u.email = '{first}'") == "0"

    run(scenario())


# --- isolation-2: no part of the connection string in an error -----------------


@pytest.mark.parametrize(("dsn", "hidden"), [
    ("postgresql://kazsocial_app:pa%ss@db/kazsocial", "pa%ss"),
    ("host=127.0.0.1 port=1 password=my hunter2", "hunter2"),
    ("postgresql://kazsocial_app:first@zzsecondzz@127.0.0.1:1/kazsocial", "zzsecondzz"),
])
def test_a_connection_error_quotes_nothing_of_the_string(dsn, hidden) -> None:
    from kazsocial.modules.storage.adapters.postgres import _open

    class Vault:
        async def reveal_connection(self, ref):
            del ref
            return dsn

    with pytest.raises(StorageUnavailable) as raised:
        run(_open({"dsn_ref": f"secret://{uuid4()}", "secrets": Vault()}))
    assert hidden not in str(raised.value)


# --- modules-11: a signature over the address, and other digests ---------------


def _scheme(algorithm, signed="{body}", **more) -> SignatureScheme:
    return SignatureScheme(
        algorithm=algorithm, **more, signature_header="x-made", timestamp_header=None,
        message_id_header=None, signed=signed, signature_encoding=SignatureEncoding.BASE64,
        signature_prefix="", secret_encoding=SignatureEncoding.TEXT, secret_prefix="",
    )


def _mac(digest, secret: str, message: bytes) -> str:
    return base64.b64encode(hmac.new(secret.encode(), message, digest).digest()).decode()


@pytest.mark.parametrize(("name", "digest"), [
    ("SHA1", hashlib.sha1), ("SHA512", hashlib.sha512),
])
def test_the_core_verifies_other_digests(name, digest) -> None:
    from kazsocial.modules.security.ports import SignatureDigest

    scheme = _scheme(SignatureAlgorithm.HMAC_SHA256, digest=getattr(SignatureDigest, name))
    good = {"x-made": _mac(digest, "made", b"body")}
    assert verify_signed_request(scheme, "made", good, b"body", now=0, tolerance_s=0) is True
    assert verify_signed_request(scheme, "made", good, b"bodx", now=0, tolerance_s=0) is False


def test_an_unknown_declaration_is_refused() -> None:
    with pytest.raises(ConfigError):
        _scheme("md5")
    with pytest.raises(ConfigError):
        _scheme(SignatureAlgorithm.HMAC_SHA256, digest="md5")
    with pytest.raises(ConfigError):
        replace(_scheme(SignatureAlgorithm.HMAC_SHA256), signature_encoding="rot13")


def test_a_signature_over_the_address_needs_the_address_the_core_knows() -> None:
    from kazsocial.modules.security.ports import addressed_as

    scheme = _scheme(SignatureAlgorithm.HMAC_SHA256, "{url}{body}")
    good = {"x-made": _mac(hashlib.sha256, "made", b"https://a.example.test/hbody")}

    def verify(headers) -> bool:
        return verify_signed_request(scheme, "made", headers, b"body", now=0, tolerance_s=0)

    assert verify(good) is False
    assert verify({**good, "host": "a.example.test", "x-url": "https://a.example.test/h"}) is False
    with addressed_as("https://a.example.test/h"):
        assert verify(good) is True
    with addressed_as("https://b.example.test/h"):
        assert verify(good) is False


@pytest.mark.parametrize("template", [
    "http://hooks.example.test/{key}", "https://hooks.example.test/webhooks",
    "https://user@hooks.example.test/{key}", "https://{key}.example.test/x",
    "https://hooks.example.test/{key}?a=1", "https://hooks.example.test/{key}/{key}",
])
def test_a_public_address_that_is_not_one_stops_the_start(template) -> None:
    from kazsocial.kernel.webhooks import check_address_template

    with pytest.raises(ConfigError):
        check_address_template(template)
    check_address_template(_PUBLIC)


class _Addressed(hooks._Platform):
    """Signs the address and the body."""

    async def verify_webhook(self, headers, body) -> bool:
        return verify_signed_request(
            _scheme(SignatureAlgorithm.HMAC_SHA256, "{url}{body}"),
            webhook_secret(self.config), headers, body, now=0, tolerance_s=0,
        )


async def _world(ready, adapter_class, public: str | None = None):
    world = await hooks._platform(ready, ("one", "made-secret"))
    adapter = adapter_class()
    adapter.config = world.adapter.config
    adapter.names = world.adapter.names
    world.adapter = world.host._registry.adapter = adapter
    if public is not None:
        world.host._webhook_url = public
    world.key = await hooks._address(world, "one")
    return world


def test_the_webhook_entry_gives_the_verifier_its_own_address(ready) -> None:
    async def scenario() -> None:
        world = await _world(ready, _Addressed, _PUBLIC)
        body = hooks._body(("one", "u1"))
        url = _PUBLIC.replace("{key}", world.key)

        async def post(signed_url: str, extra: dict) -> int:
            headers = {
                "x-made": _mac(hashlib.sha256, "made-secret", signed_url.encode() + body),
                **extra,
            }
            reply = await world.host.receive_webhook(world.key, "POST", {}, headers, body)
            return reply.status

        forged = "https://evil.example.test/x"
        assert await post(forged, {"host": "evil.example.test", "x-forwarded-host": forged}) == 401
        assert await hooks._stored(ready, world, "u1") == 0
        assert await post(url, {}) == 200
        assert await hooks._stored(ready, world, "u1") == 1
        world.host._webhook_url = None
        assert await post(url, {}) == 401

    run(scenario())


# --- modules-10: a challenge in the body, and words in the answer ---------------


def _sent(body: dict, secret: str = "made-secret"):
    raw = json.dumps(body).encode()
    return hooks._signed(secret, raw), raw


async def _post(world, headers, raw):
    return await world.host.receive_webhook(world.key, "POST", {}, headers, raw)


def test_a_signed_body_challenge_is_answered_and_an_unsigned_one_is_not(ready) -> None:
    from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer

    class Challenged(hooks._Platform):
        WEBHOOK_CHALLENGE = BodyChallenge(when={"type": "url_verification"}, echo="challenge")
        WEBHOOK_ANSWER = DeliveryAnswer("success")

    async def scenario() -> None:
        world = await _world(ready, Challenged)
        asked = {"type": "url_verification", "challenge": "made-echo"}
        answer = await _post(world, *_sent(asked))
        assert (answer.status, answer.body) == (200, b"made-echo")
        forged = await _post(world, *_sent(asked, "another"))
        assert (forged.status, forged.body) == (401, b"refused")
        delivery = [{"account": "one", "id": "w1"}]
        taken = await _post(world, *_sent(delivery))
        assert (taken.status, taken.body, taken.taken) == (200, b"success", 1)
        assert taken.headers["content-type"].startswith("text/plain")
        assert (await _post(world, *_sent(delivery, "another"))).body == b"refused"

    run(scenario())


def test_a_token_in_the_body_is_the_proof_where_nothing_is_signed(ready) -> None:
    from kazsocial.kernel.webhooks import BodyChallenge

    class Tokened(hooks._Platform):
        WEBHOOK_CHALLENGE = BodyChallenge(
            when={"type": "confirm"}, words="made-words", answer_field="answer",
            token_field="token")

    async def scenario() -> None:
        world = await _world(ready, Tokened)

        async def ask(token) -> tuple[int, bytes]:
            raw = json.dumps({"type": "confirm", "token": token}).encode()
            answer = await _post(world, {}, raw)
            return answer.status, answer.body

        assert (await ask("made-token"))[0] == 401
        await hooks._with_token(world, "one", "made-token")
        for wrong in ("other", "", 7, None, "made-tokeñ"):
            assert (await ask(wrong))[0] == 401, wrong
        status, body = await ask("made-token")
        assert status == 200 and json.loads(body) == {"answer": "made-words"}

    run(scenario())


def test_a_challenge_marked_by_a_header_is_answered_only_with_its_proof(ready) -> None:
    from kazsocial.kernel.webhooks import BodyChallenge

    class Marked(hooks._Platform):
        WEBHOOK_CHALLENGE = BodyChallenge(
            when_header={"X-Made-Type": "verification"}, echo="challenge")

    async def scenario() -> None:
        world = await _world(ready, Marked)
        # Nothing in the body says what it is: the request's header does.
        asked = {"challenge": "made-echo", "subscription": {"id": "made"}}
        headers, raw = _sent(asked)
        marked = {**headers, "x-made-type": "verification"}
        answer = await _post(world, marked, raw)
        assert (answer.status, answer.body) == (200, b"made-echo")
        forged, raw_forged = _sent(asked, "another")
        refused = await _post(world, {**forged, "x-made-type": "verification"}, raw_forged)
        assert (refused.status, refused.body) == (401, b"refused")
        # Without the marker the same body is a delivery, not a challenge.
        delivery = [{"account": "one", "id": "h1"}]
        sent, raw_delivery = _sent(delivery)
        taken = await _post(world, {**sent, "x-made-type": "notification"}, raw_delivery)
        assert (taken.status, taken.taken) == (200, 1)

    run(scenario())


@pytest.mark.parametrize("bad", [
    {}, {"when_header": {}}, {"when_header": {"x-type": ""}}, {"when_header": {"": "v"}},
    {"when_header": {"x-type": 1}}, {"when_header": {"X-Type": "a", "x-type": "b"}},
])
def test_a_challenge_needs_a_marker_it_can_be_known_by(bad) -> None:
    from kazsocial.kernel.webhooks import BodyChallenge

    BodyChallenge(when_header={"x-type": "verification"}, echo="challenge")
    with pytest.raises(ConfigError):
        BodyChallenge(echo="challenge", **bad)


def test_a_declaration_the_core_does_not_know_refuses(ready) -> None:
    class Odd(hooks._Platform):
        WEBHOOK_CHALLENGE = {"echo": "challenge"}

    async def scenario() -> None:
        world = await _world(ready, Odd)
        answer = await _post(world, *_sent([{"account": "one", "id": "o1"}]))
        assert answer.status == 401
        assert await hooks._stored(ready, world, "o1") == 0

    run(scenario())


def test_a_challenge_that_proves_nothing_cannot_be_declared() -> None:
    from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer

    for bad in (
        {"when": {}, "echo": "challenge"}, {"when": {"type": "x"}},
        {"when": {"type": "x"}, "echo": "a", "words": "b"},
    ):
        with pytest.raises(ConfigError):
            BodyChallenge(**bad)
    with pytest.raises(ConfigError):
        DeliveryAnswer("ok", content_type="text/html")


def test_a_staff_channels_delivery_answer_is_the_words_it_declares() -> None:
    from kazsocial.kernel.webhooks import DeliveryAnswer
    from kazsocial.modules.channels.services.service import ChannelService

    class Store:
        async def route(self, key):
            del key
            return uuid4(), SimpleNamespace()

    class Desk:
        async def verified(self, ctx, headers, body):
            return True

        async def handshake(self, headers, query, body):
            return None

        async def receive(self, ctx, headers, body):
            return True

        def delivery_answer(self):
            return DeliveryAnswer("success")

    class Desks:
        async def for_connection(self, ctx, connection):
            return Desk()

    service = ChannelService(Store(), None, None, {}, desks=Desks())
    reply = run(service.receive_webhook("key", {}, {}, b"{}"))
    assert (reply.status, reply.body) == (200, b"success")


# --- modules-8 and modules-9: what the check says about a fixture ---------------


def _checked(monkeypatch, verifier, fixture: dict, parser=None) -> list[str]:
    """The check's codes for a made-up verifier and its signed webhook."""
    from kazsocial.options import gates

    package = f"made_r6b_{uuid4().hex[:8]}"
    fixtures = ModuleType(f"{package}.fixtures")
    fixtures.SIGNED_WEBHOOK = fixture
    monkeypatch.setitem(sys.modules, f"{package}.fixtures", fixtures)

    class Adapter:
        def __init__(self) -> None:
            self.config: dict = {"now": 1_700_000_000}

        async def verify_webhook(self, headers, body) -> bool:
            return verifier(self.config, headers, body)

    if parser is not None:
        async def receive(self, headers, body):
            return parser(self.config, headers, body)

        Adapter.receive = receive
    Adapter.__module__ = f"{package}.adapters.made"
    loop = asyncio.new_event_loop()
    try:
        found = gates._signed_webhook_problems(
            loop, Adapter().verify_webhook, "made", Adapter)
    finally:
        loop.close()
    return [getattr(item, "code", str(item)) for item in found]


def _timed(signed: str = "{timestamp}.{body}") -> SignatureScheme:
    return SignatureScheme(
        signature_header="x-made", timestamp_header="x-time", message_id_header=None,
        signed=signed, signature_encoding=SignatureEncoding.BASE64, signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT, secret_prefix="",
    )


def _fixture(timestamp: str, header: str, url: str = "") -> dict:
    signed = f"{header}.".encode() + b"{}"
    message = url.encode() + signed
    return {
        "secret": "made-secret", "body": b"{}", "timestamp": timestamp,
        "headers": {"x-time": header, "x-made": _mac(hashlib.sha256, "made-secret", message)},
        **({"url": url} if url else {}),
    }


def _with_get(config, headers, body) -> bool:
    import time

    return verify_signed_request(
        _timed(), webhook_secret(config), headers, body,
        now=config.get("now", time.time()), tolerance_s=300)


def test_a_fixture_clock_in_milliseconds_or_words_is_named(monkeypatch) -> None:
    good = _fixture("1700000000", "1700000000")
    assert _checked(monkeypatch, _with_get, good) == []
    for wrong in ("1700000000000", "2023-11-14T22:13:20Z"):
        found = _checked(monkeypatch, _with_get, _fixture(wrong, "1700000000"))
        assert found == ["timestamp_is_not_epoch_seconds"], wrong


def test_a_verifier_that_needs_the_checks_clock_is_named(monkeypatch) -> None:
    def only_in_the_check(config, headers, body) -> bool:
        return verify_signed_request(
            _timed(), webhook_secret(config), headers, body,
            now=config["now"], tolerance_s=300)

    found = _checked(monkeypatch, only_in_the_check, _fixture("1700000000", "1700000000"))
    assert found == ["reads_a_setting_only_the_check_has"]


def test_the_check_gives_a_fixtures_address_to_the_verifier(monkeypatch) -> None:
    def addressed(config, headers, body) -> bool:
        scheme = _timed("{url}{timestamp}.{body}")
        return verify_signed_request(
            scheme, webhook_secret(config), headers, body,
            now=config.get("now", 1_700_000_000), tolerance_s=300)

    url = "https://hooks.example.test/webhooks/network/made"
    assert _checked(monkeypatch, addressed, _fixture("1700000000", "1700000000", url)) == []


def test_a_verifier_that_swallows_the_missing_setting_is_named(monkeypatch) -> None:
    def swallows(config, headers, body) -> bool:
        try:
            return verify_signed_request(
                _timed(), webhook_secret(config), headers, body,
                now=config["now"], tolerance_s=300)
        except Exception:
            return False

    found = _checked(monkeypatch, swallows, _fixture("1700000000", "1700000000"))
    assert found == ["reads_a_setting_only_the_check_has"]


def test_a_parsers_own_refusal_is_not_blamed_on_the_checks_settings(monkeypatch) -> None:
    def refuses(config, headers, body):
        raise PolicyRefused("Made up. وهمي.", policy_id="made.refusal")

    def needs_the_clock(config, headers, body):
        return (config["now"],)

    good = _fixture("1700000000", "1700000000")
    assert _checked(monkeypatch, _with_get, good, refuses) == []
    assert _checked(monkeypatch, _with_get, good, needs_the_clock) == [
        "reads_a_setting_only_the_check_has"]


def test_an_address_the_scheme_does_not_sign_is_named(monkeypatch) -> None:
    fixture = _fixture("1700000000", "1700000000")
    fixture["url"] = "https://hooks.example.test/webhooks/network/made"
    assert _checked(monkeypatch, _with_get, fixture) == ["accepted_a_webhook_for_another_address"]


def test_the_check_names_a_webhook_need_of_the_wrong_type() -> None:
    from kazsocial.options.model import Area, Option, Status
    from kazsocial.kernel.base import Adapter, Port, pure
    from kazsocial.options import gates

    class SamplePort(Port):
        @pure
        @abstractmethod
        async def verify_webhook(self, headers, body):
            """A signature check."""

    class Odd(Adapter, SamplePort):
        option_id = "core.sample"
        WEBHOOK_ANSWER = "success"

        async def verify_webhook(self, headers, body):
            del headers, body
            return False

    opt = Option(
        "core.sample", Area.CORE, Bilingual("a", "ا"), f"py:{__name__}:Odd", Status.WIRED)
    found = gates.stub_problems([Odd], {"core.sample": opt})
    assert "webhook_need_unknown" in [getattr(item, "code", "") for item in found]


# --- modules-9 and modules-14: what the guides tell an author -------------------


@pytest.mark.parametrize("name", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_guides_send_an_author_the_way_that_works_at_run_time(name) -> None:
    text = (Path(__file__).resolve().parents[1] / "docs" / name).read_text(encoding="utf-8")
    assert 'self.config.get("now", time.time())' in text
    assert "adapter registry you build and pass as `registry`" not in text
    assert "network_webhook_url" in text and "BodyChallenge" in text
    assert "with addressed_as(url):" in text and "when_header" in text
