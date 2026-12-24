"""The core's real behaviour: ids, context, languages and errors."""

from __future__ import annotations

import uuid

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NoTenant, NotPermitted, NotWired, RefusedBeforeEffect, not_wired
from kazsocial.kernel.i18n import Bilingual, Direction, Locale, direction_of
from kazsocial.kernel.ids import TenantId, new_id


def _ctx(**kw: object) -> Context:
    actor = Actor(ActorKind.MEMBER, new_id())
    return Context(TenantId(new_id()), actor, "trace-1", **kw)  # type: ignore[arg-type]


def test_new_id_is_uuid7_rfc_variant_and_time_sorted() -> None:
    ids = [new_id() for _ in range(200)]
    assert all(i.version == 7 and i.variant == uuid.RFC_4122 for i in ids)
    stamps = [i.int >> 80 for i in ids]
    assert stamps == sorted(stamps)
    assert len(set(ids)) == len(ids)


def test_a_context_cannot_exist_without_a_tenant() -> None:
    with pytest.raises(NoTenant):
        Context(None, Actor(ActorKind.SYSTEM, new_id()), "t")  # type: ignore[arg-type]


def test_context_permissions_and_workspace() -> None:
    ctx = _ctx(permissions=frozenset({"post.publish"}))
    ctx.require("post.publish")
    with pytest.raises(NotPermitted) as err:
        ctx.require("member.remove")
    assert err.value.permission == "member.remove"
    with pytest.raises(RefusedBeforeEffect):
        ctx.require_workspace()
    ws = new_id()
    assert ctx.in_workspace(ws).require_workspace() == ws  # type: ignore[arg-type]


def test_bilingual_needs_both_languages() -> None:
    text = Bilingual("Approve", "اعتماد")
    assert text.text(Locale.AR) == "اعتماد"
    assert text.text(Locale.EN) == "Approve"
    with pytest.raises(ValueError):
        Bilingual("Approve", "Approve")
    with pytest.raises(ValueError):
        Bilingual(" ", "اعتماد")


def test_direction_follows_the_language() -> None:
    assert direction_of(Locale.AR) is Direction.RTL
    assert direction_of(Locale.EN) is Direction.LTR


def test_not_wired_names_its_option_and_is_safe_to_show() -> None:
    with pytest.raises(NotWired) as err:
        not_wired("channel.teams")
    assert err.value.option_id == "channel.teams"
    assert err.value.code == "not_wired"
    assert "channel.teams" in err.value.safe_message
