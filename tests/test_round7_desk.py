"""Round 7 repairs: the master key, LINE's sign-in, card delivery, link codes.

Findings 8 to 13 of the round 7 review. No live host: the platforms and the chat
apps are stand-ins.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

import test_round4_approval as round4
import test_round6b_desk as round6
import test_runtime_repair as repair
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, KillSwitchEngaged, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.channels.ports import ChatType, IncomingMessage, MessageKind
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.ports import KillScope
from kazsocial.modules.security.adapters.kms_local import LocalMasterKey
from kazsocial.modules.security.adapters.signing import HmacSha256Signer
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.modules.security.ports import (
    KeyPurpose, SecretRef, SecretRefId, SecretValue, WrappedKey,
)
from kazsocial.modules.storage.ports import CouldNotTell
from kazsocial.testing.permits import _permit_for_check
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)

sys.path.append(str(Path(__file__).resolve().parents[1] / "examples" / "line"))

from kazsocial_line_network import simulator as line  # noqa: E402
from kazsocial_line_network.adapters.network import LineNetwork  # noqa: E402


# -- LINE, with a made-up database ----------------------------------------------


class _LineRows:
    """The one row LINE reads: where the account's access token is."""

    def __init__(self, ref_id) -> None:
        self.ref_id = ref_id

    async def transaction(self, ctx, work):
        del ctx
        ref_id = self.ref_id

        class Session:
            async def fetch_all(self, sql, args=()):
                del sql, args
                return [{"access_token_ref": ref_id}]

        return await work(Session())


async def _line_send(adapter, tenant):
    from kazsocial.modules.conversations.ports import OutgoingContent

    account = uuid4()
    permit = _permit_for_check(tenant, "line.send", "line.network", str(account), str(uuid4()), "d")
    content = OutgoingContent("made up answer", "en", extras={"effect_id": uuid4()})
    ctx = Context(tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="line-7")
    return await adapter.send_private(ctx, permit, account, line.USER, content)


# -- finding 8: a key file that cannot be read now ------------------------------


async def _tenant(ready) -> Context:
    tenant = new_id()
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'key-{tenant.hex[-12:]}', 'Key', 'مفتاح', 'company')"
    )
    return Context(tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, uuid4()),
                   trace_id="key-7")


@pytest.mark.parametrize("how", ["not-there", "a-folder"])
def test_an_unreadable_key_file_keeps_the_line_reply(ready, tmp_path, how) -> None:
    async def scenario() -> None:
        ctx = await _tenant(ready)
        key = tmp_path / "master.key"
        key.write_bytes(bytes(range(32)))
        vault = BuiltinVault({"database": ready.app, "master_key_path": str(key)})
        ref = await vault.put(ctx, "line-token", SecretValue("made-up"), purpose="channel")
        key.unlink()
        if how == "a-folder":
            key.mkdir()
        sim = line.LineSimulator()
        adapter = LineNetwork({"database": _LineRows(ref.id), "secrets": vault, "http": sim})
        with pytest.raises(RefusedBeforeEffect) as refused:
            await _line_send(adapter, ctx.tenant_id)
        assert refused.value.reason == "could_not_tell"
        assert sim.requests == []
        # The encrypting side says the same, so nothing is dropped there either.
        with pytest.raises(CouldNotTell):
            await vault.seal_value(ctx, SecretValue("made-up"), aad=b"a")
        with pytest.raises(CouldNotTell):
            await vault.put(ctx, "another", SecretValue("made-up"), purpose="channel")

    run(scenario())


@pytest.mark.parametrize("config", [{}, {"short": True}], ids=["no-path", "short-key"])
def test_a_wrong_key_configuration_is_still_an_error(ready, tmp_path, config) -> None:
    async def scenario() -> None:
        ctx = await _tenant(ready)
        given = {"database": ready.app}
        if config:
            (tmp_path / "short.key").write_bytes(b"short")
            given["master_key_path"] = str(tmp_path / "short.key")
        with pytest.raises(ConfigError):
            await LocalMasterKey(given).wrap(ctx, KeyPurpose.VAULT, bytes(32))

    run(scenario())


# -- finding 10: a read that does not come back ---------------------------------


class _KeyRow:
    async def transaction(self, ctx, work):
        del ctx

        class Session:
            async def fetch_one(self, sql, args=()):
                del sql, args
                return {"id": uuid4(), "status": "active"}

        return await work(Session())


