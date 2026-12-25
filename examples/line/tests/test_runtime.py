"""The whole path on a database, through the public calls only.

A signed webhook in, a card to a reviewer, the approval, one reply through the
simulator. Nothing leaves this machine: LINE, the chat app and the model are
in-process doubles.

It needs ``KAZSOCIAL_LINE_DSN``, the owner's connection string of a new database,
and ``line.network`` as an installed module. ``tests/test_line_example.py`` at
the root of KazSocial supplies both.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest

DSN = os.environ.get("KAZSOCIAL_LINE_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="set KAZSOCIAL_LINE_DSN")

from kazsocial import start  # noqa: E402
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role  # noqa: E402
from kazsocial.kernel.context import Actor, ActorKind, Context  # noqa: E402
from kazsocial.kernel.i18n import Locale  # noqa: E402
from kazsocial.kernel.ids import new_id  # noqa: E402
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId  # noqa: E402
from kazsocial.modules.conversations.ports import (  # noqa: E402
    AccountStatus, ConnectedAccount, ConnectedAccountId, Draft, DraftId, DraftState, DraftVersion,
    NetworkId, ReplyWindow,
)
from kazsocial.modules.flows.ports import (  # noqa: E402
    ApprovalPending, Flow, FlowApproval, FlowId, FlowStatus,
)
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore  # noqa: E402
from kazsocial.modules.models.adapters.ollama import OllamaProvider  # noqa: E402
from kazsocial.modules.profiles.services.profiles import (  # noqa: E402
    add_module, apply_profile, load_registered,
)
from kazsocial.modules.security.adapters.vault import BuiltinVault  # noqa: E402
from kazsocial.modules.security.ports import OutboundResponse, SecretValue  # noqa: E402
from kazsocial.modules.storage.adapters.postgres import (  # noqa: E402
    PostgresDatabase, PostgresMigrator,
)
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore  # noqa: E402
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (  # noqa: E402
    PostgresMemberStore, PostgresOrgStore, PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (  # noqa: E402
    GrantId, Principal, PrincipalKind, RoleGrant, Scope, ScopeKind, TenantKind, TenantRequest,
)
from kazsocial_line_network import simulator as line  # noqa: E402

HOOK = "made-up-chat-hook"
REVIEWER = 4242
RATE_WAIT_S = 2
SECOND = ("Umadeupbot2", "made-up-channel-secret-2", "made-up-access-token-2")


class Connections:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class ChatAndModel:
    """The chat app and the local model, in process."""

    def __init__(self) -> None:
        self.cards: list[dict] = []

    async def request(self, ctx, request):
        del ctx
        sent = json.loads(request.body) if request.body else {}
        if request.url.endswith("/api/chat"):
            answer = {"message": {"role": "assistant", "content": "A made-up answer."}, "done": True}
        else:
            self.cards.append(sent)
            answer = {"ok": True, "result": {"message_id": len(self.cards)}}
        return OutboundResponse(status=200, headers={}, body=json.dumps(answer).encode())


def approve_buttons(cards: list[dict]) -> list[str]:
    return [
        button["callback_data"]
        for card in cards if "reply_markup" in card
        for row in card["reply_markup"]["inline_keyboard"]
        for button in row if button["callback_data"].startswith("approve:")
    ]


async def until(found, what: str, seconds: float = 40):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = found()
        if asyncio.iscoroutine(value):
            value = await value
        if value:
            return value
        await asyncio.sleep(0.1)
    raise AssertionError(f"timed out: {what}")


class World:
    """One organisation that applied LINE's profile, with two connected accounts."""

    async def build(self, key_file) -> None:
        connections = Connections()
        connections.values["secret://owner"] = DSN
        migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
        started = await start(migrator, migrator)
        password = secrets.token_hex(16)
        await prepare_runtime_role(migrator, "kazsocial_line_app", password)
        connections.values["secret://app"] = f"{DSN} user=kazsocial_line_app password={password}"
        database = self.database = PostgresDatabase(
            {"dsn_ref": "secret://app", "secrets": connections})

        tenants = PostgresTenantStore({"database": PostgresDatabase(
            {"dsn_ref": "secret://owner", "secrets": connections})})
        tenant = await tenants.create_tenant(TenantRequest(
            name="Made Up Co", name_ar="شركة وهمية", slug="made-up-line", kind=TenantKind.COMPANY,
            owner_email="owner@example.test",
        ))
        profiles = load_registered(started.modules)
        written: list[str] = []
        apply_profile(
            profiles["line.profile"], profiles, started.modules, started.registries,
            str(tenant.id), written.append,
        )
        await migrator.execute(written[0])
        # The staff app is the organisation's choice, not the network profile's.
        answers = {
            name: await migrator.fetch_text(f"select {name}('{tenant.id}'::uuid)::text")
            for name in ("kazsocial_tenant_settings_json", "kazsocial_tenant_option_choices_json")
        }
        added: list[str] = []
        add_module(
            "channels", profiles, started.modules, started.registries, str(tenant.id), added.append,
            query=lambda sql: next(value for name, value in answers.items() if name in sql),
            options_on=("channel.telegram",),
        )
        await migrator.execute(added[0])

        stores = {"database": database}
        users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
        org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
        ctx = Context(
            tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="line",
            permissions=frozenset({"behaviour.manage"}),
        )
        owner = await users.find_by_email("owner@example.test")
        first = await members.member_for_user(ctx, owner.id)
        admin = Context(
            tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="line")
        # A new organisation starts held: nothing is sent until someone starts it.
        async def held(session):
            return await session.fetch_value(
                "select id from kill_switches where tenant_id = %s and scope = 'tenant'", (tenant.id,))

        await PostgresKillSwitch(stores).release(
            admin, await database.transaction(admin, held), "Start")
        workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
        ctx = self.ctx = ctx.in_workspace(workspace.id)
        person = await users.create_user("reviewer@example.test", "Reviewer", Locale.EN)
        member = await members.add_member(
            admin, person.id, email=person.email, display_name="Reviewer")
        reviewer = await roles.role_by_key(ctx, "reviewer")
        await roles.grant(admin, RoleGrant(
            id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
            role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
        ))

        key_file.write_bytes(secrets.token_bytes(32))
        vault = self.vault = BuiltinVault(
            {"database": database, "master_key_path": str(key_file)})

        async def put(name: str, value: str, purpose: str):
            return await vault.put(ctx, name, SecretValue(value), purpose=purpose)

        bot = await put("chat-bot-token", "made-up-bot-token", "channel")
        hook = await put("chat-webhook", HOOK, "channel")

        self.sim = line.LineSimulator()
        self.chat = ChatAndModel()
        self.runtime = build_runtime(RuntimeNeeds(
            database=database, registries=started.registries, modules=started.modules,
            secrets=vault, http=self.chat, allow_private=True, idle_s=0.2,
            models=OllamaProvider(
                {"base_url": "http://127.0.0.1:9", "model": "local", "http": self.chat}),
            module_config={
                "channel.telegram": {"base_url": "http://127.0.0.1:9"},
                "line.network": {"http": self.sim, "line_rate_wait_s": RATE_WAIT_S},
            },
        ))
        adapter = self.runtime.registry.network("line.network")

        connection = await self.runtime.connections.create_connection(ctx, ChannelConnection(
            id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
            adapter="channel.telegram", enabled=True,
            secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
        ))
        self.webhook_key = connection.settings["webhook_key"]
        desk = await self.runtime.directory.desk_for(ctx)
        code = await desk.issue_code(ctx, member.id)
        self.updates = 0
        await self.chat_update(message={
            "message_id": 1, "date": 0, "chat": {"id": REVIEWER, "type": "private"},
            "from": self._reviewer(), "text": f"/link {code}",
        })

        self.accounts, self.secrets = {}, {}
        for name, destination, signing, access in (
            ("one", line.DESTINATION, self.sim.secret, "made-up-access-token"),
            ("two", *SECOND),
        ):
            secret_ref = await put(f"line-secret-{name}", signing, "network")
            token_ref = await put(f"line-token-{name}", access, "network")
            account = ConnectedAccount(
                id=ConnectedAccountId(new_id()), workspace_id=workspace.id,
                network=NetworkId("line.network"), external_id=destination, handle=name,
                status=AccountStatus.CONNECTED,
                # Before the messages a test dates a few minutes back.
                connected_at=datetime.now(timezone.utc) - timedelta(hours=1),
                reply_window=ReplyWindow.TIMED, webhook_secret_ref=secret_ref.id,
            )
            await self.runtime.store.save_account(ctx, account)
            await adapter.save_token_ref(ctx, account.id, token_ref)
            self.accounts[name], self.secrets[name] = account, signing
        self.seen_cards: set[str] = set()
        self.flow_made = False
        await self.runtime.start()

    # -- the reviewer's chat app --------------------------------------------

    def _reviewer(self) -> dict:
        return {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}

    async def chat_update(self, **payload) -> None:
        self.updates += 1
        headers = {"x-telegram-bot-api-secret-token": HOOK}
        sent = json.dumps({"update_id": self.updates, **payload}).encode()
        await self.runtime.channels.receive_webhook(self.webhook_key, headers, {}, sent)

    async def card(self) -> str:
        """The approve button of the next new card."""
        def new():
            buttons = approve_buttons(self.chat.cards)
            return next((b for b in buttons if b not in self.seen_cards), None)

        found = await until(new, "an approval card")
        self.seen_cards.add(found)
        return found

    async def press(self, button: str) -> None:
        await self.chat_update(callback_query={
            "id": f"press-{self.updates}", "from": self._reviewer(), "data": button,
            "message": {"message_id": 2, "chat": {"id": REVIEWER, "type": "private"}, "date": 0},
        })

    # -- LINE -----------------------------------------------------------------

    async def deliver(self, *events, account: str = "one", secret: str | None = None) -> None:
        """One signed webhook to one account."""
        target = self.accounts[account]
        headers, sent = self.sim.webhook(
            *events, destination=target.external_id, secret=secret or self.secrets[account])
        await self.runtime.host.webhook(self.ctx, target.id, headers, sent)

    async def stored(self, external_id: str, account: str = "one"):
        """The stored interaction, or None."""
        return await self.runtime.store.interaction_by_external_id(
            self.ctx, self.accounts[account].id, external_id)

    async def message(self, number: int, user: str, account: str = "one", age_s: float = 0):
        """Deliver one text message and return the stored interaction."""
        at = int((time.time() - age_s) * 1000)
        await self.deliver(
            line.message("A made-up question.", at, number, user=user), account=account)
        return await self.stored(f"made-up-message-{number}", account)

    async def draft_flow(self) -> None:
        """One flow: draft a private answer to every LINE message and ask."""
        if self.flow_made:
            return

        async def handled():
            return not await self.runtime.store.due_intake_accounts(self.ctx)

        await until(handled, "the earlier messages")
        await self.runtime.flow.create(self.ctx, Flow(
            id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
            trigger_id="flows.interaction", action_id="flows.send_private",
            approval=FlowApproval.AUTOMATIC, network_id="line.network",
            interaction_kind="line.message",
        ))
        self.flow_made = True

    async def sent(self, before: int, count: int = 1) -> list:
        """The requests LINE got after *before*: exactly *count*."""
        await until(lambda: len(self.sim.requests) >= before + count, "a send")
        await asyncio.sleep(1)  # one more would show by now
        assert len(self.sim.requests) == before + count, self.sim.requests[before:]
        return self.sim.requests[before:]


