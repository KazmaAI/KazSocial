"""The module's own checks. No socket is opened."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.loader import find_modules
from kazsocial.kernel.registry import registries_at_start
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from kazsocial_discord_channel.adapters.channel import DiscordChannel
from kazsocial_discord_channel.checks import empty_secret_refused, parse_custom_id
from kazsocial_discord_channel.links import LinkCodes, hash_code
from kazsocial_discord_channel.simulator import DiscordChannelSimulator

_SEED = bytes(range(32))
_TIMESTAMP = "1700000000"
_PRIVATE = Ed25519PrivateKey.from_private_bytes(_SEED)
_PUBLIC_HEX = _PRIVATE.public_key().public_bytes_raw().hex()


def _signed(body: bytes, timestamp: str = _TIMESTAMP) -> tuple[dict[str, str], bytes, str]:
    signature = _PRIVATE.sign(timestamp.encode("utf-8") + body)
    headers = {
        "X-Signature-Ed25519": signature.hex(),
        "X-Signature-Timestamp": timestamp,
    }
    return headers, body, _PUBLIC_HEX


class SimulatorHttp:
    """An HttpClientPort whose other end is the in-process simulator."""

    def __init__(self, simulator: DiscordChannelSimulator) -> None:
        self.simulator = simulator
        self.calls: list[object] = []

    async def request(self, ctx: object, request: object) -> object:
        del ctx
        self.calls.append(request)
        return self.simulator.receive(request)


def _card(version: str = "1", draft: str = "draft-1") -> object:
    from kazsocial.modules.channels.ports import Button, OutgoingCard

    return OutgoingCard(
        title="Approve a draft",
        body="made-up draft text",
        buttons=(
            Button("Approve", f"kazsocial:{draft}:{version}:approve"),
            Button("Reject", f"kazsocial:{draft}:{version}:reject"),
        ),
    )


class _Stored:
    """Stands in for the database: one organisation's stored settings."""

    def __init__(self, values: dict[str, object]) -> None:
        self.values = values

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        values = self.values

        class _Session:
            async def fetch_value(self, sql: str, args: tuple) -> object:
                del sql
                return json.dumps(values[args[1]]) if args[1] in values else None

        return await work(_Session())  # type: ignore[operator]


def _settings(values: dict[str, object] | None = None) -> object:
    """The real reader over a stand-in database, as the runtime would scope it."""
    modules = find_modules()
    return OrganisationSettings(
        {"database": _Stored({} if values is None else values), "modules": modules, "module_id": "discord.channel"},
        registries=registries_at_start(modules),
    )


_ORGANISATION = SimpleNamespace(tenant_id=uuid4())


def test_an_empty_secret_is_refused() -> None:
    assert empty_secret_refused("") is True
    adapter = DiscordChannel()
    assert asyncio.run(adapter.verify_webhook({}, b"", "  ")) is False
    assert asyncio.run(adapter.verify_webhook({}, b"", "secret://not-resolved")) is False


def test_a_missing_header_is_refused() -> None:
    adapter = DiscordChannel()
    assert asyncio.run(adapter.verify_webhook({}, b"{}", _PUBLIC_HEX)) is False
    assert asyncio.run(
        adapter.verify_webhook({"X-Signature-Ed25519": "00"}, b"{}", _PUBLIC_HEX)
    ) is False


def test_bad_hex_and_wrong_lengths_are_refused() -> None:
    adapter = DiscordChannel({"now": int(_TIMESTAMP)})
    headers, body, _ = _signed(b"{}")
    assert asyncio.run(adapter.verify_webhook(headers, body, "zz")) is False
    assert asyncio.run(adapter.verify_webhook(headers, body, "00")) is False
    assert asyncio.run(adapter.verify_webhook(headers, body, "")) is False