def test_a_stalled_key_read_stops_nothing_else_and_ends(monkeypatch, tmp_path) -> None:
    key = tmp_path / "stalled.key"
    key.write_bytes(bytes(32))
    release, ended = threading.Event(), threading.Event()
    read = Path.read_bytes

    def stalled(self):
        if self == key:
            # The limit only ends the test when the repair is missing.
            release.wait(20)
            ended.set()
        return read(self)

    monkeypatch.setattr(Path, "read_bytes", stalled)
    monkeypatch.setattr(LocalMasterKey, "_READ_DEADLINE_S", 1.0, raising=False)
    kms = LocalMasterKey({"database": _KeyRow(), "master_key_path": str(key)})
    wrapped = WrappedKey(uuid4(), 1, bytes(60))
    ctx = SimpleNamespace(tenant_id=uuid4())

    async def scenario() -> None:
        ran = []

        async def other() -> None:
            await asyncio.sleep(0.05)
            ran.append(ended.is_set())

        task = asyncio.create_task(other())
        with pytest.raises(CouldNotTell):
            await kms.unwrap(ctx, wrapped)
        await task
        assert ran == [False], "the loop waited for the file"

    try:
        run(scenario())
    finally:
        release.set()


# -- finding 8, elsewhere: a failed read is not a refusal -----------------------


class _FailingVault:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def resolve(self, ctx, ref):
        del ctx, ref
        raise self.error


def test_the_signer_does_not_answer_from_a_failed_read() -> None:
    signer = HmacSha256Signer({"secrets": _FailingVault(CouldNotTell("the key"))})
    ref = SecretRef(SecretRefId(uuid4()))
    with pytest.raises(CouldNotTell):
        run(signer.verify(None, ref, {}, b""))
    with pytest.raises(CouldNotTell):
        run(signer.sign(None, ref, b"", message_id="m", timestamp=datetime.now(timezone.utc)))


@pytest.mark.parametrize("error", [CouldNotTell("the key"), RuntimeError("the vault is away")],
                         ids=["unreadable", "fault"])
def test_the_mastodon_example_keeps_a_reply_whose_token_was_not_read(error) -> None:
    from kazsocial_mastodon_network.adapters.network import MastodonNetwork, post_reply

    class Settings:
        async def value(self, ctx, key):
            del ctx
            return {"mastodon.account.bot": "true"}.get(key, "read_18_December_2026")

    class Http:
        async def request(self, ctx, request):
            raise AssertionError("nothing may leave")

    adapter = MastodonNetwork({
        "http": Http(), "settings": Settings(), "secrets": _FailingVault(error),
        "token_ref": f"secret://{uuid4()}", "base_url": "http://127.0.0.1:9",
    })
    tenant, account = TenantId(uuid4()), uuid4()
    permit = _permit_for_check(
        tenant, "mastodon.reply", "mastodon.network", str(account), str(uuid4()), "d")
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(post_reply(adapter, SimpleNamespace(tenant_id=tenant), permit, account, "1",
                       SimpleNamespace(text="made up")))
    assert refused.value.reason == "could_not_tell"


# -- finding 9: LINE says the access token is no longer good --------------------


def test_lines_401_asks_for_a_new_sign_in_and_a_403_does_not() -> None:
    sim = line.LineSimulator()
    adapter = LineNetwork({**line.check_doubles(), "http": sim})
    sim.status, sim.message_text = 401, "Authentication failed. Confirm that the access token."
    with pytest.raises(CredentialsRefused):
        run(_line_send(adapter, TenantId(uuid4())))
    sim.status, sim.message_text = 403, "Access to this API is not available for your account"
    assert run(_line_send(adapter, TenantId(uuid4()))).outcome is Outcome.REFUSED


# -- finding 11: one desk never holds back the reviewers of the others ----------


async def _two_desks(ready):
    """A telegram and a teams connection, one reviewer on each."""
    from kazsocial.composition import DeskDirectory

    world = await repair._card_world(ready)
    tenant = repair._RESUME_TENANT
    teams, secret = await repair._second_channel(ready, "channel.teams", "teams")
    second = await repair._reviewer(ready, tenant, "second")
    await repair._link_member(ready, second, teams, "teams-user", "chat-teams")
    world.telegram = repair._PressCards(ready.vault, "chat-resume", "staff-resume", "hook-secret")
    world.teams = repair._PressCards(ready.vault, "chat-teams", "teams-user", secret)
    world.directory = DeskDirectory(
        ready.app, world.store,
        repair._Channels({"channel.telegram": world.telegram, "channel.teams": world.teams}),
        world.governor._open_request, world.governor._mark_executed,
        registries=ready.started.registries, effects=world.flows._effects,
    )

    async def sender(label: str):
        case = await repair._waiting_card_run(ready, world, label, f"The wording of {label}.")
        interaction = await world.store.get_interaction(world.ctx, case.interaction)
        draft = await world.store.get_draft(world.ctx, case.draft)
        version = (await world.store.versions(world.ctx, case.draft))[-1]

        async def send():
            return await world.directory.send_card(
                world.ctx, interaction, case.request, draft, version)

        return send

    world.sender_for = sender
    return world


