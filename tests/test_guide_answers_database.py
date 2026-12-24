"""Guide answers that only a database can prove: Bluesky 5 and Slack 24.

The reply window runs the real send path: the flow service, the governor, the
effect journal and ``kazsocial_private_send_allowed``. The network is a double
whose ``capabilities`` the test sets. The code store is the production one.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.conversations.ports import NetworkCapabilities, NetworkId, ReplyWindow
from test_runtime_repair import (
    _dm_account,
    _dm_draft,
    _dm_org,
    _dm_person,
    _window_interaction,
    ready,  # noqa: F401 - the module fixture
    run,
)

ROOT = Path(__file__).resolve().parents[1]
_CODE_TENANT = "00000000-0000-7000-8000-0000000002a1"


def test_only_an_explicit_false_means_no_reply_window(ready: SimpleNamespace) -> None:  # noqa: F811
    run(_windows(ready))


async def _windows(ready: SimpleNamespace) -> None:
    world = await _dm_org(ready)
    default = NetworkCapabilities(network=NetworkId("x.network")).reply_window
    assert default is None

    async def send(label: str, capability, window: ReplyWindow, ends=None) -> str:
        """"done", or the policy that refused before a permit."""
        world.net.reply_window = capability
        account, now = await _dm_account(world.store, world.ctx, label, window)
        person = await _dm_person(world.store, world.ctx, account, label, now)
        when = None if ends is None else now + ends
        interaction = await _window_interaction(world, account, person, now, when)
        draft = await _dm_draft(
            world.store, world.ctx, account, interaction.id, label, now,
            conversation_id=interaction.conversation_id,
        )
        before = len(world.net.sent)
        try:
            result = await world.flows.send_private(world.ctx, account, person, draft)
        except PolicyRefused as refused:
            assert len(world.net.sent) == before
            return refused.policy_id
        assert result.outcome is Outcome.DONE and len(world.net.sent) == before + 1
        return "done"

    refused = "conversations.floor.reply_window"
    unknown = ReplyWindow.UNKNOWN
    assert await send("none-unknown", default, unknown) == refused
    assert await send("false-unknown", False, unknown) == "done"
    assert await send("true-unknown", True, unknown) == refused
    assert await send("none-none", None, ReplyWindow.NONE) == "done"
    hour = timedelta(hours=1)
    for capability, label in ((None, "n"), (False, "f"), (True, "t")):
        assert await send(f"{label}-in", capability, ReplyWindow.TIMED, hour) == "done"
        assert await send(f"{label}-out", capability, ReplyWindow.TIMED, -hour) == refused


def test_both_guides_tell_the_three_states() -> None:
    """The names come from the code the test above drives."""
    for suffix, words in (("", ("has three values", "Only an explicit `False`")),
                          (".ar", ("له ثلاث قيم", "`False` الصريحة وحدها"))):
        text = (ROOT / "docs" / f"10-developer-guide{suffix}.md").read_text(encoding="utf-8")
        found = [p for p in text.split("\n\n") if words[0] in p]
        assert len(found) == 1, suffix
        paragraph = " ".join(found[0].split())
        for token in (*words, "`reply_window`", "`NetworkCapabilities`", "`True`", "`False`",
                      f"`{NetworkCapabilities(network=NetworkId('x.network')).reply_window}`",
                      "`ConnectedAccount.reply_window`", "`finish_connect`",
                      f"`{ReplyWindow.UNKNOWN.value}`"):
            assert token in paragraph, (suffix, token)


def test_the_production_store_replaces_the_earlier_code(ready: SimpleNamespace) -> None:  # noqa: F811
    run(_replaced_code(ready))


async def _replaced_code(ready: SimpleNamespace) -> None:
    from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
    from kazsocial.modules.channels.ports import ChatType

    user, member, connection = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_CODE_TENANT}', 'replacedcode', 'Code', 'رمز', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', '{user}@madeup.test', '{user}@madeup.test', 'Code')"
    )
    await ready.migrator.execute(
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{member}', '{_CODE_TENANT}', '{user}', 'active', 'Code')"
    )
    await ready.migrator.execute(
        "insert into channel_connections (id, tenant_id, kind, name, status) values "
        f"('{connection}', '{_CODE_TENANT}', 'staff.desk', 'codes-{connection}', 'disabled')"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(_CODE_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="replaced-code",
    )
    store = PostgresChannelLinks({"database": ready.app})
    first = await store.issue_code(ctx, member, "staff.desk", connection)
    second = await store.issue_code(ctx, member, "staff.desk", connection)

    async def redeem(code: str):
        return await store.redeem_code(
            ctx, connection, code, "sender", ChatType.DIRECT, "chat",
        )

    assert first.code != second.code
    assert await redeem(first.code) is None
    assert await redeem(second.code) is not None