@pytest.fixture(scope="module")
def loop():
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        yield runner


@pytest.fixture(scope="module")
def world(loop, tmp_path_factory):
    built = World()
    loop.run(built.build(tmp_path_factory.mktemp("key") / "master.key"))
    yield built
    loop.run(built.runtime.stop())


def path(request) -> str:
    return request.url.rsplit("/", 1)[1]


def body(request) -> dict:
    return json.loads(request.body)


def now_ms() -> int:
    return int(time.time() * 1000)


def test_reply_now_with_the_modules_own_action(loop, world) -> None:
    """Before any flow exists: reply_now asks, the press sends, with the reply token."""
    async def scenario() -> None:
        interaction = await world.message(1, "Uone")
        assert interaction.visibility.value == "private"
        draft = Draft(
            id=DraftId(uuid4()), account_id=interaction.account_id, action="line.send",
            state=DraftState.DRAFTING, created_at=datetime.now(timezone.utc),
            in_reply_to=interaction.id, conversation_id=interaction.conversation_id,
        )
        draft_id = await world.runtime.store.create_draft(world.ctx, draft, DraftVersion(
            id=uuid4(), draft_id=draft.id, number=1, text="An answer by hand.", language="en",
            written_at=datetime.now(timezone.utc),
        ))
        before = len(world.sim.requests)
        asked = await world.runtime.flow.reply_now(world.ctx, interaction.id, draft_id)
        assert isinstance(asked, ApprovalPending), asked
        button = await world.card()
        assert len(world.sim.requests) == before, "sent before a person approved"
        await world.press(button)
        request, = await world.sent(before)
        assert path(request) == "reply"
        assert body(request) == {
            "replyToken": "made-up-token-1",
            "messages": [{"type": "text", "text": "An answer by hand."}],
        }
        assert "X-Line-Retry-Key" not in request.headers

    loop.run(scenario())


