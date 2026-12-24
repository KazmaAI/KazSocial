"""An organisation's stored setting reaches the adapter that must obey it.

Real Postgres, the role ``kazsocial_app`` without a row-security bypass, and one
runtime built by ``build_runtime`` for both organisations.

Set ``KAZSOCIAL_TEST_DATABASE``, or ``KAZSOCIAL_TEST_PG_CONTAINER``. A container that
publishes no port is reached through ``docker exec``; no container is started.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import threading
from dataclasses import replace
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazsocial.composition import RuntimeNeeds, build_runtime
from kazsocial.kernel import loader
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.profiles.ports import SettingRefused
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.profiles.adapters.settings import OrganisationSettings
from test_schema_postgres import require_test_database
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_ROOT = Path(__file__).resolve().parents[1]
_REF = "secret://00000000-0000-7000-8000-0000000000f3"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000f4"
_STRICT = "00000000-0000-7000-8000-0000000005a1"
_PLAIN = "00000000-0000-7000-8000-0000000005b1"
_REPLY = "place.reply.max_chars"


# One process, no children: the image's entry process is the postmaster, and it
# restarts Postgres when an orphan of a killed pipeline ends on a signal.
_PIPE = """
use IO::Socket::INET; use IO::Select;
my $db = IO::Socket::INET->new("127.0.0.1:5432") or die;
my $open = IO::Select->new($db, \\*STDIN);
while (1) {
    for my $from ($open->can_read) {
        my $got = sysread($from, my $data, 65536);
        exit 0 unless $got;
        my $to = fileno($from) == fileno(STDIN) ? $db : \\*STDOUT;
        my $at = 0;
        while ($at < $got) { $at += syswrite($to, $data, $got - $at, $at) // exit 0; }
    }
}
"""


def _bridge(container: str) -> int:
    """A loopback port that pipes each connection to the container's Postgres."""
    server = socket.create_server(("127.0.0.1", 0))

    def serve(client: socket.socket) -> None:
        proc = subprocess.Popen(
            ["docker", "exec", "-i", container, "perl", "-e", _PIPE],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
        )

        def back() -> None:
            try:
                while chunk := proc.stdout.read(65536):
                    client.sendall(chunk)
                client.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        threading.Thread(target=back, daemon=True).start()
        try:
            while chunk := client.recv(65536):
                proc.stdin.write(chunk)
        except OSError:
            pass
        finally:
            proc.stdin.close()
            proc.wait(timeout=30)
            client.close()

    def accept() -> None:
        while True:
            try:
                client, _address = server.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(client,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return server.getsockname()[1]


def _admin() -> str:
    named = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    if named:
        return named
    container = os.environ.get("KAZSOCIAL_TEST_PG_CONTAINER")
    if not container:
        pytest.skip("no disposable Postgres: set KAZSOCIAL_TEST_PG_CONTAINER or KAZSOCIAL_TEST_DATABASE")
    password = subprocess.run(
        ["docker", "exec", container, "printenv", "POSTGRES_PASSWORD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return _conninfo("127.0.0.1", str(_bridge(container)), "postgres", "postgres", password)


async def _reset(dsn: str) -> None:
    import psycopg

    async with await psycopg.AsyncConnection.connect(dsn, autocommit=True) as conn:
        name = (await (await conn.execute("select current_database()")).fetchone())[0]
        require_test_database(name)
        await conn.execute("drop schema if exists public cascade")
        await conn.execute("create schema public")


@pytest.fixture(scope="module")
def ready():
    from kazsocial import start
    from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator

    # The network starter is not an installed package: offer it beside the installed ones.
    sys.path.insert(0, str(_ROOT / "templates" / "network"))
    endpoints = (
        *entry_points(group=loader.MODULES_GROUP),
        SimpleNamespace(name="place.network", value="kazsocial_place_network"),
    )
    real = loader.find_modules

    def with_entry(root_path=loader.MODULES_ROOT, package=loader.MODULES_PACKAGE, eps=None):
        return real(root_path, package, endpoints if eps is None else eps)

    loader.find_modules = with_entry
    try:
        database = run(_wait_and_create(_admin()))
        run(_reset(database))
        vault = MemoryVault({_REF: database})
        migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
        started = run(start(migrator, migrator))
        password = "app-password-not-in-config"
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazsocial_app'"))
        verb = "alter role kazsocial_app" if exists == "1" else "create role kazsocial_app login"
        for statement in (
            f"{verb} password '{password}' nosuperuser nobypassrls",
            "grant usage on schema public to kazsocial_app",
            "grant select, insert, update, delete on all tables in schema public to kazsocial_app",
            "grant execute on all functions in schema public to kazsocial_app",
        ):
            run(migrator.execute(statement))
        vault._values[_APP_REF] = _as_role(database, "kazsocial_app", password)
        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        item = SimpleNamespace(migrator=migrator, started=started, app=app, vault=vault)
        run(_organisations(item))
        yield item
    finally:
        loader.find_modules = real
        sys.path.remove(str(_ROOT / "templates" / "network"))


async def _organisations(ready) -> None:
    """Two organisations on the starter's profile. One of them lowers the reply limit."""
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_STRICT}', 'strict', 'Strict', 'صارمة', 'company'), "
        f"('{_PLAIN}', 'plain', 'Plain', 'عادية', 'company')"
    )
    profiles = load_registered(ready.started.modules)
    profile = profiles["place.profile"]
    stricter = replace(profile, settings=(*profile.settings, (_REPLY, 10)))
    for tenant, chosen in ((_STRICT, stricter), (_PLAIN, profile)):
        written: list[str] = []
        apply_profile(
            chosen, profiles, ready.started.modules, ready.started.registries,
            tenant, written.append, supplied={"place.contact.email": "desk@example.org"},
        )
        await ready.migrator.execute(written[0])


def _ctx(tenant: str) -> Context:
    return Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="settings",
    )


def _runtime(ready):
    """One runtime for every organisation, as a server builds it."""
    return build_runtime(RuntimeNeeds(
        database=ready.app, registries=ready.started.registries, modules=ready.started.modules,
        secrets=ready.vault, models=object(),
    ))


def _reader(ready, module_id: str, database: object | None = None) -> OrganisationSettings:
    return OrganisationSettings(
        {
            "database": ready.app if database is None else database,
            "modules": ready.started.modules, "module_id": module_id,
        },
        registries=ready.started.registries,
    )


async def _store(ready, tenant: str, key: str, value: str) -> None:
    """Write one setting as JSON text. The database's own guard checks it."""
    await ready.migrator.execute(
        "insert into tenant_settings (id, tenant_id, key, value) values "
        f"(gen_random_uuid(), '{tenant}', '{key}', '{value}'::jsonb) "
        "on conflict (tenant_id, key) do update set value = excluded.value"
    )


async def _forget(ready, tenant: str, key: str) -> None:
    await ready.migrator.execute(
        f"delete from tenant_settings where tenant_id = '{tenant}' and key = '{key}'"
    )


async def _reply(adapter, tenant: str, text: str) -> str:
    """``refused`` past the limit; ``passed`` when the limit let it reach the stub."""
    try:
        await adapter.reply(_ctx(tenant), None, "account", "post", SimpleNamespace(text=text))
    except RefusedBeforeEffect as exc:
        assert exc.reason == "reply_too_long"
        return "refused"
    except NotWired:
        return "passed"
    raise AssertionError("the starter sends nothing")


def test_two_organisations_get_their_own_limit_from_one_adapter_at_once(ready) -> None:
    async def scenario() -> None:
        adapter = _runtime(ready).registry.network("place.network")
        text = "x" * 11
        answers = await asyncio.gather(*(
            _reply(adapter, tenant, text) for _ in range(5) for tenant in (_STRICT, _PLAIN)
        ))
        assert answers == ["refused", "passed"] * 5
        assert await _reply(adapter, _STRICT, "x" * 10) == "passed"
        assert await _reply(adapter, _PLAIN, "x" * 501) == "refused"
        settings = adapter.config["settings"]
        assert await settings.value(_ctx(_STRICT), _REPLY) == 10
        assert await settings.value(_ctx(_PLAIN), _REPLY) == 500  # nothing stored: the default
        assert await settings.value(_ctx(_STRICT), "place.contact.email") == "desk@example.org"

    run(scenario())


def test_a_changed_value_is_seen_by_the_next_call(ready) -> None:
    async def scenario() -> None:
        adapter = _runtime(ready).registry.network("place.network")
        try:
            assert await _reply(adapter, _PLAIN, "x" * 30) == "passed"
            await _store(ready, _PLAIN, _REPLY, "20")
            assert await _reply(adapter, _PLAIN, "x" * 30) == "refused"
            await _store(ready, _PLAIN, _REPLY, "40")
            assert await _reply(adapter, _PLAIN, "x" * 30) == "passed"
        finally:
            await _forget(ready, _PLAIN, _REPLY)

    run(scenario())


@pytest.mark.parametrize("value", ["9000", "0", '"20"', "true", "null"])
def test_a_stored_value_outside_the_declaration_is_refused(ready, value: str) -> None:
    """The guard refuses the write. A row that predates a tighter bound refuses the read."""

    async def scenario() -> None:
        with pytest.raises(Exception, match="beyond its floor"):
            await _store(ready, _PLAIN, _REPLY, value)
        await ready.migrator.execute("alter table tenant_settings disable trigger tenant_settings_bound")
        try:
            await _store(ready, _PLAIN, _REPLY, value)
            adapter = _runtime(ready).registry.network("place.network")
            with pytest.raises(SettingRefused) as caught:
                await adapter.reply(_ctx(_PLAIN), None, "account", "post", SimpleNamespace(text="x"))
            assert caught.value.reason == "setting_outside_bounds"
        finally:
            await _forget(ready, _PLAIN, _REPLY)
            await ready.migrator.execute(
                "alter table tenant_settings enable trigger tenant_settings_bound"
            )

    run(scenario())


def test_a_module_reads_its_own_settings_and_the_shared_ones_it_requires(ready) -> None:
    async def scenario() -> None:
        place = _runtime(ready).registry.network("place.network").config["settings"]
        for other, reason in (
            ("slack.message.max_chars", "setting_other_module"),
            ("governor.circuit.default", "setting_other_module"),
            ("tenancy.contact.email", "setting_other_module"),
            ("place.not.declared", "setting_unknown"),
        ):
            with pytest.raises(SettingRefused) as caught:
                await place.value(_ctx(_STRICT), other)
            assert caught.value.reason == reason, other
        # Shared by its owner, and the starter requires conversations.
        assert await place.value(_ctx(_STRICT), "conversations.private_text.max_days") == 30
        # Shared, but tenancy requires no conversations module.
        with pytest.raises(SettingRefused) as caught:
            await _reader(ready, "tenancy").value(_ctx(_STRICT), "conversations.private_text.max_days")
        assert caught.value.reason == "setting_other_module"

    run(scenario())


def test_each_adapter_is_given_its_own_reader(ready) -> None:
    """A reader the caller puts in the config does not replace the scoped one."""
    from kazsocial.modules.runtime.services.registry import build_registry

    registry = build_registry(ready.started.modules, ready.started.registries, {
        "database": ready.app, "settings": _reader(ready, "slack.channel"),
    })

    async def scenario() -> None:
        place = registry.network("place.network").config["settings"]
        slack = registry.channel("slack.channel").config["settings"]
        assert await slack.value(_ctx(_STRICT), "slack.message.max_chars") == 4000
        with pytest.raises(SettingRefused):
            await place.value(_ctx(_STRICT), "slack.message.max_chars")

    run(scenario())


def test_another_organisations_context_never_sees_the_value(ready) -> None:
    """The read runs under the caller's row security, not only under its own filter."""

    async def scenario() -> None:
        assert await _reader(ready, "place.network").value(_ctx(_PLAIN), _REPLY) == 500

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_tenant_settings_json(%s)::text", (UUID(_STRICT),),
            )

        assert await ready.app.transaction(_ctx(_PLAIN), work) == "[]"
        assert _REPLY in await ready.app.transaction(_ctx(_STRICT), work)

    run(scenario())


