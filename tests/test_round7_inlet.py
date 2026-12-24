"""Round 7, the inlet: what an outside developer's module could not do
(docs/progress-round7-inlet.md).

One webhook address for many organisations, a report that names no account, an
answer made for one request, erasing a person by hand, a message the platform
says is gone, and a reply refused before anybody was asked.

The platform and the adapters here are made up and name no platform.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest

import test_gap_webhook as hook
import test_inbound_events as inbound
import test_private_approval as private
import test_runtime_repair as repair
from kazsocial.kernel.errors import PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.webhooks import DeliveryAnswer
from kazsocial.modules.conversations.ports import EventEffect, FloorVerdict
from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


class _Shared(hook._Platform):
    """One application's secret signs for every account. Items may name no account."""

    @property
    def EVENT_EFFECTS(self):  # noqa: N802
        return {**inbound._Net.EVENT_EFFECTS, "made.gone": EventEffect.DELETES_PERSON}

    async def receive(self, headers, body):
        del headers
        return tuple(
            inbound._message(
                item["id"], account=item["account"], person=item.get("person", "p1"),
                text=item.get("text", "my words"),
                **({"kind": item["kind"]} if "kind" in item else {}),
            )
            for item in json.loads(body)
        )


def _items(*items: dict) -> bytes:
    return json.dumps(list(items)).encode()


def _said(account: str, external: str, **more) -> dict:
    return {"account": account, "id": external, **more}


async def _org(ready, *accounts, secret: str = "app-secret", adapter=None):
    """An organisation whose accounts all use the one application's secret."""
    world = await hook._platform(ready, *((name, secret) for name in accounts))
    shared = (adapter or _Shared)()
    shared.config = world.adapter.config
    world.adapter = world.host._registry.adapter = shared
    return world


async def _value(ready, world, sql: str) -> str:
    return str(await ready.migrator.fetch_text(sql.format(tenant=world.ctx.tenant_id)))


async def _texts(ready, world) -> str:
    return await _value(ready, world, (
        "select coalesce(string_agg(external_id || '=' || text, ',' order by external_id), '') "
        "from conv_interactions where tenant_id = '{tenant}'"
    ))


# -- 3: one address, many organisations ---------------------------------------


async def _two_organisations(ready, label: str):
    first = await _org(ready, f"{label}-a")
    second = await _org(ready, f"{label}-b")
    keys = [await hook._address(first, f"{label}-a"), await hook._address(second, f"{label}-b")]
    return first, second, keys


async def _shared(world, keys, body: bytes, secret: str = "app-secret"):
    return await world.host.receive_shared_webhook(
        keys, "POST", {}, hook._signed(secret, body), body)


def test_each_organisation_at_one_address_takes_its_own_items(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "own")
        sent = _items(_said("own-a", "m1"), _said("own-b", "m2"), _said("nobody", "m3"))
        reply = await _shared(first, keys, sent)
        assert (reply.status, reply.taken, reply.dropped) == (200, 2, 1)
        assert await _texts(ready, first) == "m1=my words"
        assert await _texts(ready, second) == "m2=my words"

    run(body())


def test_one_that_cannot_take_it_now_has_the_platform_send_again(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "later")
        # The second organisation's secret cannot be read.
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        reply = await _shared(first, keys, _items(_said("later-a", "m1"), _said("later-b", "m2")))
        assert reply.status == 503
        assert await _texts(ready, first) == "m1=my words"
        assert await _texts(ready, second) == ""

    run(body())


