"""The eight critical runtime repairs from the second outside review.

Each test states the failure the review names. A race uses two Postgres
connections and a lock so the two operations overlap, and exactly one wins.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from kazmax.kernel.context import Actor, ActorKind, Context
from kazmax.kernel.ids import TenantId, new_id
from kazmax.modules.conversations.adapters.postgres import PostgresConversationStore
from kazmax.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    FetchResult,
    NetworkId,
    NetworkPerson,
    NetworkPersonId,
    ReceivedInteraction,
    Visibility,
)
from kazmax.modules.runtime.services.host import Host
from kazmax.modules.storage.adapters.postgres import PostgresDatabase
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

_CONTAINER = "kazmax-pg18-repair"
_REF = "secret://00000000-0000-7000-8000-0000000000f1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000f2"
_TENANT = "00000000-0000-7000-8000-0000000000d1"
_WORKSPACE = "00000000-0000-7000-8000-0000000000d2"


def _listen() -> SimpleNamespace:
    named = os.environ.get("KAZMAX_TEST_DATABASE")
    if named:
        return SimpleNamespace(admin=named, container=None, owned=False)
    password = "kazmax-test-password"
    subprocess.run(["docker", "rm", "-f", _CONTAINER], capture_output=True, check=False)
    proc = subprocess.run(
        [
            "docker", "run", "-d", "--name", _CONTAINER, "--rm", "-p", "127.0.0.1::5432",
            "-e", f"POSTGRES_PASSWORD={password}", "pgvector/pgvector:pg18",
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise AssertionError((proc.stderr or proc.stdout)[-500:])
    mapped = subprocess.run(
        ["docker", "port", _CONTAINER, "5432"], capture_output=True, text=True, check=False,
    )
    binding = mapped.stdout.strip().splitlines()[0]
    if not binding.startswith("127.0.0.1:"):
        raise AssertionError(f"the database port is not bound to 127.0.0.1 only: {binding}")
    port = binding.rsplit(":", 1)[1]
    admin = _conninfo("127.0.0.1", port, "postgres", "postgres", password)
    return SimpleNamespace(admin=admin, container=_CONTAINER, owned=True)


@pytest.fixture(scope="module")
def ready():
    from kazmax import start
    from kazmax.modules.storage.adapters.postgres import PostgresMigrator

    target = _listen()
    database = run(_wait_and_create(target.admin))
    vault = MemoryVault({_REF: database})
    migrator = PostgresMigrator({"dsn_ref": _REF, "secrets": vault})
    try:
        started = run(start(migrator, migrator))
        app_password = "app-password-not-in-config"
        exists = run(migrator.fetch_text("select 1 from pg_roles where rolname = 'kazmax_app'"))
        role = (
            f"alter role kazmax_app password '{app_password}' nosuperuser nobypassrls"
            if exists == "1"
            else f"create role kazmax_app login password '{app_password}' nosuperuser nobypassrls"
        )
        run(migrator.execute(role))
        run(migrator.execute("grant usage on schema public to kazmax_app"))
        run(migrator.execute(
            "grant select, insert, update, delete on all tables in schema public to kazmax_app"
        ))
        run(migrator.execute("grant execute on all functions in schema public to kazmax_app"))
        vault._values[_APP_REF] = _as_role(database, "kazmax_app", app_password)
        app = PostgresDatabase({"dsn_ref": _APP_REF, "secrets": vault})
        yield SimpleNamespace(migrator=migrator, started=started, app=app, vault=vault)
    finally:
        if target.owned:
            subprocess.run(["docker", "stop", target.container], capture_output=True, check=False)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="repair", workspace_id=UUID(_WORKSPACE),
    )


class _Registry:
    def __init__(self, adapter) -> None:
        self._adapter = adapter

    def intake(self, network_id: str) -> str:
        del network_id
        return "polling"

    def network(self, network_id: str):
        del network_id
        return self._adapter


class _Poll:
    def __init__(self, items) -> None:
        self.items = items
        self.calls = 0

    async def fetch_new(self, ctx, account_id, cursor):
        del ctx, account_id, cursor
        self.calls += 1
        return FetchResult(interactions=tuple(self.items), cursor="cursor-1")


class _Flows:
    def __init__(self) -> None:
        self.ran: list = []

    async def run(self, ctx, interaction_id):
        del ctx
        self.ran.append(interaction_id)
        return interaction_id


def test_intake_keeps_an_opt_out_and_does_not_process_it(ready: SimpleNamespace) -> None:
    """A later message must not clear never_reply, a group, or a restriction.

    The review's failure: intake builds a person with empty tags and
    restricted false, and the upsert replaces the stored row. The next
    message, including a duplicate, is then processed.
    """
    run(_opt_out(ready))


async def _opt_out(ready: SimpleNamespace) -> None:
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'repair', 'Repair', 'إصلاح', 'individual') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'home', 'Home', 'البيت') on conflict (id) do nothing"
    )
    ctx = _ctx()
    store = PostgresConversationStore({"database": ready.app})
    now = datetime.now(timezone.utc)
    account = await store.save_account(ctx, ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,
        network=NetworkId("x.network"), external_id="acct-1", handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=now,
    ))
    await store.upsert_person(ctx, NetworkPerson(
        id=NetworkPersonId(new_id()), account_id=account, network=NetworkId("x.network"),
        external_user_id="person-1", handle="ada", first_seen=now, last_seen=now,
        tags=("never_reply", "press"), restricted=True,
        subject_key_hash=b"consent-digest",
    ))
    item = ReceivedInteraction(
        network=NetworkId("x.network"), external_account_id="acct-1",
        kind="conversations.mention", external_id="post-1", external_user_id="person-1",
        occurred_at=now, visibility=Visibility.PUBLIC, text="hello again",
        handle="ada-new", display_name="Ada", language="ar",
    )
    flows = _Flows()
    host = Host(_Registry(_Poll((item,))), store, flows)
    assert await host.poll(ctx, account) == 0
    assert await host.poll(ctx, account) == 0
    person = await _person(ready, ctx)
    assert "never_reply" in person["tags"]
    assert "press" in person["tags"]
    assert person["restricted"] is True
    assert bytes(person["subject_key_hash"]) == b"consent-digest"
    assert person["handle"] == "ada-new"
    assert person["display_name"] == "Ada"
    assert flows.ran == []


async def _person(ready, ctx) -> dict:
    async def work(session):
        return await session.fetch_one(
            "select tags, restricted, subject_key_hash, handle, display_name "
            "from conv_people where external_user_id = %s",
            ("person-1",),
        )

    return await ready.app.transaction(ctx, work)
