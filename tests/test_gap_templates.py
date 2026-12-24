"""A template a platform approved, recorded and sent outside the reply window."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.ports import (
    MessageTemplateId,
    MessageTemplateRecord,
    NetworkCapabilities,
    NetworkId,
    ReplyWindow,
    TemplateName,
    TemplateStatus,
)
from kazsocial.modules.flows.ports import ApprovalPending

import test_private_approval as approval
import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

_BODY = "Your order is ready. طلبك جاهز."


class _Templates(repair._MatrixSender):
    """A network with a reply window that lets an approved template pass it."""

    def __init__(self, floors, store) -> None:
        super().__init__(floors)
        self._store = store
        self.templates: list = []

    async def capabilities(self, ctx, account_id):
        del ctx, account_id
        return NetworkCapabilities(
            network=NetworkId("x.network"), public_replies=True, private_messages=True,
            reply_window=True, approved_templates=True,
        )

    async def send_private(self, ctx, permit, account_id, person, content):
        named = None
        if content.template_id is not None:
            named = await self._store.template_name(ctx, account_id, content.template_id)
        self.templates.append(named)
        return await super().send_private(ctx, permit, account_id, person, content)


async def _closed(ready, label: str):
    """A private message whose reply window has ended."""
    world = await repair._matrix_world(
        ready, private=True, action="conversations.send_private", label=label,
    )
    sender = _Templates(world.sender._floors, world.store)
    world.sender = world.flows._network = world.governor._network = sender
    account = await world.store.get_account(world.ctx, world.account_id)
    await world.store.save_account(world.ctx, replace(account, reply_window=ReplyWindow.TIMED))
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    await ready.migrator.execute(
        "update conv_threads set reply_window_ends_at = "
        f"'{past.isoformat()}' where id = '{world.conversation_id}'")
    return world


def _record(world, **more) -> MessageTemplateRecord:
    given = dict(
        id=MessageTemplateId(new_id()), account_id=world.account_id,
        network=NetworkId("x.network"), external_id=f"tpl-{uuid4().hex[:8]}",
        name="order_ready", language="en", status=TemplateStatus.APPROVED, body=_BODY,
    )
    given.update(more)
    return MessageTemplateRecord(**given)


async def _send(world, draft_id):
    return await world.flows.send_private(
        world.ctx, world.account_id, world.person_id, draft_id)


async def _refused(world, draft_id) -> str:
    with pytest.raises(PolicyRefused) as refused:
        await _send(world, draft_id)
    assert world.sender.sent == []
    return refused.value.policy_id


def test_an_approved_template_passes_a_closed_window(ready) -> None:
    async def body() -> None:
        world = await _closed(ready, "tpl-sent")
        assert await _refused(world, world.draft_id) == "conversations.floor.reply_window"
        template = await world.store.record_template(world.ctx, _record(world))
        draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
        sent = await _send(world, draft_id)
        assert sent.outcome is Outcome.DONE
        assert world.sender.sent == [_BODY]
        assert world.sender.templates == [TemplateName("order_ready", "en")]

    run(body())


@pytest.mark.parametrize("status", [TemplateStatus.PENDING, TemplateStatus.REJECTED])
def test_a_template_the_platform_has_not_approved_is_not_used(ready, status) -> None:
    async def body() -> None:
        world = await _closed(ready, f"tpl-{status.value}")
        template = await world.store.record_template(world.ctx, _record(world, status=status))
        with pytest.raises(PolicyRefused):
            await world.flows.draft_template(world.ctx, world.interaction.id, template)
        assert await world.store.template_name(world.ctx, world.account_id, template) is None

    run(body())


def test_a_template_of_another_account_is_neither_used_nor_read(ready) -> None:
    async def body() -> None:
        world = await _closed(ready, "tpl-mine")
        other = await _closed(ready, "tpl-theirs")
        template = await other.store.record_template(other.ctx, _record(other))
        with pytest.raises(Exception):
            await world.flows.draft_template(world.ctx, world.interaction.id, template)
        assert await world.store.template_name(world.ctx, world.account_id, template) is None
        assert await other.store.template_name(
            other.ctx, world.account_id, template) is None

    run(body())


def test_a_draft_that_says_other_words_is_not_sent_as_the_template(ready) -> None:
    async def body() -> None:
        world = await _closed(ready, "tpl-words")
        record = _record(world)
        template = await world.store.record_template(world.ctx, record)
        draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
        # The platform changed the wording after the draft was made.
        await world.store.record_template(world.ctx, replace(record, body="Another wording."))
        assert await _refused(world, draft_id) == "conversations.floor.reply_window"

    run(body())


@pytest.mark.parametrize("closing", ["never_reply", "restricted"])
def test_an_opted_out_person_gets_no_template(ready, closing) -> None:
    async def body() -> None:
        world = await _closed(ready, f"tpl-{closing}")
        template = await world.store.record_template(world.ctx, _record(world))
        draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
        person = await world.store.get_person(world.ctx, world.person_id)
        changed = (
            replace(person, tags=("never_reply",)) if closing == "never_reply"
            else replace(person, restricted=True)
        )
        await world.store.upsert_person(world.ctx, changed)
        await _refused(world, draft_id)
        with pytest.raises(PolicyRefused):
            await world.flows.draft_template(world.ctx, world.interaction.id, template)

    run(body())


@pytest.mark.parametrize("meanwhile", ["nothing", "rejected"])
def test_a_template_waits_for_approval_like_any_private_send(ready, meanwhile) -> None:
    async def body() -> None:
        world = await _closed(ready, f"tpl-ask-{meanwhile}")
        await approval._set(world, "required", "governor.private_approval")
        record = _record(world)
        template = await world.store.record_template(world.ctx, record)
        draft_id = await world.flows.draft_template(world.ctx, world.interaction.id, template)
        world.flows._approvals = world.desk = approval._Desk(world)
        answer = await _send(world, draft_id)
        assert isinstance(answer, ApprovalPending)
        assert world.sender.sent == []
        if meanwhile == "rejected":
            await world.store.record_template(
                world.ctx, replace(record, status=TemplateStatus.REJECTED))
        (request,) = world.desk.requests
        await repair._matrix_approve(world, request)
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ([_BODY] if meanwhile == "nothing" else [])

    run(body())


def test_an_approved_template_needs_its_wording(ready) -> None:
    async def body() -> None:
        world = await _closed(ready, "tpl-bare")
        for more in ({"body": ""}, {"body": "  "}, {"name": ""}, {"external_id": " "}):
            with pytest.raises(ConfigError):
                await world.store.record_template(world.ctx, _record(world, **more))
        record = _record(world, status=TemplateStatus.PENDING, body="")
        first = await world.store.record_template(world.ctx, record)
        again = await world.store.record_template(
            world.ctx, replace(record, id=MessageTemplateId(new_id()),
                               status=TemplateStatus.APPROVED, body=_BODY))
        assert first == again
        stored = await world.store.get_template(world.ctx, first)
        assert stored.status is TemplateStatus.APPROVED and stored.approved_at is not None
        assert stored.body == _BODY

    run(body())


def test_the_adapter_is_lent_the_name_and_language_only(ready, monkeypatch) -> None:
    from kazsocial.composition import RuntimeNeeds, build_runtime
    from kazsocial.modules.networks.x.adapters.network import XNetwork
    from test_start import MemoryVault

    monkeypatch.setattr(XNetwork, "runtime_needs", {"store": ("template_name",)})
    runtime = build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries,
        modules=ready.started.modules, secrets=MemoryVault({}), models=None,
    ))
    lent = runtime.registry.network("x.network").config["store"]
    assert {name for name in dir(lent) if not name.startswith("_")} == {"template_name"}