def test_a_flow_asks_then_replies_once_with_the_token(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        event = line.message("A made-up question.", now_ms(), 2, user="Utwo")
        await world.deliver(event)
        button = await world.card()
        assert len(world.sim.requests) == before, "sent before a person approved"
        await world.press(button)
        request, = await world.sent(before)
        assert path(request) == "reply"
        assert body(request)["replyToken"] == "made-up-token-2"
        assert request.headers["Authorization"] == "Bearer made-up-access-token"
        await world.deliver(event)  # LINE redelivers: nothing new, no second use of the token
        await world.press(button)
        await asyncio.sleep(1)
        assert len(world.sim.requests) == before + 1

    loop.run(scenario())


def test_an_expired_token_uses_push(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        await world.message(3, "Uthree", age_s=300)
        await world.press(await world.card())
        request, = await world.sent(before)
        assert path(request) == "push"
        assert body(request)["to"] == "Uthree" and "replyToken" not in body(request)
        effect = request.headers["X-Line-Retry-Key"]
        assert (await world.runtime.journal.get(world.ctx, effect)) is not None

    loop.run(scenario())


def test_an_unsend_erases_and_nothing_is_sent(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        assert (await world.message(4, "Ufour")).text == "A made-up question."
        button = await world.card()
        await world.deliver(line.unsend("made-up-message-4", now_ms(), 40, user="Ufour"))
        erased = await world.stored("made-up-message-4")
        assert erased.text == "" and erased.deleted_on_network_at is not None
        await world.press(button)
        await asyncio.sleep(2)
        assert len(world.sim.requests) == before

    loop.run(scenario())


def test_a_block_stops_an_approved_reply_and_a_follow_lifts_it(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        interaction = await world.message(5, "Ufive")
        button = await world.card()
        await world.runtime.stop()
        await world.press(button)  # approved, not yet sent
        await world.deliver(line.unfollow(now_ms(), 50, user="Ufive"))
        await world.runtime.start()

        async def refused():
            runs = await world.runtime.flows.runs_for_interaction(world.ctx, interaction.id)
            return runs and runs[0].status.value == "refused"

        await until(refused, "the run is refused")
        assert len(world.sim.requests) == before

        await world.deliver(line.follow(now_ms(), 51, user="Ufive"))
        await world.message(6, "Ufive")
        await world.press(await world.card())
        request, = await world.sent(before)
        assert body(request)["replyToken"] == "made-up-token-6"

    loop.run(scenario())


def test_a_second_account_has_its_own_secret_and_token(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        # The first account's secret does not open the second account.
        await world.deliver(
            line.message("A made-up question.", now_ms(), 7, user="Useven"),
            account="two", secret=world.sim.secret)
        assert await world.stored("made-up-message-7", "two") is None
        assert await world.message(8, "Ueight", account="two") is not None
        await world.press(await world.card())
        request, = await world.sent(before)
        assert request.headers["Authorization"] == "Bearer made-up-access-token-2"

    loop.run(scenario())


def test_a_forged_signature_stores_nothing(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before, cards = len(world.sim.requests), len(world.chat.cards)
        await world.deliver(
            line.message("A made-up question.", now_ms(), 9, user="Unine"), secret="not-it")
        assert await world.stored("made-up-message-9") is None
        await asyncio.sleep(1)
        assert (len(world.sim.requests), len(world.chat.cards)) == (before, cards)

    loop.run(scenario())


def test_a_rate_limit_waits_and_then_sends(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before = len(world.sim.requests)
        await world.message(10, "Uten", age_s=300)  # push, which has a retry key
        button = await world.card()
        world.sim.rate_limited = 1
        began = time.monotonic()
        await world.press(button)
        first, second = await world.sent(before, 2)
        assert time.monotonic() - began >= RATE_WAIT_S
        assert [path(first), path(second)] == ["push", "push"]
        assert first.headers["X-Line-Retry-Key"] == second.headers["X-Line-Retry-Key"]
        assert first.body == second.body
        assert world.sim.accepted.count("Uten") == 1

    loop.run(scenario())


def test_a_rejected_reply_token_goes_on_as_one_push(loop, world) -> None:
    async def scenario() -> None:
        await world.draft_flow()
        before, accepted = len(world.sim.requests), len(world.sim.accepted)
        world.sim.lapsed.add("made-up-token-11")  # LINE no longer takes it
        await world.message(11, "Ueleven")
        await world.press(await world.card())
        first, second = await world.sent(before, 2)
        assert [path(first), path(second)] == ["reply", "push"]
        assert body(second)["to"] == "Ueleven" and "replyToken" not in body(second)
        assert body(second)["messages"] == body(first)["messages"]
        assert world.sim.accepted[accepted:] == ["Ueleven"]

    loop.run(scenario())


def test_the_guides_webhook_example_runs_as_printed(loop, world) -> None:
    """Last: it adds a third account. Both guides print the same block."""
    docs = Path(__file__).resolve().parents[3] / "docs"
    printed = [
        re.findall(r"```python webhook-example\n(.*?)```",
                   (docs / name).read_text(encoding="utf-8"), re.DOTALL)
        for name in ("10-developer-guide.md", "10-developer-guide.ar.md")
    ]
    assert len(printed[0]) == 1 and printed[0] == printed[1]
    names: dict = {}
    exec(printed[0][0], names)  # noqa: S102 - the guide's own block, as printed

    async def scenario() -> None:
        destination, signing = "Umadeupbot3", "made-up-channel-secret-3"
        headers, sent = world.sim.webhook(
            line.message("A made-up question.", now_ms(), 90, user="Uexample"),
            destination=destination, secret=signing)
        account_id, status = await names["connect_and_receive"](
            world.runtime, world.vault, world.ctx, world.ctx.workspace_id,
            destination, signing, headers, sent)
        assert status == 200
        assert await world.runtime.store.interaction_by_external_id(
            world.ctx, account_id, "made-up-message-90") is not None

    loop.run(scenario())