def test_a_failing_database_is_an_error_and_never_the_default(ready) -> None:
    async def scenario() -> None:
        adapter = _runtime(ready).registry.network("place.network")
        await ready.migrator.execute("revoke select on tenant_settings from kazsocial_app")
        try:
            with pytest.raises(SettingRefused) as caught:
                await adapter.reply(_ctx(_PLAIN), None, "account", "post", SimpleNamespace(text="x"))
            assert caught.value.reason == "setting_unreadable"
        finally:
            await ready.migrator.execute("grant select on tenant_settings to kazsocial_app")

        class Down:
            async def transaction(self, ctx, work):
                del ctx, work
                raise ConnectionError("the database is down")

        with pytest.raises(SettingRefused) as caught:
            await _reader(ready, "place.network", Down()).value(_ctx(_PLAIN), _REPLY)
        assert caught.value.reason == "setting_unreadable"

    run(scenario())


class _Http:
    def __init__(self) -> None:
        self.sent: list[bytes] = []

    async def request(self, ctx, request):
        del ctx
        self.sent.append(request.body)
        return SimpleNamespace(status=200, headers={}, body=b'{"id":"1","ts":"1"}')


def test_a_channel_card_past_the_organisations_limit_is_not_sent(ready) -> None:
    from kazsocial.modules.channels.ports import Button, OutgoingCard

    card = OutgoingCard(
        title="Approve", body="a made-up draft of some length",
        buttons=(Button("Approve", "kazsocial:draft-1:1:approve"),),
    )

    async def scenario() -> None:
        runtime = _runtime(ready)
        for option, key, low in (
            ("slack.channel", "slack.message.max_chars", "10"),
            ("discord.channel", "discord.message.max_length", "10"),
            ("discord.channel", "discord.button.label.max_length", "3"),
            ("discord.channel", "discord.custom_id.max_length", "5"),
        ):
            adapter = runtime.registry.channel(option)
            http = adapter.config["http"] = _Http()
            adapter.config["base_url"] = "http://127.0.0.1:9"
            await _store(ready, _STRICT, key, low)
            try:
                with pytest.raises(RefusedBeforeEffect) as caught:
                    await adapter.send_card(_ctx(_STRICT), None, "chat", card)
                assert caught.value.reason == "card_too_long"
                assert http.sent == []
                await adapter.send_card(_ctx(_PLAIN), None, "chat", card)
                assert len(http.sent) == 1
            finally:
                await _forget(ready, _STRICT, key)

    run(scenario())


