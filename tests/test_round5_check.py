"""Round 5: the module check's and the runtime role's blind spots.

Made-up words only.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from test_setup_calls import ready  # noqa: F401 - the fixture
from test_start import run

# -- finding 6: every way a role holds more than its own grants ----------------

_OWNER_ONLY = ("users", "user_identities", "user_credentials", "user_sessions")

#: (what, set up, undo). ``{r}`` is the runtime role, ``{g}`` another role.
_MORE = [
    ("inherited column read", "create role {g} nologin; grant select (email) on users to {g}; "
     "grant {g} to {r}", ""),
    ("inherited column write on a shared table", "create role {g} nologin; "
     "grant update (name_en) on tenants to {g}; grant {g} to {r}", ""),
    ("public column read", "grant select (email) on users to public",
     "revoke select (email) on users from public"),
    ("membership that only SET ROLE uses", "create role {g} nologin; "
     "grant select on user_sessions to {g}; grant {g} to {r} with inherit false, set true", ""),
    ("a role that does not inherit", "alter role {r} noinherit; create role {g} nologin; "
     "grant select (email) on users to {g}; grant {g} to {r}", ""),
    ("admin option only", "create role {g} nologin; grant select on users to {g}; "
     "grant {g} to {r} with admin true, inherit false, set false", ""),
    ("a member that may create roles", "create role {g} nologin createrole; grant {g} to {r}", ""),
    ("a superuser behind SET ROLE", "create role {g} nologin superuser; "
     "grant {g} to {r} with inherit false, set true", ""),
    ("createrole of its own", "alter role {r} createrole", ""),
    ("replication of its own", "alter role {r} replication", ""),
    ("a predefined role", "grant pg_monitor to {r}", ""),
    ("inherited truncate of an organisation's table", "create role {g} nologin; "
     "grant truncate on workspaces to {g}; grant {g} to {r}", ""),
    ("inherited trigger", "create role {g} nologin; grant trigger on workspaces to {g}; "
     "grant {g} to {r}", ""),
    ("ownership of a table", "create table made_up_{r} (tenant_id uuid); "
     "alter table made_up_{r} owner to {r}", "drop table made_up_{r}"),
    ("ownership through another role", "create role {g} nologin; grant {g} to {r} "
     "with inherit false, set true; create table made_up_{r} (tenant_id uuid); "
     "alter table made_up_{r} owner to {g}", "drop table made_up_{r}"),
    ("ownership of a function", "create function made_up_{r}() returns int language sql "
     "as 'select 1'; alter function made_up_{r}() owner to {r}", "drop function made_up_{r}()"),
    ("default privileges to the role", "alter default privileges in schema public "
     "grant truncate on tables to {r}",
     "alter default privileges in schema public revoke truncate on tables from {r}"),
    ("default privileges to public", "alter default privileges grant select on tables to public",
     "alter default privileges revoke select on tables from public"),
    ("default privileges through a role", "create role {g} nologin; grant {g} to {r}; "
     "alter default privileges grant insert on tables to {g}",
     "alter default privileges revoke insert on tables from {g}"),
    ("create in the schema", "create role {g} nologin; grant create on schema public to {g}; "
     "grant {g} to {r}", "revoke create on schema public from {g}"),
    ("create in the database", "do $$ begin execute format('grant create on database %I to {r}', "
     "current_database()); end $$", "do $$ begin execute format("
     "'revoke create on database %I from {r}', current_database()); end $$"),
    ("a view that reads with its owner's rights", "create view made_up_{r} as "
     "select email from users", "drop view made_up_{r}"),
]


@pytest.mark.parametrize("what, setup, undo", _MORE, ids=[item[0] for item in _MORE])
def test_a_role_holding_more_than_its_grants_is_refused(ready, what, setup, undo) -> None:
    from kazmax.composition import prepare_runtime_role
    from kazmax.kernel.errors import ConfigError

    name = f"role_more_{uuid4().hex[:8]}"
    group = f"{name}_g"

    async def scenario() -> None:
        await ready.migrator.execute(f"create role {name} nologin")
        await ready.migrator.execute(setup.format(r=name, g=group))
        try:
            with pytest.raises(ConfigError):
                await prepare_runtime_role(ready.migrator, name, "made-up-pass")
            assert await ready.migrator.fetch_text(
                f"select rolcanlogin from pg_roles where rolname = '{name}'") == "f"
        finally:
            if undo:
                await ready.migrator.execute(undo.format(r=name, g=group))

    run(scenario())


def test_a_role_in_a_harmless_group_is_prepared(ready) -> None:
    from kazmax.composition import prepare_runtime_role

    name = f"role_fine_{uuid4().hex[:8]}"

    async def scenario() -> None:
        await ready.migrator.execute(
            f"create role {name} nologin; create role {name}_g nologin; "
            f"grant select (name_en) on workspaces to {name}_g; grant {name}_g to {name}")
        await prepare_runtime_role(ready.migrator, name, "made-up-pass")
        await prepare_runtime_role(ready.migrator, name, "made-up-pass")

    run(scenario())
