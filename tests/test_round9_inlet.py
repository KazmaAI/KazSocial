"""Round 9, the inlet (docs/progress-round9-inlet.md).

A shared webhook address whose organisations are not all open, a request to
stop that names no account, one organisation's wait, and housekeeping that
hangs. Every platform here is made up.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

import test_gap_webhook as hook
import test_inbound_events as inbound
from kazsocial.composition import build_runtime
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.conversations.services.private import PrivateTextService
from kazsocial.modules.runtime.services import host as intake
from kazsocial.modules.runtime.services import webhooks
from test_round7_inlet import _Shared, _items, _org, _said, _shared, _texts, _two_organisations
from test_runtime_composition import _needs
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

#: Far longer than anything here takes: what has not ended by then is hanging.
_HANGS_S = 90


class _Named(_Shared):
    """The sender has a handle and a name, and a message may be an edit."""

    async def receive(self, headers, body):
        del headers
        return tuple(
            inbound._message(
                item["id"], account=item["account"], person=item.get("person", "p1"),
                text=item.get("text", "my words"), handle="their-handle",
                display_name="Their Name",
                **({"edited_at": datetime.fromisoformat(item["edited"])}
                   if "edited" in item else {}),
            )
            for item in json.loads(body)
        )


async def _people(ready, world) -> str:
    return str(await ready.migrator.fetch_text(
        "select coalesce(string_agg(external_user_id || '/' || handle || '/' || display_name "
        "|| '/' || array_to_string(tags, '+'), ',' order by external_user_id), '') "
        f"from conv_people where tenant_id = '{world.ctx.tenant_id}'"))


async def _hang(*args, **kwargs):
    await asyncio.Event().wait()


# -- 1: a configured holder that cannot be looked at --------------------------


@pytest.mark.parametrize("how", ["suspended", "closed"])
def test_an_unnamed_message_is_not_given_out_beside_an_address_that_is_not_open(
    ready, caplog, how,  # noqa: F811
) -> None:
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, f"r9-{how}")
        if how == "suspended":
            await ready.migrator.execute(
                f"update tenants set status = 'suspended' where id = '{second.ctx.tenant_id}'")
        else:
            await second.host.close_webhook(second.ctx, second.accounts[f"r9-{how}-b"].id)
        caplog.set_level(logging.WARNING)
        reply = await _shared(first, keys, _items(
            {"account": "", "id": "m1"}, _said(f"r9-{how}-a", "m2")))
        # The named message is taken. The other may be the one not open.
        assert (reply.status, reply.taken, reply.dropped) == (200, 1, 1)
        assert await _texts(ready, first) == "m2=my words"
        assert await _texts(ready, second) == ""
        assert "is not open" in caplog.text
        assert not any(key in caplog.text for key in keys)
        assert "my words" not in caplog.text

    run(body())


# -- 2: a request to stop that names no account -------------------------------


def test_an_unnamed_request_to_stop_reaches_every_account_that_verified(ready) -> None:  # noqa: F811
    async def body() -> None:
        first = await _org(ready, "r9-stop-a", adapter=_Named)
        second = await _org(ready, "r9-stop-b")
        keys = [await hook._address(first, "r9-stop-a"), await hook._address(second, "r9-stop-b")]
        reply = await _shared(first, keys, _items({"account": "", "id": "m1", "text": "stop"}))
        assert (reply.status, reply.taken, reply.dropped) == (200, 0, 1)
        for world in (first, second):
            assert await _texts(ready, world) == ""
            # The platform's id and the request: no word, handle or name.
            assert await _people(ready, world) == "p1/p1//never_reply"

    run(body())


def test_an_unnamed_request_to_stop_is_kept_while_a_secret_is_unreadable(ready) -> None:  # noqa: F811
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "r9-wait")
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        reply = await _shared(first, keys, _items({"account": "", "id": "m1", "text": "stop"}))
        assert (reply.status, reply.taken) == (503, 0)
        assert await _texts(ready, first) == ""
        assert (await _people(ready, first)).endswith("/never_reply")

    run(body())


def test_an_edit_held_back_is_still_taken_when_it_comes_again(ready) -> None:  # noqa: F811
    """Honouring a stop early must not withdraw words the retry would replace."""
    async def body() -> None:
        first = await _org(ready, "r9-edit-a", adapter=_Named)
        second = await _org(ready, "r9-edit-b")
        keys = [await hook._address(first, "r9-edit-a"), await hook._address(second, "r9-edit-b")]
        sent = _items(_said("r9-edit-a", "m1"))
        assert (await hook._post(first, keys[0], sent, "app-secret")).status == 200
        await ready.migrator.execute(
            f"update conv_accounts set webhook_secret_ref = '{uuid4()}' "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        edit = _items({
            "account": "", "id": "m1", "text": "new words",
            "edited": datetime.now(timezone.utc).isoformat(),
        })
        assert (await _shared(first, keys, edit)).status == 503
        assert await _texts(ready, first) == "m1=my words"
        # The other's account no longer verifies, so the message has one owner.
        await ready.migrator.execute(
            "update conv_accounts set webhook_secret_ref = null "
            f"where tenant_id = '{second.ctx.tenant_id}'")
        assert (await _shared(first, keys, edit)).status == 200
        assert await _texts(ready, first) == "m1=new words"

    run(body())


# -- 10: one organisation's wait -----------------------------------------------


def test_a_stalled_storage_does_not_hold_up_another_organisation(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "r9-store")
        take = first.host._take

        async def stalled(ctx, *args, **kwargs):
            if ctx.tenant_id == first.ctx.tenant_id:
                await _hang()
            return await take(ctx, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_STORE_WAIT_S", 15.0, raising=False)
        monkeypatch.setattr(first.host, "_take", stalled)
        sent = _items(_said("r9-store-a", "m1"), _said("r9-store-b", "m2"))
        reply = await asyncio.wait_for(_shared(first, keys, sent), _HANGS_S)
        assert reply.status == 503
        assert await _texts(ready, first) == ""
        assert await _texts(ready, second) == "m2=my words"
        monkeypatch.setattr(first.host, "_take", take)
        again = await _shared(first, keys, sent)
        assert again.status == 200
        assert await _texts(ready, first) == "m1=my words"
        assert await _texts(ready, second) == "m2=my words"

    run(body())


def test_a_stalled_verification_is_not_known_and_holds_up_nobody(
    ready, monkeypatch,  # noqa: F811
) -> None:
    async def body() -> None:
        first, second, keys = await _two_organisations(ready, "r9-verify")
        verified = first.host._verified

        async def stalled(ctx, *args, **kwargs):
            if ctx.tenant_id == second.ctx.tenant_id:
                await _hang()
            return await verified(ctx, *args, **kwargs)

        monkeypatch.setattr(webhooks, "_VERIFY_WAIT_S", 15.0, raising=False)
        monkeypatch.setattr(first.host, "_verified", stalled)
        reply = await asyncio.wait_for(_shared(first, keys, _items(
            _said("r9-verify-a", "m1"),
            {"account": "", "id": "m3", "text": "stop", "person": "p2"},
        )), _HANGS_S)
        assert reply.status == 503
        assert await _texts(ready, first) == "m1=my words"
        assert await _texts(ready, second) == ""
        assert "p2/p2//never_reply" in await _people(ready, first)

    run(body())


# -- 11: housekeeping that hangs or fails --------------------------------------


@pytest.mark.parametrize("how", ["hangs", "fails"])
def test_one_network_never_keeps_the_next_from_its_content_limit(monkeypatch, how) -> None:
    cleared: list[str] = []

    class _Registry:
        def content_limits(self):
            return {"made.first": timedelta(days=1), "made.second": timedelta(days=1)}

    class _Store:
        async def clear_content_older_than(self, ctx, network, age):
            if network == "made.first":
                if how == "fails":
                    raise RuntimeError("made up")
                await _hang()
            cleared.append(network)
            return 1

    async def body() -> None:
        monkeypatch.setattr(intake, "CLEARING_TIMEOUT_S", 0.5, raising=False)
        host = intake.Host(_Registry(), _Store(), None)
        ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
        for _ in range(2):
            with pytest.raises((RuntimeError, TimeoutError)):
                await asyncio.wait_for(host.apply_content_limits(ctx), _HANGS_S)
        assert cleared == ["made.second", "made.second"]

    run(body())


def test_a_hanging_clearing_does_not_keep_the_others_from_running(monkeypatch) -> None:
    ran: list[str] = []

    async def hanging(self, ctx):
        await _hang()

    async def erased(self, ctx):
        ran.append("erase")
        return 0

    async def limited(self, ctx):
        ran.append("limits")
        return 0

    async def body() -> None:
        monkeypatch.setattr(intake, "CLEARING_TIMEOUT_S", 0.5, raising=False)
        monkeypatch.setattr(PrivateTextService, "clear_expired_private_text", hanging)
        monkeypatch.setattr(intake.Host, "erase_due", erased)
        monkeypatch.setattr(intake.Host, "apply_content_limits", limited)
        runtime = build_runtime(_needs())
        ctx = Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(runtime.worker._maintenance(ctx), _HANGS_S)
        assert ran == ["erase", "limits"]
        # The worker's own limit on the whole run leaves each its time.
        assert runtime.worker._maintenance_timeout_s > 3 * 0.5

    run(body())