def test_a_real_signature_is_accepted_and_a_tampered_body_is_not() -> None:
    adapter = DiscordChannel({"now": int(_TIMESTAMP)})
    headers, body, key = _signed(b'{"type": 1}')
    assert asyncio.run(adapter.verify_webhook(headers, body, key)) is True
    assert asyncio.run(adapter.verify_webhook(headers, body + b" ", key)) is False
    changed = dict(headers)
    changed["X-Signature-Timestamp"] = "1700000001"
    assert asyncio.run(adapter.verify_webhook(changed, body, key)) is False


def test_a_body_that_is_not_text_is_refused() -> None:
    adapter = DiscordChannel({"now": int(_TIMESTAMP)})
    headers, _, key = _signed(b"{}")
    assert asyncio.run(adapter.verify_webhook(headers, "\xff".encode("latin-1"), key)) is False
    assert asyncio.run(adapter.verify_webhook(headers, None, key)) is False


def test_openssl_agrees_with_the_signature_check(tmp_path: object) -> None:
    if shutil.which("openssl") is None:
        pytest.skip("openssl is not installed")
    from pathlib import Path

    folder = Path(str(tmp_path))
    key = folder / "key.pem"
    public = folder / "public.pem"
    message = folder / "message.bin"
    signature = folder / "signature.bin"
    message.write_bytes(b"made-up interaction body")
    subprocess.run(
        ["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(key)],
        check=True, capture_output=True,
    )
    subprocess.run(
        ["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER", "-out", str(public)],
        check=True, capture_output=True,
    )
    subprocess.run(
        ["openssl", "pkeyutl", "-sign", "-inkey", str(key), "-rawin",
         "-in", str(message), "-out", str(signature)],
        check=True, capture_output=True,
    )
    from kazsocial.modules.security.adapters.signing import verify_ed25519

    raw = message.read_bytes()
    der = public.read_bytes()
    assert verify_ed25519(der[-32:], signature.read_bytes(), raw) is True
    assert verify_ed25519(der[-32:], signature.read_bytes(), raw + b"x") is False


def test_a_stub_method_raises_not_wired() -> None:
    adapter = DiscordChannel()
    with pytest.raises(NotWired) as caught:
        asyncio.run(adapter.health(None, None))
    assert caught.value.option_id == "discord.channel"


def test_send_card_posts_once_and_records_the_bound_card() -> None:
    sim = DiscordChannelSimulator()
    http = SimulatorHttp(sim)
    adapter = DiscordChannel({"http": http, "simulator": sim, "settings": _settings()})
    sent = asyncio.run(adapter.send_card(_ORGANISATION, object(), "chat-1", _card()))
    assert sent.chat_id == "made-up-chat"
    assert sent.external_id
    assert len(http.calls) == 1
    request = http.calls[0]
    assert request.url.startswith("https://127.0.0.1/")
    assert request.allow_private is True
    assert sim.cards[0]["draft_id"] == "draft-1"
    assert sim.cards[0]["version"] == "1"


def test_a_token_is_resolved_from_the_vault_and_only_used_in_the_header() -> None:
    from kazsocial.modules.security.ports import SecretValue

    class FakeStore:
        def __init__(self) -> None:
            self.refs: list[object] = []

        async def resolve(self, ctx: object, ref: object) -> object:
            del ctx
            self.refs.append(ref)
            return SecretValue("made-up-token")

    sim = DiscordChannelSimulator()
    http = SimulatorHttp(sim)
    store = FakeStore()
    adapter = DiscordChannel({
        "http": http,
        "simulator": sim,
        "secrets": store,
        "settings": _settings(),
        "token_ref": "secret://00000000-0000-7000-8000-0000000000aa",
    })
    asyncio.run(adapter.send_card(_ORGANISATION, object(), "chat-1", _card()))
    request = http.calls[0]
    assert request.headers["Authorization"] == "Bot made-up-token"
    assert "made-up-token" not in request.url
    assert store.refs[0].uri() == "secret://00000000-0000-7000-8000-0000000000aa"


def test_a_card_that_is_not_bound_is_refused() -> None:
    from kazsocial.modules.channels.ports import Button, OutgoingCard

    sim = DiscordChannelSimulator()
    adapter = DiscordChannel({
        "http": SimulatorHttp(sim), "simulator": sim, "settings": _settings(),
    })
    unbound = OutgoingCard(title="Approve", body="text", buttons=(Button("Approve", "approve"),))
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_card(None, object(), "chat-1", unbound))
    disagreeing = OutgoingCard(
        title="Approve",
        body="text",
        buttons=(
            Button("Approve", "kazsocial:draft-1:1:approve"),
            Button("Reject", "kazsocial:draft-1:2:reject"),
        ),
    )
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_card(None, object(), "chat-1", disagreeing))
    assert sim.cards == []


