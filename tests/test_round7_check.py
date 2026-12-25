"""Round 7: the deletion of an edit, and the module check's deletion proof
(docs/progress-round7-check.md).

The adapters and the module tables are made up and name no platform.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

import test_inbound_events as inbound
import test_runtime_repair as repair
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.manifest import ModuleManifest
from test_private_approval import ready, run  # noqa: F401  (the module fixture)
from test_round6b_inlet import _deliver_each, _edit

ROOT = Path(__file__).resolve().parents[1]


# -- 6: the deletion of an edit reaches its message in any order ---------------


async def _status(ready, world, status: str) -> None:  # noqa: F811
    await ready.migrator.execute(
        f"update conv_accounts set status = '{status}' where id = '{world.account.id}'")


async def _while_off(ready, world, *items) -> None:  # noqa: F811
    await _status(ready, world, "disconnected")
    await _deliver_each(world, *items)
    await _status(ready, world, "connected")


async def _pending(ready, world) -> str:  # noqa: F811
    return await ready.migrator.fetch_text(
        f"select count(*)::text from conv_edit_ids where account_id = '{world.account.id}'")


@pytest.mark.parametrize("order", ["edit-unsend", "unsend-edit"])
@pytest.mark.parametrize("unsend_off", [True, False], ids=["unsend-off", "unsend-on"])
def test_a_message_that_comes_last_meets_the_deletion_of_its_edit(
    ready, order, unsend_off,  # noqa: F811
) -> None:
    async def body() -> None:
        world = await inbound._world(ready)
        for name in order.split("-"):
            if name == "edit":
                await _while_off(ready, world, _edit("m1", "e1", "edited words"))
            elif unsend_off:
                await _while_off(ready, world, inbound._unsend("e1"))
            else:
                await inbound._deliver(world, inbound._unsend("e1"))
        await inbound._deliver(world, inbound._message("m1", text="first words"))
        assert await inbound._stored_text(ready, world, "m1") == "|true"
        assert await inbound._work_status(ready, world, "m1") == "cancelled"
        await inbound._drain(world)
        assert world.flows.ran == []

    run(body())


@pytest.mark.parametrize("order", ["edit-unsend", "unsend-edit"])
def test_an_outsiders_early_edit_erases_nothing(ready, order) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        items = {
            "edit": _edit("m1", "e1", "theirs", person="p2"),
            "unsend": inbound._unsend("e1"),
        }
        for name in order.split("-"):
            await _while_off(ready, world, items[name])
        await inbound._deliver(world, inbound._message("m1", text="mine"))
        assert await inbound._stored_text(ready, world, "m1") == "mine|false"
        # A later deletion of that id still reaches nothing of theirs.
        await inbound._deliver(world, inbound._unsend("e1"))
        assert await inbound._stored_text(ready, world, "m1") == "mine|false"

    run(body())


def test_an_outsiders_report_does_not_hide_the_authors(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        await _while_off(
            ready, world,
            _edit("m1", "e1", "theirs", person="p2"), _edit("m1", "e1", "mine, edited"),
            inbound._unsend("e1"),
        )
        await inbound._deliver(world, inbound._message("m1", text="mine"))
        assert await inbound._stored_text(ready, world, "m1") == "|true"

    run(body())


def test_a_waiting_edit_id_is_not_kept_for_ever(ready) -> None:  # noqa: F811
    async def body() -> None:
        world = await inbound._world(ready)
        # m2 is here, m1 is not: only m1's edit id waits.
        await _deliver_each(
            world, inbound._message("m2", text="here"), _edit("m2", "e2", "here, edited"))
        await _while_off(ready, world, _edit("m1", "e1", "edited words"))
        records = (
            "select string_agg(external_id || ':' || edit_external_id, ' ' "
            "order by external_id, edit_external_id) from conv_edit_ids "
            f"where account_id = '{world.account.id}'")
        # m2: when it was edited, and its edit's id. m1: the id that waits.
        assert await ready.migrator.fetch_text(records) == "m1:e1 m2: m2:e2"
        await ready.migrator.execute(
            "update conv_edit_ids set created_at = now() - interval '31 days' "
            f"where account_id = '{world.account.id}'")
        await world.store.clear_expired_private_text(world.ctx)
        # Only what waits for a message that never came expires.
        assert await ready.migrator.fetch_text(records) == "m2: m2:e2"
        await inbound._deliver(world, inbound._unsend("e2"))
        assert await inbound._stored_text(ready, world, "m2") == "|true"

    run(body())


def test_a_deletion_of_a_waiting_edit_holds_the_messages_id(ready) -> None:  # noqa: F811
    """The message may be coming in on another worker: the two take turns."""
    async def body() -> None:
        import psycopg

        world = await inbound._world(ready)
        await _while_off(ready, world, _edit("m1", "e1", "edited words"))
        holder = await psycopg.AsyncConnection.connect(ready.vault._values[repair._REF])
        watcher = await psycopg.AsyncConnection.connect(
            ready.vault._values[repair._REF], autocommit=True)
        task = None
        try:
            await holder.execute(
                "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"kazsocial-intake:{world.ctx.tenant_id}:{world.account.id}:m1",))
            task = asyncio.create_task(inbound._deliver(world, inbound._unsend("e1")))
            deadline = asyncio.get_running_loop().time() + 60
            while True:
                waiting = await (await watcher.execute(
                    "select count(*) from pg_locks "
                    "where locktype = 'advisory' and not granted")).fetchone()
                if waiting[0]:
                    break
                assert not task.done(), "the deletion did not wait for the message's id"
                assert asyncio.get_running_loop().time() < deadline
                await asyncio.sleep(0.05)
        finally:
            await holder.rollback()
            if task is not None:
                await task
            await holder.close()
            await watcher.close()

    run(body())


# -- 7 and 14: the deletion proof ----------------------------------------------

_TENANT = "00000000-0000-7000-8000-0000000000c1"
_ACCOUNT = "00000000-0000-7000-8000-0000000000c4"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c3"
_SEED = f"""
insert into tenants (id, slug, name_en, name_ar) values ('{_TENANT}', 'copy', 'Copy', 'نسخة');
insert into workspaces (id, tenant_id, slug, name_en, name_ar)
    values ('{_WORKSPACE}', '{_TENANT}', 'main', 'Main', 'رئيسي');
insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, connected_at)
    values ('{_ACCOUNT}', '{_TENANT}', '{_WORKSPACE}', 'kx.copy', 'ext', 'copy', now());
"""


def _table(
    name: str = "kx_copy", *, events: str = "insert or update of kind, lifted_at",
    clears: str = "true", guards: str = "true", person: str = "", external: str = "text",
) -> str:
    """One content table and its triggers. The arguments are the module's faults."""
    return f"""
create table {name} (
    id uuid primary key,
    tenant_id uuid not null,
    account_id uuid not null,
    external_id {external} not null,
    body text not null default ''
);
create function {name}_gone() returns trigger language plpgsql as $$
begin
    if NEW.lifted_at is null and NEW.subject = 'content' and ({clears}) then
        update {name} set body = '' where tenant_id = NEW.tenant_id
            and account_id = NEW.account_id and external_id = NEW.external_id;
    end if;
    {person}
    return NEW;
end $$;
create trigger {name}_gone after {events} on conv_network_deletions
    for each row execute function {name}_gone();
create function {name}_refuse() returns trigger language plpgsql as $$
begin
    if exists (select 1 from conv_network_deletions d where d.tenant_id = NEW.tenant_id
        and d.account_id = NEW.account_id and d.external_id = NEW.external_id
        and d.lifted_at is null and d.subject = 'content' and ({guards})) then
        NEW.body = '';
    end if;
    return NEW;
end $$;
create trigger {name}_refuse before insert or update on {name}
    for each row execute function {name}_refuse();
insert into {name} (id, tenant_id, account_id, external_id)
    values ('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');
"""


def _database(statement: str) -> str:
    from test_schema_postgres import apply_sql

    try:
        return apply_sql(statement)
    except AssertionError as exc:
        raise RuntimeError(str(exc)) from exc


