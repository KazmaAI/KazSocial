"""Instagram, WhatsApp and Messenger: stubs, kinds, signatures and the deletion handler."""

from __future__ import annotations

import hashlib
import hmac
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.loader import find_builtin
from kazsocial.kernel.registry import RegistryKind, build_registries
from kazsocial.modules.networks.instagram.adapters.network import hub_signature_matches as instagram_signature
from kazsocial.modules.networks.instagram.kinds import on_network_deletion as instagram_deletion
from kazsocial.modules.networks.messenger.adapters.network import hub_signature_matches as messenger_signature
from kazsocial.modules.networks.messenger.kinds import on_network_deletion as messenger_deletion
from kazsocial.modules.networks.whatsapp.adapters.network import hub_signature_matches as whatsapp_signature
from kazsocial.modules.networks.whatsapp.kinds import on_network_deletion as whatsapp_deletion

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


def test_a_missing_feed_is_a_capability() -> None:
    from kazsocial.modules.networks.instagram.adapters.network import CAPABILITIES as instagram
    from kazsocial.modules.networks.messenger.adapters.network import CAPABILITIES as messenger
    from kazsocial.modules.networks.whatsapp.adapters.network import CAPABILITIES as whatsapp

    floors = set(build_registries(find_builtin()).ids(RegistryKind.FLOORS))
    assert instagram.public_posts is True
    assert messenger.public_posts is False
    assert whatsapp.public_posts is False
    assert "instagram.floor.no_public_post" not in floors
    assert "messenger.floor.no_public_post" not in floors
    assert "whatsapp.floor.no_public_post" not in floors
    assert "instagram.floor.publishing_limit" in floors
    assert "whatsapp.floor.government_use" in floors


def test_instagram_publish_and_comment_stubs_are_not_wired() -> None:
    import asyncio
    import inspect

    from kazsocial.modules.networks.instagram.adapters.network import InstagramActions, InstagramNetwork
    from kazsocial.modules.networks.instagram.ports import (
        CarouselChild,
        InstagramPublish,
        InstagramReply,
        MediaKind,
        PublishKind,
    )

    network = InstagramNetwork()
    actions = InstagramActions()
    image = InstagramPublish(PublishKind.IMAGE, media_url="https://example.test/a.jpg")
    child = CarouselChild("https://example.test/a.jpg", MediaKind.IMAGE)
    carousel = InstagramPublish(PublishKind.CAROUSEL, children=(child,))
    reel = InstagramPublish(PublishKind.REEL, media_url="https://example.test/a.mp4")
    story = InstagramPublish(
        PublishKind.STORY, media_url="https://example.test/a.jpg", media_kind=MediaKind.IMAGE,
    )
    mention = InstagramReply("media")  # type: ignore[arg-type]
    cases = (
        (network.publish, "instagram.network", (None, None, image)),
        (network.publish, "instagram.network", (None, None, carousel)),
        (network.publish, "instagram.network", (None, None, reel)),
        (network.publish, "instagram.network", (None, None, story)),
        (network.reply, "instagram.network", (None, None, "comment", None)),
        (network.reply, "instagram.network", (None, None, "media", mention)),
        (network.delete, "instagram.network", (None, None, "comment")),
        (actions.hide_comment, "instagram.actions", (None, None, "comment", True)),
        (actions.publishing_limit, "instagram.actions", (None,)),
        (actions.read_media_insights, "instagram.actions", (None, "media")),
        (actions.read_account_insights, "instagram.actions", (None,)),
    )
    for fn, option_id, args in cases:
        assert inspect.iscoroutinefunction(fn)
        with pytest.raises(NotWired) as caught:
            asyncio.run(fn(_ctx(), *args))
        assert caught.value.option_id == option_id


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
    import asyncio

    async def call() -> None:
        await handler(_ctx(), "net", "account", "external", "suspended", "when")  # type: ignore[operator]

    with pytest.raises(NotWired) as caught:
        asyncio.run(call())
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