def test_a_delivery_is_refused_only_when_every_organisation_refuses(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, _second, keys = await _two_organisations(ready, "all")
        sent = _items(_said("all-a", "m1"))
        forged = await _shared(first, keys, sent, "another-secret")
        unknown = await _shared(first, ["no-such-key"], sent)
        nobody = await _shared(first, [], sent)
        assert [(r.status, r.body) for r in (forged, unknown, nobody)] == [(401, b"refused")] * 3
        mixed = await _shared(first, ["no-such-key", *keys], sent)
        assert mixed.status == 200

    run(body())


def test_a_challenge_at_a_shared_address_is_answered_once(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, _second, keys = await _two_organisations(ready, "ask")
        reply = await first.host.receive_shared_webhook(
            ["no-such-key", *keys], "GET", {"challenge": "echo-me"}, {}, b"")
        assert (reply.status, reply.body) == (200, b"echo-me")

    run(body())


# -- 4: a report that names no account ----------------------------------------


async def _two_accounts(ready, label: str):
    one, two = f"{label}-one", f"{label}-two"
    world = await _org(ready, one, two)
    key = await hook._address(world, one, two)
    sent = _items(_said(one, "m1"), _said(two, "m2"))
    assert (await hook._post(world, key, sent, "app-secret")).status == 200

    async def post(*items: dict):
        return await hook._post(world, key, _items(*items), "app-secret")

    return world, post


async def _deletions(ready, world) -> str:
    return await _value(ready, world, (
        "select count(*)::text from conv_network_deletions where tenant_id = '{tenant}'"))


@pytest.mark.parametrize("item", [
    {"id": "d1", "kind": "made.gone", "person": "p1", "text": ""},
    {"id": "m1", "kind": "made.unsend", "text": ""},
], ids=["person", "message"])
def test_a_deletion_that_names_no_account_reaches_every_account(ready, item) -> None:  # noqa: F811
    async def body() -> None:
        world, post = await _two_accounts(ready, f"del-{item['kind'][5:]}")
        reply = await post({"account": "", **item})
        assert (reply.status, reply.dropped) == (200, 0)
        assert await _deletions(ready, world) == "2"
        expected = "m1=,m2=" if item["kind"] == "made.gone" else "m1=,m2=my words"
        assert await _texts(ready, world) == expected

    run(body())


@pytest.mark.parametrize("item", [
    {"id": "m9"},
    {"id": "u1", "kind": "made.unblock", "text": ""},
    {"id": "f1", "kind": "made.follow", "text": ""},
], ids=["message", "unblock", "nothing"])
def test_nothing_else_that_names_no_account_is_guessed(ready, item) -> None:  # noqa: F811
    async def body() -> None:
        world, post = await _two_accounts(ready, f"keep-{item['id']}")
        reply = await post({"account": "", **item})
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        assert await _texts(ready, world) == "m1=my words,m2=my words"
        assert await _deletions(ready, world) == "0"

    run(body())


def test_a_block_that_names_no_account_stops_every_account(ready) -> None:  # noqa: F811
    async def body() -> None:
        world, post = await _two_accounts(ready, "block")
        reply = await post({"account": "", "id": "b1", "kind": "made.block", "text": ""})
        assert (reply.status, reply.dropped) == (200, 0)
        assert await _value(ready, world, (
            "select count(*)::text from conv_people "
            "where tenant_id = '{tenant}' and blocked_us")) == "2"

    run(body())


# -- 5: an answer made for this request, and erasing by hand ------------------


class _Confirms(_Shared):
    """A platform that wants a code made from the request in the answer."""

    echo_person = False

    def __init__(self) -> None:
        super().__init__()
        self.asked = 0

    async def answer_delivery(self, headers, body):
        del headers
        self.asked += 1
        code = "person-p1234" if self.echo_person else hashlib.sha256(body).hexdigest()[:12]
        return DeliveryAnswer(json.dumps({"code": code}), "application/json")


def test_an_answer_is_made_for_a_verified_and_stored_request_only(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _org(ready, "confirm", adapter=_Confirms)
        key = await hook._address(world, "confirm")
        sent = _items(_said("confirm", "m1", person="person-p1234"))
        forged = await hook._post(world, key, sent, "another-secret")
        assert forged.status == 401 and world.adapter.asked == 0
        reply = await hook._post(world, key, sent, "app-secret")
        code = hashlib.sha256(sent).hexdigest()[:12]
        assert (reply.status, json.loads(reply.body)) == (200, {"code": code})
        assert reply.headers["content-type"] == "application/json"
        # Nothing of this account was taken, so there is nothing to confirm.
        other = await hook._post(
            world, key, _items(_said("stranger", "m2")), "app-secret")
        assert (other.status, other.body) == (200, b"") and world.adapter.asked == 1
        # An answer that names the person is not given out.
        world.adapter.echo_person = True
        named = await hook._post(world, key, sent, "app-secret")
        assert (named.status, named.body) == (200, b"")

    run(body())


def test_an_operator_erases_a_person_by_the_platforms_id(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _org(ready, "hand")
        key = await hook._address(world, "hand")
        sent = _items(_said("hand", "m1", person="p1"), _said("hand", "m2", person="p2"))
        await hook._post(world, key, sent, "app-secret")
        account = world.accounts["hand"].id
        with pytest.raises(PolicyRefused):
            await world.host.erase_person(world.ctx, account, "  ")
        await world.host.erase_person(world.ctx, account, "p1")
        assert await _texts(ready, world) == "m1=,m2=my words"

    run(body())


# -- 6: a message the platform says is gone -----------------------------------


async def _interaction(world) -> str:
    return str(await world.ready.migrator.fetch_text(
        "select text || '|' || (deleted_on_network_at is not null)::text "
        f"from conv_interactions where id = '{world.interaction.id}'"))


async def _events(world) -> list[str]:
    found = await world.ready.migrator.fetch_text(
        "select coalesce(string_agg(payload->>'reason_en' || ' | ' || (payload->>'reason_ar'), "
        "chr(10)), '') from domain_events where event_type = 'flows.run_refused' "
        f"and tenant_id = '{world.tenant}'")
    return [line for line in str(found or "").split("\n") if line]


@pytest.mark.parametrize("private_", [False, True], ids=["public", "private"])
def test_a_send_refused_because_the_message_is_gone_clears_its_words(ready, private_) -> None:  # noqa: F811
    async def body() -> None:
        from kazsocial.kernel.errors import ContentGone

        world = await repair._matrix_world(
            ready, private=private_, label=f"gone-{private_}",
            action="conversations.send_private" if private_ else "conversations.reply")
        await private._set(world, "none")

        async def gone(ctx, permit, account_id, target, content):
            raise ContentGone("No such message: hello. لا توجد رسالة.")

        world.sender.reply = world.sender.send_private = gone
        await repair._route_automatic(
            world, "flows.send_private" if private_ else "flows.answer")
        assert await _interaction(world) == "|true"
        (told,) = await _events(world)
        assert "no longer exists" in told and "hello" not in told

    run(body())


def test_a_refused_send_that_does_not_say_gone_erases_nothing(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await repair._matrix_world(ready, label="not-gone")

        async def blocked(ctx, permit, account_id, target, content):
            raise RefusedBeforeEffect("They blocked us. حظرنا.", reason="refused")

        world.sender.reply = blocked
        await repair._route_automatic(world)
        assert (await _interaction(world)).endswith("|false")

    run(body())


# -- 13: a reply refused before anybody was asked -----------------------------


def _floor_quoting(world):
    """A floor that refuses and, carelessly, quotes the message."""
    floors = world.sender._floors

    async def check(ctx, proposed):
        del ctx, proposed
        said = Bilingual("Refused: hello", "مرفوض: hello")
        return tuple(FloorVerdict(floor, False, said) for floor in floors)

    world.sender.check = check


async def _refused(ready, label: str, *, is_private: bool, arrange=None):
    world = await repair._matrix_world(
        ready, private=is_private, label=label,
        action="conversations.send_private" if is_private else "conversations.reply")
    await private._set(world, "none")
    if arrange is not None:
        await arrange(world)
    with pytest.raises(PolicyRefused):
        await repair._route_automatic(
            world, "flows.send_private" if is_private else "flows.answer")
    assert world.sender.sent == []
    return world


@pytest.mark.parametrize("is_private", [False, True], ids=["public", "private"])
def test_a_floor_refusal_before_approval_is_told_to_staff_once(ready, is_private) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            _floor_quoting(world)

        world = await _refused(
            ready, f"floor-{is_private}", is_private=is_private, arrange=arrange)
        (told,) = await _events(world)
        english, arabic = told.split(" | ")
        assert world.sender._floors[0] in english
        assert any("\u0600" <= letter <= "\u06ff" for letter in arabic)
        assert ("hello" in told) is not is_private

    run(body())


def test_a_closed_reply_window_is_told_to_staff(ready) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            await ready.migrator.execute(
                "update conv_accounts set reply_window = 'timed' "
                f"where id = '{world.account_id}'")

        world = await _refused(ready, "window", is_private=True, arrange=arrange)
        (told,) = await _events(world)
        assert "reply window" in told

    run(body())


def test_a_reply_with_nobody_to_approve_it_is_told_to_staff(ready) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            await private._set(world, "required", "governor.public_approval")

        world = await _refused(ready, "no-desk", is_private=False, arrange=arrange)
        assert len(await _events(world)) == 1

    run(body())


def test_a_person_who_opted_out_floods_nobody(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await _refused(ready, "quiet-optout", is_private=False, arrange=repair._v_opted_out)
        assert await _events(world) == []

    run(body())


def test_a_person_outside_the_circuit_floods_nobody(ready) -> None:  # noqa: F811
    async def body() -> None:
        async def arrange(world) -> None:
            await private._store_settings(world, {"governor.circuit.default": "closed"})

        world = await _refused(ready, "quiet-circuit", is_private=False, arrange=arrange)
        assert await _events(world) == []

    run(body())
