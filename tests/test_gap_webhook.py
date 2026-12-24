"""A network's webhook has one way in: an address, a key and one call.

The platform here is made up. It signs the body with a secret of the account,
and puts several accounts in one body, as some platforms do.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    Draft,
    DraftId,
    DraftState,
    DraftVersion,
    EventEffect,
    IntakeCursor,
    IntakeReceive,
    Interaction,
    InteractionId,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    ReceivedInteraction,
    ReplyWindow,
    Visibility,
    challenge_secret,
    webhook_secret,
)
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.runtime.services.worker import RuntimeWorker
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.tenant_routes import PostgresTenantRoutes
from kazsocial.modules.storage.ports import RouteKind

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
        return self.named(tuple(
            inbound._message(item["id"], account=item["account"], person=item["account"])
            for item in json.loads(body)
        ))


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
        # The test names the account "one"; the platform id is this organisation's own.
        saved[external] = await inbound._account(
            ctx, store, inbound.own(ctx, external), handle=external,
            webhook_secret_ref=None if ref is None else ref.id)
        adapter.names[external] = saved[external].external_id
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


def test_a_failed_delivery_of_a_switched_off_account_is_taken(ready) -> None:
    """It is honoured while the account is off, so it is not counted as dropped."""

    class Failing(_Platform):
        EVENT_EFFECTS = {**inbound._Net.EVENT_EFFECTS, "made.failed": EventEffect.DELIVERY_FAILED}

        async def receive(self, headers, body):
            return tuple(
                replace(item, kind="made.failed") if item.external_id == "m-failed" else item
                for item in await super().receive(headers, body)
            )

    async def body() -> None:
        world = await _platform(ready, ("off", "made-app"))
        failing = Failing()
        failing.config = world.adapter.config
        failing.names = world.adapter.names
        world.host._registry.adapter = failing
        key = await _address(world, "off")
        await _disconnect(world, "off")
        answer = await _post(
            world, key, _body(("off", "m-failed"), ("off", "m-word")), "made-app")
        assert (answer.status, answer.taken, answer.dropped) == (200, 1, 1)
        assert await ready.migrator.fetch_text(
            "select count(*)::text from conv_delivery_reports where "
            f"tenant_id = '{world.ctx.tenant_id}' and external_id = 'm-failed'") == "1"

    run(body())


def test_one_accounts_fault_is_asked_again_and_the_others_are_kept(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _platform(ready, ("one", "made-app"), ("two", "made-app"))
        key = await _address(world, "one", "two")
        keep = world.host._keep

        async def fails_for_one(ctx, account, *args):
            if account.handle == "one":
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
    from kazsocial.composition import RuntimeNeeds, build_runtime
    from test_start import MemoryVault

    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries,
        modules=ready.started.modules, secrets=MemoryVault({}), models=None,
    ))

    async def body() -> None:
        answer = await runtime.host.receive_webhook("no-such-key", "POST", {}, {}, b"{}")
        assert answer.status == 401

    run(body())


# -- G: approvals of different accounts do not wait for each other ------------


async def _also(world, *, account_id=None, person_id=None, label: str):
    """One more approved reply in the same organisation: another account, or the same one."""
    now = datetime.now(timezone.utc)
    store = world.store
    if account_id is None:
        account_id = await store.save_account(world.ctx, ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=WorkspaceId(UUID(world.workspace)),
            network=NetworkId("x.network"), external_id=f"acct-{label}-{uuid4().hex[:8]}", handle=label,
            status=AccountStatus.CONNECTED, connected_at=now, reply_window=ReplyWindow.NONE,
        ))
        person_id = None
    if person_id is None:
        person_id = await store.upsert_person(world.ctx, NetworkPerson(
            id=NetworkPersonId(new_id()), account_id=account_id, network=NetworkId("x.network"),
            external_user_id=f"person-{label}", handle=label, first_seen=now, last_seen=now,
        ))
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account_id, network=NetworkId("x.network"),
        kind="conversations.mention", external_id=f"post-{label}",
        visibility=Visibility.PUBLIC, occurred_at=now, received_at=now, person_id=person_id,
        text="hello", language="en",
    )
    await store.advance_intake(world.ctx, IntakeCursor(
        id=new_id(), account_id=account_id, stream=f"s-{label}",
        receive_via=IntakeReceive.POLLING, cursor=label, last_polled_at=now,
    ), (interaction,))
    draft_id = DraftId(new_id())
    await store.create_draft(world.ctx, Draft(
        id=draft_id, account_id=account_id, action=world.action,
        state=DraftState.DRAFTING, created_at=now, in_reply_to=interaction.id,
    ), DraftVersion(
        id=new_id(), draft_id=draft_id, number=1, text=f"Wording {label}.", language="en",
        written_at=now, by_agent=True,
    ))
    other = SimpleNamespace(**vars(world))
    other.account_id, other.person_id, other.interaction = account_id, person_id, interaction
    other.draft_id, other.label = draft_id, label
    return other


async def _approved(world):
    """A waiting run whose request a reviewer approved."""
    parts = await repair._matrix_waiting(world)
    await repair._matrix_approve(world, parts.request)
    return parts.waiting


class _Held(repair._MatrixSender):
    """The platform does not answer the replies named in ``held`` until released."""

    def __init__(self, floors) -> None:
        super().__init__(floors)
        self.held: set[str] = set()
        self.release = asyncio.Event()
        self.started: list[str] = []

    async def reply(self, ctx, permit, account_id, in_reply_to, content):
        self.started.append(content.text)
        if content.text in self.held:
            await self.release.wait()
        return await super().reply(ctx, permit, account_id, in_reply_to, content)


async def _held_world(ready, label: str):
    world = await repair._matrix_world(ready, label=label)
    sender = _Held(world.sender._floors)
    world.sender = world.flows._network = world.governor._network = sender
    return world


async def _until(condition, seconds: float = 20.0) -> None:
    async def wait():
        while not condition():
            await asyncio.sleep(0.05)

    await asyncio.wait_for(wait(), seconds)


def test_a_hanging_approved_send_delays_no_other_account(ready) -> None:
    async def body() -> None:
        world = await _held_world(ready, "hang")
        world.sender.held = {"First wording."}
        await _approved(world)
        behind = await _also(world, account_id=world.account_id, label="same-account")
        await _approved(behind)
        await _approved(await _also(world, label="other-account"))
        resume = asyncio.create_task(world.flows._resume_completed(world.ctx))
        try:
            await _until(lambda: "Wording other-account." in world.sender.sent)
            # Approved while the first still hangs: picked up without waiting for it.
            await _approved(await _also(world, label="later-account"))
            await _until(lambda: "Wording later-account." in world.sender.sent)
            # The hanging account keeps its order: its next one has not started.
            assert "Wording same-account." not in world.sender.started
        finally:
            world.sender.release.set()
        assert await resume == 4
        sent = world.sender.sent
        assert sent.index("First wording.") < sent.index("Wording same-account.")
        assert sorted(sent) == sorted(set(sent)) and len(sent) == 4

    run(body())


def test_a_send_past_its_deadline_cancels_no_other(ready) -> None:
    async def body() -> None:
        world = await _held_world(ready, "deadline")
        world.sender.held = {"First wording."}
        world.flows.item_deadline_s = 3.0
        await _approved(world)
        await _approved(await _also(world, label="beside"))
        assert await asyncio.wait_for(world.flows._resume_completed(world.ctx), 40) == 1
        assert world.sender.sent == ["Wording beside."]

    run(body())


def test_one_failed_approval_cancels_no_send_under_way(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _held_world(ready, "fault")
        await _approved(world)
        other = await _also(world, label="under-way")
        await _approved(other)
        world.sender.held = {"Wording under-way."}
        apply = world.flows._apply_completion
        failed = asyncio.Event()

        async def fails_for_one(ctx, event):
            if str(world.interaction.id) in str(event["payload"]):
                await _until(lambda: world.sender.started)
                failed.set()
                raise RuntimeError("made-up fault")
            return await apply(ctx, event)

        monkeypatch.setattr(world.flows, "_apply_completion", fails_for_one)
        resume = asyncio.create_task(world.flows._resume_completed(world.ctx))
        await asyncio.wait_for(failed.wait(), 20)
        await asyncio.sleep(0.3)
        assert not resume.done()
        world.sender.release.set()
        with pytest.raises(RuntimeError):
            await resume
        assert world.sender.sent == ["Wording under-way."]

    run(body())


def test_cards_that_hang_delay_no_other_accounts_approval(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _held_world(ready, "cards")
        stuck = await repair._matrix_waiting(world)
        await ready.migrator.execute(
            f"update flow_runs set cards_sent_at = null where id = '{stuck.waiting.id}'")
        await _approved(await _also(world, label="not-stuck"))
        release = asyncio.Event()

        async def hangs(ctx, waiting):
            await release.wait()
            return True

        monkeypatch.setattr(world.flows, "_drain_card", hangs)
        resume = asyncio.create_task(world.flows._resume_completed(world.ctx))
        try:
            await _until(lambda: "Wording not-stuck." in world.sender.sent)
        finally:
            release.set()
        assert await resume == 1

    run(body())


def test_no_more_run_at_once_than_the_pool_serves(ready, monkeypatch) -> None:
    async def body() -> None:
        world = await _held_world(ready, "bound")
        await _approved(world)
        for number in range(3):
            await _approved(await _also(world, label=f"bound-{number}"))
        world.sender.held = {"First wording.", *(f"Wording bound-{n}." for n in range(3))}
        monkeypatch.setattr(type(ready.app), "pool_limit", property(lambda self: 3))
        resume = asyncio.create_task(world.flows._resume_completed(world.ctx))
        try:
            await _until(lambda: len(world.sender.started) == 2)
            await asyncio.sleep(2.5)
            assert len(world.sender.started) == 2
        finally:
            world.sender.release.set()
        assert await resume == 4

    run(body())


def test_the_worker_does_not_end_a_resume_that_bounds_its_own_sends(ready) -> None:
    class _Flows(repair._Flows):
        item_deadline_s = 0.1
        ended = False

        async def _resume_completed(self, ctx) -> int:
            await asyncio.sleep(0.5)
            self.ended = True
            return 1

    async def body() -> None:
        ctx, store = await inbound._org(ready)
        flows = _Flows()
        host = Host(inbound._Routes(inbound._Net(), "polling"), store, flows,
                    item_deadline_s=0.1)
        worker = RuntimeWorker(host, flows, organisations=(ctx,))
        await worker.pass_once()
        assert flows.ended

    run(body())