def test_the_decision_names_the_version_the_card_showed() -> None:
    sim = DiscordChannelSimulator()
    sim.send_card(
        "approve", "draft-1", "1", ("Approve", "Reject"),
        ("kazsocial:draft-1:1:approve", "kazsocial:draft-1:1:reject"),
    )
    decision = sim.click(0, "Approve", "made-up-user-1")
    assert decision == {
        "draft_id": "draft-1", "version": "1",
        "decision": "approve", "user_id": "made-up-user-1",
    }
    with pytest.raises(ValueError, match="unknown button"):
        sim.click(0, "Maybe", "made-up-user-1")


def test_a_link_code_works_once() -> None:
    sim = DiscordChannelSimulator()
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    with pytest.raises(ValueError, match="unknown code"):
        sim.redeem(first)
    with pytest.raises(ValueError, match="code already outstanding"):
        codes = LinkCodes()
        codes.issue("member-1")
        codes.issue("member-1")
    assert hash_code("abc") == hash_code("abc") != "abc"


def test_parse_webhook_reads_a_component_decision() -> None:
    adapter = DiscordChannel()
    assert asyncio.run(adapter.parse_webhook({}, b"")) == ()
    assert asyncio.run(adapter.parse_webhook({}, b'{"type": 1}')) == ()
    assert asyncio.run(adapter.parse_webhook({}, b"not json")) == ()
    body = json.dumps({
        "id": "made-up-interaction-1",
        "type": 3,
        "channel_id": "made-up-chat",
        "member": {"user": {"id": "made-up-user-1"}},
        "data": {"component_type": 2, "custom_id": "kazsocial:draft-1:1:approve"},
    }).encode("utf-8")
    found = asyncio.run(adapter.parse_webhook({}, body))
    assert len(found) == 1
    assert found[0].draft_id == "draft-1"
    assert found[0].draft_version == "1"
    assert found[0].decision == "approve"
    assert found[0].discord_user_id == "made-up-user-1"


def test_the_registry_walkthrough_sends_a_card() -> None:
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    sim = DiscordChannelSimulator()
    adapter = DiscordChannel({
        "http": SimulatorHttp(sim), "simulator": sim, "settings": _settings(),
    })
    registry = AdapterRegistry({}, {"discord.channel": adapter}, {}, {})
    sent = asyncio.run(
        registry.channel("discord.channel").send_card(_ORGANISATION, object(), "chat-1", _card())
    )
    assert sent.chat_id == "made-up-chat"
    assert sim.cards[0]["version"] == "1"


def test_add_to_a_company_organisation_and_run_the_approval_path() -> None:
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered
    from kazsocial.modules.runtime.services.registry import AdapterRegistry

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([
            {"key": key, "value": value}
            for key, value in profiles["profiles.company"].settings
        ])

    resolved = add_module(
        "discord.channel", profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append, query=query,
        profile_id="discord.profile",
    )
    assert resolved.id
    assert "kazsocial_add_module" in written[0]
    assert "governor.public_approval" not in written[0]
    assert "governor.circuit.default" not in written[0]

    sim = DiscordChannelSimulator()
    adapter = DiscordChannel({
        "http": SimulatorHttp(sim), "simulator": sim, "settings": _settings(),
    })
    registry = AdapterRegistry({}, {"discord.channel": adapter}, {}, {})
    card = _card()
    sent = asyncio.run(
        registry.channel("discord.channel").send_card(_ORGANISATION, object(), "chat-1", card)
    )
    assert sent.external_id
    decision = sim.click(0, "Reject", "made-up-user-2")
    assert decision["decision"] == "reject"
    assert decision["version"] == "1"