def test_the_mastodon_floors_and_rate_read_what_the_organisation_recorded(ready) -> None:
    from kazsocial.modules.conversations.ports import ProposedAction

    proposed = ProposedAction("mastodon.reply", "account", interaction_id=uuid4(), text="hello")

    async def allowed(adapter, tenant: str) -> dict[str, bool]:
        return {row.floor_id: row.allowed for row in await adapter.check(_ctx(tenant), proposed)}

    async def scenario() -> None:
        adapter = _runtime(ready).registry.network("mastodon.network")
        await _store(ready, _STRICT, "mastodon.account.bot", '"true"')
        await _store(ready, _STRICT, "mastodon.server.rules_ack", '"read_18_December_2026"')
        await _store(ready, _STRICT, "mastodon.rate.max_per_5_min", "2")
        recorded = await allowed(adapter, _STRICT)
        assert recorded["mastodon.floor.bot_flag"] and recorded["mastodon.floor.server_rules"]
        missing = await allowed(adapter, _PLAIN)
        assert not missing["mastodon.floor.bot_flag"] and not missing["mastodon.floor.server_rules"]
        assert [await adapter._take_rate(_ctx(_STRICT)) for _ in range(3)] == [True, True, False]
        assert await adapter._take_rate(_ctx(_PLAIN)) is True

    run(scenario())
