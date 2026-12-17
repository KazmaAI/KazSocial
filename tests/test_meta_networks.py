"""Instagram, WhatsApp and Messenger: stubs, kinds, signatures and the deletion handler."""

from __future__ import annotations

import hashlib
import hmac
from uuid import uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.errors import NotWired
from kazmax.kernel.ids import TenantId
from kazmax.kernel.loader import find_builtin
from kazmax.kernel.registry import RegistryKind, build_registries
from kazmax.modules.networks.instagram.adapters.network import hub_signature_matches as instagram_signature
from kazmax.modules.networks.instagram.kinds import on_network_deletion as instagram_deletion
from kazmax.modules.networks.messenger.adapters.network import hub_signature_matches as messenger_signature
from kazmax.modules.networks.messenger.kinds import on_network_deletion as messenger_deletion
from kazmax.modules.networks.whatsapp.adapters.network import hub_signature_matches as whatsapp_signature
from kazmax.modules.networks.whatsapp.kinds import on_network_deletion as whatsapp_deletion

_MODULES = ("networks.instagram", "networks.whatsapp", "networks.messenger")
_NETWORKS = ("instagram.network", "whatsapp.network", "messenger.network")
_PRIVATE = (
    "instagram.private_message", "whatsapp.message", "whatsapp.call", "messenger.message",
)
_DELETIONS = (
    ("instagram.deletion", instagram_deletion),
    ("whatsapp.deletion", whatsapp_deletion),
    ("messenger.deletion", messenger_deletion),
)


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="test")


def test_each_network_is_registered_with_its_private_kinds_and_its_floors() -> None:
    reg = build_registries(find_builtin())
    for module_id, network in zip(_MODULES, _NETWORKS, strict=True):
        assert reg.get(RegistryKind.NETWORKS, network).module == module_id
    for kind in _PRIVATE:
        assert reg.get(RegistryKind.INTERACTION_KINDS, kind).module.startswith("networks.")
    floors = set(reg.ids(RegistryKind.FLOORS))
    assert "whatsapp.floor.no_general_assistant" in floors
    assert "instagram.floor.one_private_reply" in floors
    assert "messenger.floor.respond_quickly" in floors
    assert "conversations.floor.reply_window" in floors


@pytest.mark.parametrize(("option_id", "handler"), _DELETIONS)
def test_a_deletion_handler_names_its_option(option_id: str, handler: object) -> None:
    with pytest.raises(NotWired) as caught:
        handler(_ctx(), "net", "account", "external", "suspended", "when")  # type: ignore[operator]
    assert caught.value.option_id == option_id


def test_the_webhook_signature_matches_only_the_hex_hmac() -> None:
    secret = b"app-secret"
    body = b'{"object":"page"}'
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    header = "sha256=" + digest
    for check in (instagram_signature, whatsapp_signature, messenger_signature):
        assert check(secret, body, header)
        assert not check(secret, body, "sha256=" + ("0" * 64))
        assert not check(b"", body, header)
        assert not check(secret, body, digest)
        assert not check(secret, body, "sha1=" + digest)
