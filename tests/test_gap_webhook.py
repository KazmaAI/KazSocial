"""A network's webhook has one way in: an address, a key and one call.

The platform here is made up. It signs the body with a secret of the account,
and puts several accounts in one body, as some platforms do.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from kazmax.kernel.errors import PolicyRefused
from kazmax.modules.conversations.ports import (
    AccountStatus,
    ReceivedInteraction,
    challenge_secret,
    webhook_secret,
)
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.security.ports import SecretValue
from kazmax.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazmax.modules.storage.ports import RouteKind

import test_inbound_events as inbound
import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


class _Platform(inbound._Net):
    """Signed bodies of several accounts, and a challenge in the query."""

    async def verify_webhook(self, headers, body) -> bool:
        secret = webhook_secret(self.config)
        if not secret:
            return False
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(headers.get("x-made", ""), expected)

    async def accept_challenge(self, query):
        token = challenge_secret(self.config)
        if "token" in query:
            if not token or not hmac.compare_digest(query["token"], token):
                return None
        return query.get("challenge")

    async def receive(self, headers, body):
        del headers
        return tuple(
            inbound._message(item["id"], account=item["account"], person=item["account"])
            for item in json.loads(body)
        )


async def _disconnect(world, external: str) -> None:
    await world.store.save_account(
        world.ctx, replace(world.accounts[external], status=AccountStatus.DISCONNECTED))


def _body(*items: tuple[str, str]) -> bytes:
    return json.dumps([{"account": account, "id": external} for account, external in items]).encode()


def _signed(secret: str, body: bytes) -> dict[str, str]:
    return {"X-Made": hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()}


async def _platform(ready, *accounts: tuple[str, str | None]):
    """A new organisation with these accounts (external id, signing secret)."""
    ctx, store = await inbound._org(ready)
    adapter = _Platform()
    adapter.config = {"secrets": inbound._vault(ready)}
    saved = {}
    for external, secret in accounts:
        ref = None
        if secret is not None:
            ref = await adapter.config["secrets"].put(
                ctx, f"hook-{external}", SecretValue(secret), purpose="webhook")
        saved[external] = await inbound._account(
            ctx, store, external, webhook_secret_ref=None if ref is None else ref.id)
    routes = PostgresTenantRoutes({"database": ready.app})
    host = Host(inbound._Routes(adapter, "webhook"), store, repair._Flows(), routes=routes)
    return SimpleNamespace(
        ctx=ctx, store=store, adapter=adapter, host=host, accounts=saved, routes=routes,
    )


async def _address(world, *external: str) -> str:
    first, *rest = external
    key = await world.host.open_webhook(world.ctx, world.accounts[first].id)
    for name in rest:
        await world.host.join_webhook(world.ctx, world.accounts[name].id, key)
    return key


async def _post(world, key: str, body: bytes, secret: str):
    return await world.host.receive_webhook(key, "POST", {}, _signed(secret, body), body)


async def _stored(ready, world, external: str) -> int:
    return int(await ready.migrator.fetch_text(
        "select count(*)::text from conv_interactions where "
        f"tenant_id = '{world.ctx.tenant_id}' and external_id = '{external}'"))


def test_a_signed_delivery_is_taken_and_a_forged_one_looks_like_an_unknown_key(ready) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-secret"))
        key = await _address(world, "one")
        sent = _body(("one", "m1"))
        unknown = await _post(world, "no-such-key", sent, "made-secret")
        forged = await _post(world, key, sent, "another-secret")
        assert (unknown.status, unknown.body) == (401, b"refused")
        assert unknown == forged
        assert await _stored(ready, world, "m1") == 0
        taken = await _post(world, key, sent, "made-secret")
        assert (taken.status, taken.taken, taken.dropped) == (200, 1, 0)
        again = await _post(world, key, sent, "made-secret")
        assert again.status == 200
        assert await _stored(ready, world, "m1") == 1

    run(body())


def test_the_key_is_stored_only_as_a_digest(ready) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-secret"))
        key = await _address(world, "one")
        routes = await world.routes.list_routes(world.ctx, kind=RouteKind.NETWORK_WEBHOOK)
        assert [route.key for route in routes] == [hashlib.sha256(key.encode()).hexdigest()]
        for table in ("tenant_routes", "conv_accounts"):
            found = await ready.migrator.fetch_text(
                f"select count(*)::text from {table} t where position('{key}' in t::text) > 0")
            assert found == "0", table

    run(body())


def test_one_body_for_several_accounts_reaches_each_and_drops_the_rest(ready, caplog) -> None:
    async def body() -> None:
        world = await _platform(
            ready, ("one", "made-app"), ("two", "made-app"), ("off", "made-app"),
            ("apart", "made-app"), ("other-app", "made-other"),
        )
        key = await _address(world, "one", "two", "off", "other-app")
        await _disconnect(world, "off")
        sent = _body(
            ("off", "m-off"), ("one", "m-one"), ("nobody", "m-nobody"),
            ("apart", "m-apart"), ("other-app", "m-other"), ("two", "m-two"),
        )
        answer = await _post(world, key, sent, "made-app")
        # Off, unknown, not on this address, and signed with another secret.
        assert (answer.status, answer.taken, answer.dropped) == (200, 2, 4)
        for external, count in (
            ("m-one", 1), ("m-two", 1), ("m-off", 0), ("m-nobody", 0),
            ("m-apart", 0), ("m-other", 0),
        ):
            assert await _stored(ready, world, external) == count, external
        assert "4 webhook items were dropped." in caplog.text

    run(body())


def test_one_accounts_fault_is_asked_again_and_the_others_are_kept(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"), ("two", "made-app"))
        key = await _address(world, "one", "two")
        keep = world.host._keep

        async def fails_for_one(ctx, account, *args):
            if account.external_id == "one":
                raise OSError("the database is away")
            return await keep(ctx, account, *args)

        monkeypatch.setattr(world.host, "_keep", fails_for_one)
        answer = await _post(world, key, _body(("one", "f1"), ("two", "f2")), "made-app")
        assert (answer.status, answer.taken, answer.dropped) == (503, 1, 0)
        assert await _stored(ready, world, "f2") == 1
        monkeypatch.setattr(world.host, "_keep", keep)
        answer = await _post(world, key, _body(("one", "f1"), ("two", "f2")), "made-app")
        assert answer.status == 200
        assert await _stored(ready, world, "f1") == 1 == await _stored(ready, world, "f2")

    run(body())


def test_a_secret_that_cannot_be_read_asks_for_the_delivery_again(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-secret"))
        key = await _address(world, "one")
        vault = world.adapter.config["secrets"]

        async def fails(*args, **kwargs):
            raise OSError("the vault is away")

        monkeypatch.setattr(vault, "resolve_accepted", fails)
        answer = await _post(world, key, _body(("one", "m1")), "made-secret")
        assert answer.status == 503
        assert await _stored(ready, world, "m1") == 0

    run(body())


def test_a_challenge_is_answered_only_on_an_open_address_of_a_live_account(ready) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-secret"))
        key = await _address(world, "one")

        async def ask(address: str, query: dict):
            return await world.host.receive_webhook(address, "GET", query, {}, b"")

        answer = await ask(key, {"challenge": "made-echo"})
        assert (answer.status, answer.body) == (200, b"made-echo")
        assert (await ask(key, {})).status == 401
        assert (await ask("no-such-key", {"challenge": "made-echo"})).status == 401
        await _disconnect(world, "one")
        assert (await ask(key, {"challenge": "made-echo"})).status == 401

    run(body())


def test_an_address_is_closed_with_its_last_account_and_replaced_by_a_new_one(ready) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"), ("two", "made-app"))
        first = await _address(world, "one", "two")
        second = await world.host.open_webhook(world.ctx, world.accounts["one"].id)
        sent = _body(("one", "a"), ("two", "b"))
        old = await _post(world, first, sent, "made-app")
        assert (old.status, old.taken, old.dropped) == (200, 1, 1)
        assert await world.host.close_webhook(world.ctx, world.accounts["two"].id) is True
        assert await world.host.close_webhook(world.ctx, world.accounts["two"].id) is False
        assert (await _post(world, first, sent, "made-app")).status == 401
        assert (await _post(world, second, sent, "made-app")).status == 200
        routes = await world.routes.list_routes(world.ctx, kind=RouteKind.NETWORK_WEBHOOK)
        assert len(routes) == 1

    run(body())


def test_another_organisations_address_cannot_be_joined_or_reached(ready) -> None:
    async def body() -> None:
        mine = await _platform(ready, ("one", "made-app"))
        theirs = await _platform(ready, ("one", "made-app"))
        key = await _address(mine, "one")
        with pytest.raises(PolicyRefused):
            await theirs.host.join_webhook(theirs.ctx, theirs.accounts["one"].id, key)
        await _post(mine, key, _body(("one", "own")), "made-app")
        assert await _stored(ready, mine, "own") == 1
        assert await _stored(ready, theirs, "own") == 0

    run(body())


def test_a_network_that_polls_has_no_address(ready) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"))
        world.host._registry.mode = "polling"
        with pytest.raises(PolicyRefused):
            await world.host.open_webhook(world.ctx, world.accounts["one"].id)

    run(body())


async def _with_token(world, external: str, token: str):
    """Give the account a verify token of its own, in the vault."""
    ref = await world.adapter.config["secrets"].put(
        world.ctx, f"token-{external}", SecretValue(token), purpose="webhook")
    await world.store.save_account(
        world.ctx, replace(world.accounts[external], webhook_challenge_ref=ref.id))
    return ref


async def _ask(world, key: str, token: str) -> int:
    query = {"token": token, "challenge": "made-echo"}
    return (await world.host.receive_webhook(key, "GET", query, {}, b"")).status


def test_a_challenge_is_compared_with_the_accounts_own_secret(ready, caplog) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"), ("two", "made-app"))
        key = await _address(world, "one", "two")
        # No secret stored: nothing matches, an empty token and a config value included.
        world.adapter.config["secret"] = "made-setting"
        world.adapter.config["challenge_secret"] = "made-setting"
        assert await _ask(world, key, "made-setting") == 401
        assert await _ask(world, key, "") == 401
        ref = await _with_token(world, "one", "made-token-one")
        await _with_token(world, "two", "made-token-two")
        assert await _ask(world, key, "made-token-one") == 200
        assert await _ask(world, key, "made-token-two") == 200
        assert await _ask(world, key, "made-token-three") == 401
        # Saving the account without a reference keeps the stored one.
        await world.store.save_account(world.ctx, world.accounts["one"])
        assert await _ask(world, key, "made-token-one") == 200
        await world.adapter.config["secrets"].rotate(
            world.ctx, ref, SecretValue("made-token-rotated"))
        assert await _ask(world, key, "made-token-rotated") == 200
        assert await _ask(world, key, "made-token-one") == 200
        assert "made-token" not in caplog.text

    run(body())


def test_a_challenge_secret_that_cannot_be_read_is_asked_again(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"))
        key = await _address(world, "one")
        await _with_token(world, "one", "made-token")

        async def fails(*args, **kwargs):
            raise OSError("the vault is away")

        monkeypatch.setattr(world.adapter.config["secrets"], "resolve_accepted", fails)
        assert await _ask(world, key, "made-token") == 503

    run(body())


_PRINTED = re.compile(r"```python webhook\n(.*?)```", re.DOTALL)


def test_the_webhook_example_in_both_guides_runs_as_printed(ready) -> None:
    root = Path(__file__).resolve().parents[1]
    blocks = [
        _PRINTED.findall((root / "docs" / name).read_text(encoding="utf-8"))
        for name in ("10-developer-guide.md", "10-developer-guide.ar.md")
    ]
    assert [len(found) for found in blocks] == [1, 1]
    assert blocks[0] == blocks[1], "the two guides print different code"

    async def body() -> None:
        world = await _platform(ready, ("one", "made-secret"))
        namespace: dict = {}
        exec(blocks[0][0], namespace)
        runtime = SimpleNamespace(host=world.host)
        key = await namespace["open_address"](runtime, world.ctx, world.accounts["one"].id)
        sent = _body(("one", "printed"))
        status, _headers, _body_ = await namespace["network_webhook"](
            runtime, key, "POST", {}, _signed("made-secret", sent), sent)
        assert status == 200
        assert await _stored(ready, world, "printed") == 1
        status, headers, answer = await namespace["network_webhook"](
            runtime, key, "GET", {"challenge": "made-echo"}, {}, b"")
        assert (status, answer) == (200, b"made-echo")
        assert headers["content-type"].startswith("text/plain")

    run(body())


def test_the_built_runtime_takes_a_webhook(ready) -> None:
    from kazmax.composition import RuntimeNeeds, build_runtime
    from test_start import MemoryVault

    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries,
        modules=ready.started.modules, secrets=MemoryVault({}), models=None,
    ))

    async def body() -> None:
        answer = await runtime.host.receive_webhook("no-such-key", "POST", {}, {}, b"{}")
        assert answer.status == 401

    run(body())