def test_a_stopped_or_failing_desk_keeps_no_card_from_the_others(ready) -> None:
    async def scenario() -> None:
        world = await _two_desks(ready)
        tenant = repair._RESUME_TENANT
        stopped = new_id()
        await ready.migrator.execute(
            "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
            f"('{stopped}', '{tenant}', 'stopped', 'Stopped', 'متوقف');\n"
            f"update channel_connections set workspace_id = '{stopped}' "
            f"where id = '{world.connection}'")
        switches = PostgresKillSwitch({"database": ready.app})

        send = await world.sender_for("desk-stopped")
        switch = await switches.engage(
            world.ctx, KillScope.WORKSPACE, "stop", scope_id=stopped)
        for _again in range(2):
            with pytest.raises(KillSwitchEngaged):
                await send()
            assert world.telegram.cards == []
            assert len(world.teams.cards) == 1, "sent once, and only once"
        await switches.release(world.ctx, switch.id, "go")
        assert [item.outcome for item in await send()] == [Outcome.DONE, Outcome.DONE]
        assert len(world.telegram.cards) == 1 and len(world.teams.cards) == 1

        # A desk that cannot be read, visited first.
        send = await world.sender_for("desk-unread")
        desk = world.directory.desks[str(world.connection)]
        whole = desk._open

        async def unread(ctx):
            raise CouldNotTell("the connection")

        desk._open = unread
        with pytest.raises(CouldNotTell):
            await send()
        assert len(world.telegram.cards) == 1 and len(world.teams.cards) == 2
        desk._open = whole
        await send()
        assert len(world.telegram.cards) == 2 and len(world.teams.cards) == 2

        # The organisation's own stop still stops every desk.
        send = await world.sender_for("all-stopped")
        switch = await switches.engage(world.ctx, KillScope.TENANT, "stop")
        with pytest.raises(KillSwitchEngaged):
            await send()
        assert len(world.telegram.cards) == 2 and len(world.teams.cards) == 2
        await switches.release(world.ctx, switch.id, "go")

    run(scenario())


# -- finding 12: a code seen outside a direct chat is spent ---------------------


def _says(sender: str, code: str, chat_type: ChatType) -> IncomingMessage:
    return IncomingMessage(
        kind=MessageKind.TEXT, chat_id=sender, chat_type=chat_type, sender_id=sender,
        external_id=str(uuid4()), received_at=datetime.now(timezone.utc), text=f"/link {code}",
    )


def test_a_code_shown_in_a_group_is_spent_past_the_attempt_limit(ready) -> None:
    async def scenario() -> None:
        world = await round6._world(ready, "group-code")
        desk = world.real_desk
        member = await round4.approval._member(world, "linking")
        code = await desk.issue_code(world.ctx, member)
        for attempt in range(8):
            await desk._store.take_attempt(world.ctx, "channel.telegram", "guesser")

        async def links(state: str) -> str:
            return await ready.migrator.fetch_text(
                f"select count(*)::text from channel_links where member_id = '{member}' "
                f"and {state}")

        # Over the limit in a direct chat, the code is not read at all.
        await round6._receive(world, _says("guesser", code, ChatType.DIRECT))
        assert await links("verification_code_hash is not null and revoked_at is null") == "1"
        await round6._receive(world, _says("guesser", code, ChatType.GROUP))
        assert await links("verification_code_hash is not null") == "0"
        await round6._receive(world, _says("member-chat", code, ChatType.DIRECT))
        assert await links("verified_at is not null") == "0"

    run(scenario())


# -- finding 13: the record of a card names the chat it went to -----------------


def test_an_owed_record_names_the_chat_the_card_went_to(ready) -> None:
    async def scenario() -> None:
        world = await round6._world(ready, "moved-chat")
        desk = world.real_desk

        async def broken(*args, **kwargs):
            raise RuntimeError("the database is briefly away")

        note, desk._note = desk._note, broken
        (first,) = await round4._offer(world)
        desk._note = note
        assert first.outcome is Outcome.DONE, first.detail
        await desk._store.set_direct_chat(world.ctx, first.link_id, "another-chat")
        await desk.clear_cards(world.ctx)
        assert await ready.migrator.fetch_text(
            "select string_agg(external_chat_id, ',') from channel_messages "
            f"where approval_request_id = '{world.request}'") == "u1"

    run(scenario())