class _CardDb:
    """The two rows the desk's decision reads, and the one update it may write."""

    def __init__(self) -> None:
        self.status = "pending"
        self.updates: list[str] = []

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        return await work(_CardSession(self))  # type: ignore[operator]


class _CardSession:
    def __init__(self, db: _CardDb) -> None:
        self.db = db

    async def fetch_one(self, sql: str, args: object) -> object:
        del args
        if "from channel_links" in sql:
            return {"id": "link-1", "member_id": "member-1"}
        if "from channel_approval_cards" in sql:
            return {
                "link_id": "link-1", "member_id": "member-1", "status": self.db.status,
                "expires_at": None, "channel": "discord.channel",
                "approval_request_id": "request-1",
            }
        return None

    async def fetch_value(self, sql: str, args: object) -> object:
        """Nothing bars this member from deciding."""
        del sql, args
        return None

    async def execute(self, sql: str, args: object) -> None:
        self.db.updates.append(sql)
        if sql.startswith("update channel_approval_cards set status = %s"):
            self.db.status = args[0]  # type: ignore[index]


def test_a_replayed_signed_request_changes_nothing() -> None:
    """The signature verifies a replay; the desk decides one card once."""
    import uuid

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    body = json.dumps({
        "id": "made-up-interaction-1",
        "type": 3,
        "channel_id": "made-up-chat",
        "member": {"user": {"id": "made-up-user-1"}},
        "data": {"component_type": 2, "custom_id": "kazsocial:draft-1:1:approve"},
    }).encode("utf-8")
    headers, body, key = _signed(body)
    adapter = DiscordChannel({"now": int(_TIMESTAMP)})
    assert asyncio.run(adapter.verify_webhook(headers, body, key)) is True
    assert asyncio.run(adapter.verify_webhook(headers, body, key)) is True
    first = asyncio.run(adapter.parse_webhook(headers, body))
    second = asyncio.run(adapter.parse_webhook(headers, body))
    read = lambda found: [(d.draft_id, d.draft_version, d.decision) for d in found]
    assert read(first) == read(second) and len(first) == 1

    db = _CardDb()
    desk = ApprovalDesk(db, adapter, None, None)  # type: ignore[arg-type]
    connection = ChannelConnection(
        id=uuid.uuid4(), kind="discord.channel", name="desk", adapter="discord.channel",
    )
    ctx = Context(
        tenant_id=TenantId(uuid.uuid4()), actor=Actor(ActorKind.SYSTEM, uuid.uuid4()),
        trace_id="replay",
    )
    asyncio.run(desk._decide(ctx, connection, "made-up-user-1", "approve", "card-1"))
    asyncio.run(desk._decide(ctx, connection, "made-up-user-1", "approve", "card-1"))
    assert db.status == "accepted"
    assert len(db.updates) == 1


def test_a_ping_is_answered_and_nothing_else_is() -> None:
    """Discord accepts the address only when its test message gets a type 1 answer."""
    channel = DiscordChannel()
    reply = asyncio.run(channel.handshake({}, {}, b'{"type": 1}'))
    assert reply is not None and reply.status == 200
    assert json.loads(reply.body) == {"type": 1}
    for body in (b"", b"{}", b"[1]", b"\xff", b'{"type": 3}', b'{"type": true}', b"[" * 100000):
        assert asyncio.run(channel.handshake({}, {}, body)) is None, body[:20]
    assert asyncio.run(channel.parse_webhook({}, b'{"type": 1}')) == ()