def _fresh(*sql: str) -> None:
    from kazsocial.modules.storage.services.migrations import schema_sql
    from test_schema_postgres import apply_sql, fresh_schema

    fresh_schema()
    apply_sql(schema_sql())
    for statement in sql:
        apply_sql(statement)


def _prove(tmp_path: Path, sql: str, tables: tuple[str, ...] = ("kx_copy",)) -> list[str]:
    from kazsocial.testing.deletion import prove_deletion

    _fresh(_SEED, sql)
    module = ModuleInfo(ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), "sample_network", tmp_path, builtin=False)
    return prove_deletion(_database, module, _TENANT, _ACCOUNT, tables=tables)


def test_a_module_that_clears_every_kind_passes(tmp_path: Path) -> None:
    assert _prove(tmp_path, _table()) == []


@pytest.mark.parametrize("fault, said", [
    # A fresh 'deleted' tombstone clears nothing.
    ({"clears": "TG_OP = 'UPDATE' or NEW.kind <> 'deleted'"}, "inserted 'deleted'"),
    # A change of kind alone to 'deleted' clears nothing: the condition.
    ({"clears": "TG_OP = 'INSERT' or NEW.kind <> 'deleted'"}, "change to 'deleted'"),
    # The same, because the trigger does not listen for kind.
    ({"events": "insert or update of lifted_at"}, "change to 'deleted'"),
    # Text is taken again under a 'deleted' tombstone.
    ({"guards": "d.kind <> 'deleted'"}, "accepted text"),
    # A person's deletion, as the runtime writes it, clears content rows.
    ({"person": "if NEW.subject = 'person' and NEW.kind = 'deleted' then "
                "update kx_copy set body = '' where account_id = NEW.account_id; end if;"},
     "person deletion"),
], ids=["insert", "kind-condition", "kind-not-listened", "guard", "person"])
def test_a_module_that_keeps_deleted_words_is_refused(tmp_path: Path, fault, said) -> None:
    found = _prove(tmp_path, _table(**fault))
    assert any(said in item for item in found), found


@pytest.mark.parametrize("external", ["text", "varchar(8)"])
def test_a_module_with_two_content_tables_passes(tmp_path: Path, external: str) -> None:
    sql = _table(external=external) + _table("kx_more", external=external)
    assert _prove(tmp_path, sql, ("kx_copy", "kx_more")) == []


def test_two_ids_of_a_narrow_column_are_not_one_name(tmp_path: Path) -> None:
    """A width that cuts the made-up id still gives each table its own."""
    sql = _table(external="varchar(4)") + _table("kx_more", external="varchar(4)")
    assert _prove(tmp_path, sql, ("kx_copy", "kx_more")) == []


def test_the_second_of_two_content_tables_is_still_proved(tmp_path: Path) -> None:
    sql = _table() + _table("kx_more", clears="false", guards="false")
    found = _prove(tmp_path, sql, ("kx_copy", "kx_more"))
    assert any("kx_more.body" in item for item in found), found


@pytest.mark.parametrize("folder, network", [
    ("templates/network/kazsocial_place_network", "place.network"),
    ("examples/mastodon/kazsocial_mastodon_network", "mastodon.network"),
])
def test_the_starter_and_the_examples_still_pass(folder: str, network: str) -> None:
    from kazsocial.testing.deletion import content_tables, prove_deletion

    root = ROOT / folder
    _fresh(_SEED, *(
        path.read_text(encoding="utf-8") for path in sorted((root / "migrations").glob("*.sql"))))
    module = ModuleInfo(ModuleManifest(
        id=network, version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    ), root.name, root, builtin=False)
    tables = content_tables(_database, module)
    assert tables, "no content table was read"
    for table, _columns in tables:
        _database(
            f"insert into {table} (id, tenant_id, account_id, external_id) values "
            f"('00000000-0000-7000-8000-0000000000d1', '{_TENANT}', '{_ACCOUNT}', 'seed');")
    assert prove_deletion(_database, module, _TENANT, _ACCOUNT) == []
