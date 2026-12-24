"""The migrations apply, in discover() order, on a real Postgres with pgvector.

The test skips when no disposable database is named. Set
``KAZSOCIAL_TEST_PG_CONTAINER`` to a Postgres container (the ``pgvector`` image)
or ``KAZSOCIAL_TEST_PSQL`` to a ``psql`` command that connects to one. Agents run
this before every commit (docs/09-progress.md).

The runner drops the public schema. It refuses unless ``current_database()``
contains ``test``. The container database is ``kazsocial_test``, never ``kazsocial``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from kazsocial.modules.storage.services.migrations import discover

_RESET = "drop schema if exists public cascade; create schema public;\n"
_TEST_DATABASE = "kazsocial_test"


def is_test_database(name: str) -> bool:
    """True when *name* is marked as a disposable test database."""
    return "test" in name.lower()


def require_test_database(name: str) -> None:
    """Refuse to reset a database whose name is not marked as a test database."""
    if not is_test_database(name):
        raise AssertionError(
            f"refusing to drop the public schema of {name!r}: the database name must contain 'test'"
        )


def _runner() -> list[str] | None:
    """The command that runs one SQL script on the disposable database, or None."""
    container = os.environ.get("KAZSOCIAL_TEST_PG_CONTAINER")
    if container:
        return ["docker", "exec", "-i", container, "psql", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", "-d", _TEST_DATABASE, "-q", "-t", "-A"]
    psql = os.environ.get("KAZSOCIAL_TEST_PSQL")
    if psql:
        return psql.split()
    if shutil.which("psql") and os.environ.get("KAZSOCIAL_TEST_DATABASE"):
        return ["psql", os.environ["KAZSOCIAL_TEST_DATABASE"], "-v", "ON_ERROR_STOP=1", "-q", "-t", "-A"]
    return None


def apply_sql(sql: str) -> str:
    """Run *sql* on the disposable database. Skip the test when none is configured."""
    command = _runner()
    if command is None:
        pytest.skip("no disposable Postgres: set KAZSOCIAL_TEST_PG_CONTAINER or KAZSOCIAL_TEST_DATABASE")
    proc = subprocess.run(command, input=sql.encode("utf-8"), capture_output=True)
    err = proc.stderr.decode("utf-8", "replace")
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise AssertionError((err or out)[-4000:])
    return out


def fresh_schema() -> None:
    """An empty public schema on the disposable test database."""
    name = apply_sql("select current_database();").strip()
    require_test_database(name)
    apply_sql(_RESET)


@pytest.fixture(scope="module")
def loaded_schema() -> None:
    """The whole schema, applied once for the tests in this module."""
    fresh_schema()
    for migration in discover():
        try:
            apply_sql(migration.path.read_text(encoding="utf-8"))
        except AssertionError as exc:
            raise AssertionError(f"{migration.label} failed to apply:\n{exc}") from None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import install_rules

    installed = find_modules()
    apply_sql(install_rules(registries_at_start(installed), installed))


def test_a_database_name_must_mark_a_test_database() -> None:
    """The reset refuses a database whose name does not contain test."""
    require_test_database("kazsocial_test")
    require_test_database("Kazsocial_TEST")
    with pytest.raises(AssertionError, match="kazsocial"):
        require_test_database("kazsocial")


def test_every_migration_applies_in_discover_order(loaded_schema: None) -> None:
    """Every migration file loads, in the order discover() returns."""
    assert loaded_schema is None


def _script(sql: str) -> str:
    """Run *sql* in one transaction and return the last selected value."""
    out = apply_sql("begin;\n" + sql + "\nrollback;\n")
    lines = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith(("INSERT", "DELETE", "UPDATE", "DO", "BEGIN", "ROLLBACK", "SET")):
            continue
        lines.append(line)
    return lines[-1] if lines else ""


_FIXTURE = """
insert into tenants (id, slug, name_en, name_ar)
    values ('00000000-0000-7000-8000-000000000010', 'repair', 'Repair', 'Repair');
insert into workspaces (id, tenant_id, slug, name_en, name_ar)
    values ('00000000-0000-7000-8000-000000000011',
            '00000000-0000-7000-8000-000000000010', 'main', 'Main', 'Main');
insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle, connected_at)
    values ('00000000-0000-7000-8000-000000000012',
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000011',
            'x.network', 'acct', 'repair', now());
insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                         first_seen, last_seen)
    values ('00000000-0000-7000-8000-000000000013',
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000012',
            'x.network', 'user', 'someone', now(), now());
insert into governor_circuits (id, tenant_id, account_id, use, mode)
    values ('00000000-0000-7000-8000-000000000014',
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000012', 'mention', 'allowlist');
insert into approval_policies (id, tenant_id, action)
    values ('00000000-0000-7000-8000-000000000015',
            '00000000-0000-7000-8000-000000000010', 'reply');
insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                               visibility, occurred_at, received_at)
    values ('00000000-0000-7000-8000-000000000016',
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000012',
            'x.network', 'conversations.mention', 'post-1', 'public', now(), now());
"""


def test_deleting_a_limit_stops_the_flow_and_forgetting_a_person_works(loaded_schema: None) -> None:
    """A deleted person, circuit or policy archives the flow. The person row can go."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval, person_scope, person_id)
            values ('00000000-0000-7000-8000-000000000021',
                    '00000000-0000-7000-8000-000000000010', 'person', 'flows.interaction',
                    'flows.answer', 'automatic', 'one', '00000000-0000-7000-8000-000000000013');
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval, circuit_scope, circuit_id)
            values ('00000000-0000-7000-8000-000000000022',
                    '00000000-0000-7000-8000-000000000010', 'circuit', 'flows.interaction',
                    'flows.answer', 'automatic', 'one', '00000000-0000-7000-8000-000000000014');
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval, approval_policy_id)
            values ('00000000-0000-7000-8000-000000000023',
                    '00000000-0000-7000-8000-000000000010', 'policy', 'flows.interaction',
                    'flows.answer', 'policy', '00000000-0000-7000-8000-000000000015');
        delete from conv_people where id = '00000000-0000-7000-8000-000000000013';
        delete from governor_circuits where id = '00000000-0000-7000-8000-000000000014';
        delete from approval_policies where id = '00000000-0000-7000-8000-000000000015';
        do $$
        declare got text;
        begin
            select string_agg(name || ':' || status || ':' || stopped || ':' || approval, '|'
                              order by name)
                into got from flows;
            if got is distinct from
               'circuit:archived:circuit_deleted:automatic'
               '|person:archived:person_deleted:automatic'
               '|policy:archived:policy_deleted:policy'
            then
                raise exception 'flows after delete: %', got;
            end if;
            if exists (select 1 from conv_people where id = '00000000-0000-7000-8000-000000000013') then
                raise exception 'the person row is still there';
            end if;
            if (select person_scope || ':' || coalesce(person_id::text, '')
                from flows where name = 'person') is distinct from 'one:' then
                raise exception 'the person limit was cleared';
            end if;
            if (select circuit_scope || ':' || coalesce(circuit_id::text, '')
                from flows where name = 'circuit') is distinct from 'one:' then
                raise exception 'the circuit limit was cleared';
            end if;
            if exists (select 1 from flows where name = 'policy' and approval_policy_id is not null) then
                raise exception 'the policy id was kept';
            end if;
            begin
                update flows set status = 'active', stopped = ''
                    where id = '00000000-0000-7000-8000-000000000021';
                raise exception 'the person flow became active for anyone';
            exception when check_violation then
                null;
            end;
            begin
                update flows set status = 'active', stopped = ''
                    where id = '00000000-0000-7000-8000-000000000023';
                raise exception 'a policy flow resumed with no policy';
            exception when check_violation then
                null;
            end;
        end $$;
        select 'ok';
    """)
    assert result == "ok"


def test_only_a_reply_takes_the_one_answer_slot(loaded_schema: None) -> None:
    """Notify, tag, handoff and draft do not use the slot. Publishing a draft does."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
            values ('00000000-0000-7000-8000-000000000031',
                    '00000000-0000-7000-8000-000000000010', 'loop', 'flows.interaction',
                    'flows.answer', 'automatic');
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id)
            values
            ('00000000-0000-7000-8000-000000000041', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.notify', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016',
             '00000000-0000-7000-8000-000000000012'),
            ('00000000-0000-7000-8000-000000000042', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.tag', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016',
             '00000000-0000-7000-8000-000000000012'),
            ('00000000-0000-7000-8000-000000000043', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.handoff', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016',
             '00000000-0000-7000-8000-000000000012'),
            ('00000000-0000-7000-8000-000000000044', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.draft', 'done', 'task',
             '00000000-0000-7000-8000-000000000016',
             '00000000-0000-7000-8000-000000000012');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000a1',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('a1', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-000000000045', '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000031', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000a1');
        do $$
        begin
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id, answer_id)
                    values ('00000000-0000-7000-8000-000000000046',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000031', 'flows.send_private', 'queued',
                            'question', '00000000-0000-7000-8000-000000000016',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-0000000000a1');
                raise exception 'a second reply was stored';
            exception when unique_violation then
                null;
            end;
            begin
                update flow_runs
                    set action_id = 'flows.answer',
                        answer_id = '00000000-0000-7000-8000-0000000000a1'
                    where id = '00000000-0000-7000-8000-000000000044';
                raise exception 'publishing the draft did not take the slot';
            exception when unique_violation then
                null;
            end;
        end $$;
        select count(*)::text from flow_runs
            where interaction_id = '00000000-0000-7000-8000-000000000016';
    """)
    assert result == "5"


def test_deleting_a_flow_keeps_the_answer_record(loaded_schema: None) -> None:
    """The run that answered an interaction survives the flow."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
            values ('00000000-0000-7000-8000-000000000051',
                    '00000000-0000-7000-8000-000000000010', 'gone', 'flows.interaction',
                    'flows.answer', 'automatic');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000a2',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('a2', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-000000000052',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000051', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000a2');
        delete from flows where id = '00000000-0000-7000-8000-000000000051';
        do $$
        begin
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
                    values ('00000000-0000-7000-8000-000000000053',
                            '00000000-0000-7000-8000-000000000010', 'again', 'flows.interaction',
                            'flows.answer', 'automatic');
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id, answer_id)
                    values ('00000000-0000-7000-8000-000000000054',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000053', 'flows.answer', 'done', 'question',
                            '00000000-0000-7000-8000-000000000016',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-0000000000a2');
                raise exception 'the interaction was answered again';
            exception when unique_violation then
                null;
            end;
        end $$;
        select coalesce(flow_id::text, 'kept') from flow_runs
            where id = '00000000-0000-7000-8000-000000000052';
    """)
    assert result == "kept"


def test_a_run_accepts_a_registered_trigger(loaded_schema: None) -> None:
    """agent_runs.trigger is not a closed list. flows.interaction is registered."""
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import RegistryKind, build_registries
    from kazsocial.modules.agent.services.limits import unregistered_trigger

    assert loaded_schema is None
    registered = frozenset(build_registries(find_builtin()).ids(RegistryKind.FLOW_TRIGGERS))
    assert unregistered_trigger("flows.interaction", registered) is None
    assert unregistered_trigger("not.a.trigger", registered) == "not.a.trigger"
    result = _script(_FIXTURE + """
        insert into agent_runs (id, tenant_id, trigger)
            values ('00000000-0000-7000-8000-000000000071',
                    '00000000-0000-7000-8000-000000000010', 'flows.interaction');
        select trigger from agent_runs where id = '00000000-0000-7000-8000-000000000071';
    """)
    assert result == "flows.interaction"


def test_a_platform_metric_is_stored_beside_a_shared_one(loaded_schema: None) -> None:
    """The rollup column is open. Shared ids match the metrics registry."""
    from kazsocial.modules.analytics.kinds import METRICS
    from kazsocial.modules.analytics.ports import Metric

    assert loaded_schema is None
    assert {item.id for item in METRICS} == {member.value for member in Metric}
    result = _script(_FIXTURE + """
        insert into analytics_rollups (id, tenant_id, metric, granularity, bucket_start, value)
            values
            ('00000000-0000-7000-8000-000000000081',
             '00000000-0000-7000-8000-000000000010', 'analytics.likes', 'day', now(), 1),
            ('00000000-0000-7000-8000-000000000082',
             '00000000-0000-7000-8000-000000000010', 'x.quota_used', 'day', now(), 2);
        select string_agg(metric, ',' order by metric) from analytics_rollups;
    """)
    assert result == "analytics.likes,x.quota_used"


def test_a_policy_flow_requires_a_policy(loaded_schema: None) -> None:
    """approval = policy with no policy is refused by the database."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        do $$
        begin
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
                    values ('00000000-0000-7000-8000-000000000061',
                            '00000000-0000-7000-8000-000000000010', 'open-policy',
                            'flows.interaction', 'flows.answer', 'policy');
                raise exception 'a policy flow was stored with no policy';
            exception when check_violation then
                null;
            end;
            insert into flows (id, tenant_id, name, trigger_id, action_id, approval, approval_policy_id)
                values ('00000000-0000-7000-8000-000000000062',
                        '00000000-0000-7000-8000-000000000010', 'closed-policy',
                        'flows.interaction', 'flows.answer', 'policy',
                        '00000000-0000-7000-8000-000000000015');
            insert into flows (id, tenant_id, name, status, trigger_id, action_id, approval)
                values ('00000000-0000-7000-8000-000000000063',
                        '00000000-0000-7000-8000-000000000010', 'archived-policy', 'archived',
                        'flows.interaction', 'flows.answer', 'policy');
            begin
                update flows set status = 'active'
                    where id = '00000000-0000-7000-8000-000000000063';
                raise exception 'an archived policy flow became active with no policy';
            exception when check_violation then
                null;
            end;
        end $$;
        select count(*)::text from flows where name = 'closed-policy';
    """)
    assert result == "1"


def test_an_active_flow_agrees_its_scope_with_its_id(loaded_schema: None) -> None:
    """An active flow is 'any' exactly when the id is null. The same for a circuit."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        do $$
        begin
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval,
                                   person_scope, person_id)
                    values ('00000000-0000-7000-8000-000000000091',
                            '00000000-0000-7000-8000-000000000010', 'wide-person',
                            'flows.interaction', 'flows.answer', 'automatic',
                            'any', '00000000-0000-7000-8000-000000000013');
                raise exception 'an active flow named one person and said anyone';
            exception when check_violation then
                null;
            end;
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval, person_scope)
                    values ('00000000-0000-7000-8000-000000000092',
                            '00000000-0000-7000-8000-000000000010', 'empty-person',
                            'flows.interaction', 'flows.answer', 'automatic', 'one');
                raise exception 'an active flow said one person and named none';
            exception when check_violation then
                null;
            end;
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval,
                                   circuit_scope, circuit_id)
                    values ('00000000-0000-7000-8000-000000000093',
                            '00000000-0000-7000-8000-000000000010', 'wide-circuit',
                            'flows.interaction', 'flows.answer', 'automatic',
                            'any', '00000000-0000-7000-8000-000000000014');
                raise exception 'an active flow named one circuit and said anyone';
            exception when check_violation then
                null;
            end;
            insert into flows (id, tenant_id, name, trigger_id, action_id, approval,
                               person_scope, person_id)
                values ('00000000-0000-7000-8000-000000000094',
                        '00000000-0000-7000-8000-000000000010', 'one-person',
                        'flows.interaction', 'flows.answer', 'automatic',
                        'one', '00000000-0000-7000-8000-000000000013');
            delete from conv_people where id = '00000000-0000-7000-8000-000000000013';
            begin
                update flows set status = 'active', stopped = ''
                    where id = '00000000-0000-7000-8000-000000000094';
                raise exception 'the flow resumed for anyone';
            exception when check_violation then
                null;
            end;
            update flows set status = 'active', stopped = '', person_scope = 'any'
                where id = '00000000-0000-7000-8000-000000000094';
        end $$;
        select status || ':' || person_scope || ':' || coalesce(person_id::text, '')
            from flows where id = '00000000-0000-7000-8000-000000000094';
    """)
    assert result == "active:any:"


def test_deleting_a_workspace_stops_its_flows(loaded_schema: None) -> None:
    """A deleted workspace stops its flows. Deleting the maker does not."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('00000000-0000-7000-8000-000000000017',
                    '00000000-0000-7000-8000-000000000010', 'desk', 'Desk', 'Desk');
        insert into users (id, email, email_folded)
            values ('00000000-0000-7000-8000-000000000018', 'maker@repair.test', 'maker@repair.test');
        insert into members (id, tenant_id, user_id)
            values ('00000000-0000-7000-8000-000000000019',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000018');
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval,
                           workspace_scope, workspace_id, network_id, created_by)
            values ('00000000-0000-7000-8000-000000000095',
                    '00000000-0000-7000-8000-000000000010', 'desk-flow',
                    'flows.interaction', 'flows.answer', 'automatic',
                    'one', '00000000-0000-7000-8000-000000000017', 'x.network',
                    '00000000-0000-7000-8000-000000000019');
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval, created_by)
            values ('00000000-0000-7000-8000-000000000096',
                    '00000000-0000-7000-8000-000000000010', 'maker-flow',
                    'flows.interaction', 'flows.answer', 'automatic',
                    '00000000-0000-7000-8000-000000000019');
        delete from workspaces where id = '00000000-0000-7000-8000-000000000017';
        delete from members where id = '00000000-0000-7000-8000-000000000019';
        do $$
        declare desk text; maker text; keys text;
        begin
            select status || ':' || stopped || ':' || workspace_scope || ':'
                   || coalesce(workspace_id::text, '') || ':' || network_id
                into desk from flows where name = 'desk-flow';
            if desk is distinct from 'archived:workspace_deleted:one::x.network' then
                raise exception 'workspace flow: %', desk;
            end if;
            begin
                update flows set status = 'active', stopped = ''
                    where name = 'desk-flow';
                raise exception 'the workspace flow resumed for the whole organisation';
            exception when check_violation then
                null;
            end;
            select status || ':' || coalesce(created_by::text, '')
                into maker from flows where name = 'maker-flow';
            if maker is distinct from 'active:' then
                raise exception 'maker flow: %', maker;
            end if;
            select string_agg(column_name, ',' order by column_name) into keys
                from information_schema.key_column_usage kcu
                join information_schema.table_constraints tc
                  on tc.constraint_name = kcu.constraint_name
                 and tc.table_schema = kcu.table_schema
                where tc.constraint_type = 'FOREIGN KEY'
                  and kcu.table_schema = 'public' and kcu.table_name = 'flows'
                  and kcu.column_name <> 'tenant_id';
            if keys is distinct from
               'approval_policy_id,circuit_id,created_by,person_id,workspace_id'
            then
                raise exception 'flow foreign keys: %', keys;
            end if;
        end $$;
        select 'ok';
    """)
    assert result == "ok"


def test_an_answer_survives_retention_as_a_keyed_hash(loaded_schema: None) -> None:
    """Retention of the interaction keeps the slot. The slot holds no post id and no text."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
            values ('00000000-0000-7000-8000-000000000097',
                    '00000000-0000-7000-8000-000000000010', 'answer-flow',
                    'flows.interaction', 'flows.answer', 'automatic');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-000000000099',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('ab', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-000000000098',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000097', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-000000000099');
        delete from conv_interactions where id = '00000000-0000-7000-8000-000000000016';
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at)
            values ('00000000-0000-7000-8000-00000000009a',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012',
                    'x.network', 'conversations.mention', 'post-1', 'public', now(), now());
        do $$
        declare cols text;
        begin
            if exists (select 1 from flow_runs where id = '00000000-0000-7000-8000-000000000098') then
                raise exception 'the run survived the interaction';
            end if;
            if (select post_key from flow_answers
                where id = '00000000-0000-7000-8000-000000000099') = 'post-1' then
                raise exception 'the slot stored the post id';
            end if;
            select string_agg(column_name, ',' order by ordinal_position) into cols
                from information_schema.columns
                where table_schema = 'public' and table_name = 'flow_answers';
            if cols is distinct from
               'id,tenant_id,account_id,post_key,created_at,updated_at,effect_id' then
                raise exception 'answer columns: %', cols;
            end if;
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id)
                    values ('00000000-0000-7000-8000-00000000009b',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000097', 'flows.answer', 'done', 'question',
                            '00000000-0000-7000-8000-00000000009a',
                            '00000000-0000-7000-8000-000000000012');
                raise exception 'a reply was stored with no slot';
            exception when check_violation then
                null;
            end;
            insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                   interaction_id, account_id)
                values ('00000000-0000-7000-8000-00000000009e',
                        '00000000-0000-7000-8000-000000000010',
                        '00000000-0000-7000-8000-000000000097', 'flows.answer', 'refused', 'question',
                        '00000000-0000-7000-8000-00000000009a',
                        '00000000-0000-7000-8000-000000000012');
            begin
                insert into flow_answers (id, tenant_id, account_id, post_key)
                    values ('00000000-0000-7000-8000-00000000009c',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000012', repeat('ab', 32));
                raise exception 'the same post was answered again';
            exception when unique_violation then
                null;
            end;
            delete from flow_answers where post_key = repeat('ab', 32);
            if exists (select 1 from flow_answers) then
                raise exception 'deleting the content left the slot';
            end if;
            insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                       handle, connected_at)
                values ('00000000-0000-7000-8000-00000000001a',
                        '00000000-0000-7000-8000-000000000010',
                        '00000000-0000-7000-8000-000000000011',
                        'x.network', 'acct-2', 'other', now());
            insert into flow_answers (id, tenant_id, account_id, post_key)
                values ('00000000-0000-7000-8000-00000000009d',
                        '00000000-0000-7000-8000-000000000010',
                        '00000000-0000-7000-8000-00000000001a', repeat('cd', 32));
            delete from conv_accounts where id = '00000000-0000-7000-8000-00000000001a';
            if exists (select 1 from flow_answers) then
                raise exception 'deleting the account left the slot';
            end if;
        end $$;
        select 'ok';
    """)
    assert result == "ok"


def test_a_flow_stores_the_time_zone_of_its_window(loaded_schema: None) -> None:
    """active_from and active_until are read in an IANA time zone."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval,
                           active_from, active_until, active_timezone)
            values ('00000000-0000-7000-8000-00000000009e',
                    '00000000-0000-7000-8000-000000000010', 'hours',
                    'flows.interaction', 'flows.answer', 'automatic',
                    '09:00', '17:00', 'Asia/Riyadh');
        select active_from::text || '|' || active_until::text || '|' || active_timezone
            from flows where id = '00000000-0000-7000-8000-00000000009e';
    """)
    assert result == "09:00:00|17:00:00|Asia/Riyadh"


def test_forgetting_a_slot_removes_its_run_and_release_keeps_a_refused_one(loaded_schema: None) -> None:
    """Forget removes the run in either order. Release refuses a finished reply."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
            values ('00000000-0000-7000-8000-0000000000c0',
                    '00000000-0000-7000-8000-000000000010', 'slot',
                    'flows.interaction', 'flows.answer', 'automatic');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at)
            values ('00000000-0000-7000-8000-0000000000c5',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012',
                    'x.network', 'conversations.mention', 'post-2', 'public', now(), now());
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000c1',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('b1', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000c2',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000c1');
        delete from flow_answers where id = '00000000-0000-7000-8000-0000000000c1';
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000c3',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('b3', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000c4',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-0000000000c5',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000c3');
        delete from flow_runs where id = '00000000-0000-7000-8000-0000000000c4';
        delete from flow_answers where id = '00000000-0000-7000-8000-0000000000c3';
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000c6',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('b6', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000c7',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000c6');
        do $$
        begin
            if exists (select 1 from flow_runs where id = '00000000-0000-7000-8000-0000000000c2') then
                raise exception 'forgetting the slot left the run';
            end if;
            if exists (select 1 from flow_runs where id = '00000000-0000-7000-8000-0000000000c4')
               or exists (select 1 from flow_answers where id = '00000000-0000-7000-8000-0000000000c3')
            then
                raise exception 'deleting the run first left a row';
            end if;
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id, answer_id)
                    values ('00000000-0000-7000-8000-0000000000c8',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'done', 'question',
                            '00000000-0000-7000-8000-0000000000c5',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-0000000000c6');
                raise exception 'two replies shared one slot';
            exception when unique_violation then
                null;
            end;
            insert into flow_answers (id, tenant_id, account_id, post_key)
                values ('00000000-0000-7000-8000-0000000000cb',
                        '00000000-0000-7000-8000-000000000010',
                        '00000000-0000-7000-8000-000000000012', repeat('bb', 32));
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       account_id, answer_id)
                    values ('00000000-0000-7000-8000-0000000000c8',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'done', 'question',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-0000000000cb');
                raise exception 'a reply was stored with no interaction';
            exception when check_violation then
                null;
            end;
            begin
                perform kazsocial_release_flow_answer(
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('b6', 32));
                raise exception 'a finished reply lost its slot';
            exception when check_violation then
                null;
            end;
            if not exists (select 1 from flow_runs where id = '00000000-0000-7000-8000-0000000000c7')
               or not exists (select 1 from flow_answers where id = '00000000-0000-7000-8000-0000000000c6')
            then
                raise exception 'the failed release removed a row';
            end if;
        end $$;
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000c9',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('b9', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000ca',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000c0', 'flows.answer', 'refused', 'question',
                    '00000000-0000-7000-8000-0000000000c5',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000c9');
        select kazsocial_release_flow_answer(
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000012', repeat('b9', 32));
        select case
            when exists (select 1 from flow_answers where id = '00000000-0000-7000-8000-0000000000c9')
                then 'slot-kept'
            when (select answer_id::text from flow_runs
                  where id = '00000000-0000-7000-8000-0000000000ca') is not null
                then 'run-still-linked'
            when not exists (select 1 from flow_runs where id = '00000000-0000-7000-8000-0000000000ca')
                then 'run-deleted'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_reply_run_shares_one_account_with_its_interaction_and_its_slot(loaded_schema: None) -> None:
    """The run, the interaction and the slot are one account. Retention and forget stay."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('00000000-0000-7000-8000-00000000001b',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-b', 'other', now());
        insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
            values ('00000000-0000-7000-8000-0000000000d0',
                    '00000000-0000-7000-8000-000000000010', 'shared',
                    'flows.interaction', 'flows.answer', 'automatic');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000d2',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-00000000001b', repeat('d2', 32)),
                   ('00000000-0000-7000-8000-0000000000d3',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('d3', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000d4',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000d0', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000d3');
        do $$
        begin
            if (select count(*) from flow_runs
                where id = '00000000-0000-7000-8000-0000000000d4') <> 1 then
                raise exception 'the matching run was not stored';
            end if;
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id, answer_id)
                    values ('00000000-0000-7000-8000-0000000000d5',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000d0', 'flows.answer', 'done',
                            'question', '00000000-0000-7000-8000-000000000016',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-0000000000d2');
                raise exception 'a foreign slot was stored';
            exception when check_violation then
                if sqlerrm <> 'the run and its slot name different accounts' then
                    raise exception 'slot: %', sqlerrm;
                end if;
            end;
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id, account_id, answer_id)
                    values ('00000000-0000-7000-8000-0000000000d5',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000d0', 'flows.answer', 'done',
                            'question', '00000000-0000-7000-8000-000000000016',
                            '00000000-0000-7000-8000-00000000001b',
                            '00000000-0000-7000-8000-0000000000d2');
                raise exception 'a foreign interaction was stored';
            exception when check_violation then
                if sqlerrm <> 'the run and its interaction name different accounts' then
                    raise exception 'interaction: %', sqlerrm;
                end if;
            end;
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                                       interaction_id)
                    values ('00000000-0000-7000-8000-0000000000d5',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000d0', 'flows.notify', 'done',
                            'unknown', '00000000-0000-7000-8000-000000000016');
                raise exception 'a run named an interaction and no account';
            exception when check_violation then
                null;
            end;
            begin
                update conv_interactions set account_id = '00000000-0000-7000-8000-00000000001b'
                    where id = '00000000-0000-7000-8000-000000000016';
                raise exception 'the interaction changed account under its run';
            exception when check_violation then
                if sqlerrm <> 'an interaction with a run changed account' then
                    raise exception 'move: %', sqlerrm;
                end if;
            end;
            begin
                update flow_answers set account_id = '00000000-0000-7000-8000-00000000001b'
                    where id = '00000000-0000-7000-8000-0000000000d3';
                raise exception 'the slot changed account under its run';
            exception when check_violation then
                if sqlerrm <> 'a slot with a run changed account' then
                    raise exception 'slot move: %', sqlerrm;
                end if;
            end;
        end $$;
        delete from conv_interactions where id = '00000000-0000-7000-8000-000000000016';
        do $$
        begin
            if exists (select 1 from flow_runs
                       where id = '00000000-0000-7000-8000-0000000000d4') then
                raise exception 'retention left the run';
            end if;
            if not exists (select 1 from flow_answers
                           where id = '00000000-0000-7000-8000-0000000000d3') then
                raise exception 'retention removed the slot';
            end if;
        end $$;
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at)
            values ('00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012',
                    'x.network', 'conversations.mention', 'post-1', 'public', now(), now());
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000d6',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000d0', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000d3');
        delete from flow_answers where id = '00000000-0000-7000-8000-0000000000d3';
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-0000000000d8',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', repeat('d8', 32));
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind,
                               interaction_id, account_id, answer_id)
            values ('00000000-0000-7000-8000-0000000000d9',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000d0', 'flows.answer', 'refused', 'question',
                    '00000000-0000-7000-8000-000000000016',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-0000000000d8');
        select kazsocial_release_flow_answer(
            '00000000-0000-7000-8000-000000000010',
            '00000000-0000-7000-8000-000000000012', repeat('d8', 32));
        select case
            when exists (select 1 from flow_runs
                         where id = '00000000-0000-7000-8000-0000000000d6')
                then 'forget-left-the-run'
            when exists (select 1 from flow_answers
                         where id = '00000000-0000-7000-8000-0000000000d8')
                then 'release-kept-the-slot'
            when (select answer_id::text from flow_runs
                  where id = '00000000-0000-7000-8000-0000000000d9') is not null
                then 'release-left-the-link'
            when not exists (select 1 from flow_runs
                             where id = '00000000-0000-7000-8000-0000000000d9')
                then 'release-deleted-the-run'
            else 'ok' end;
    """)
    assert result == "ok"


def test_x_account_details_follow_the_connected_account(loaded_schema: None) -> None:
    """X-only account fields hang off conv_accounts. Shared columns are not stored twice."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into x_apps (id, tenant_id, name)
            values ('00000000-0000-7000-8000-0000000000e1',
                    '00000000-0000-7000-8000-000000000010', 'app');
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000e1');
        do $$
        declare cols text;
        begin
            if (select x_status from x_account_details
                where id = '00000000-0000-7000-8000-000000000012') <> '' then
                raise exception 'a new account started restricted';
            end if;
            begin
                insert into x_account_details (id, tenant_id, x_app_id)
                    values ('00000000-0000-7000-8000-0000000000e2',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000e1');
                raise exception 'details were stored for no account';
            exception when foreign_key_violation then
                null;
            end;
            select string_agg(column_name, ',' order by column_name) into cols
                from information_schema.columns
                where table_schema = 'public' and table_name = 'x_account_details';
            if position(',handle,' in ',' || cols || ',') > 0
               or position(',profile_image_url,' in ',' || cols || ',') > 0
               or position(',workspace_id,' in ',' || cols || ',') > 0
               or position(',x_user_id,' in ',' || cols || ',') > 0
               or position(',connected_at,' in ',' || cols || ',') > 0
               or position(',status,' in ',' || cols || ',') > 0 then
                raise exception 'shared columns were copied: %', cols;
            end if;
        end $$;
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('00000000-0000-7000-8000-00000000001c',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-c', 'third', now());
        insert into x_account_details (id, tenant_id, x_app_id, x_status)
            values ('00000000-0000-7000-8000-00000000001c',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000e1', 'token_failed');
        delete from conv_accounts where id = '00000000-0000-7000-8000-00000000001c';
        select case
            when exists (select 1 from x_account_details
                         where id = '00000000-0000-7000-8000-00000000001c')
                then 'details-kept'
            when not exists (select 1 from x_account_details
                             where id = '00000000-0000-7000-8000-000000000012')
                then 'the-other-account-went'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_x_row_requires_an_x_account_and_an_unknown_label(loaded_schema: None) -> None:
    """Details follow x.network. A list needs them. The label starts unknown."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('00000000-0000-7000-8000-00000000001d',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'telegram.network', 'tg-1', 'tg', now()),
                   ('00000000-0000-7000-8000-00000000001e',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-e', 'fifth', now());
        insert into x_apps (id, tenant_id, name)
            values ('00000000-0000-7000-8000-0000000000e3',
                    '00000000-0000-7000-8000-000000000010', 'app-e');
        do $$
        begin
            begin
                insert into x_account_details (id, tenant_id, x_app_id)
                    values ('00000000-0000-7000-8000-00000000001d',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000e3');
                raise exception 'telegram took X details';
            exception when foreign_key_violation then
                null;
            end;
            begin
                insert into x_lists (id, tenant_id, x_account_id, x_list_id, name)
                    values ('00000000-0000-7000-8000-0000000000e4',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-00000000001e', 'list-1', 'One');
                raise exception 'a list was stored with no details';
            exception when foreign_key_violation then
                null;
            end;
        end $$;
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('00000000-0000-7000-8000-00000000001e',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000e3');
        do $$
        begin
            if (select automated_label || ':' || coalesce(label_checked_at::text, '')
                from x_account_details
                where id = '00000000-0000-7000-8000-00000000001e') <> 'unknown:' then
                raise exception 'an unchecked account looked labelled';
            end if;
            begin
                update x_account_details set automated_label = 'present'
                    where id = '00000000-0000-7000-8000-00000000001e';
                raise exception 'a label was confirmed with no check time';
            exception when check_violation then
                null;
            end;
            update x_account_details
                set automated_label = 'present', label_checked_at = now()
                where id = '00000000-0000-7000-8000-00000000001e';
            begin
                update conv_accounts set network = 'telegram.network'
                    where id = '00000000-0000-7000-8000-00000000001e';
                raise exception 'the account left X under its details';
            exception when foreign_key_violation then
                null;
            end;
        end $$;
        insert into x_lists (id, tenant_id, x_account_id, x_list_id, name)
            values ('00000000-0000-7000-8000-0000000000e4',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-00000000001e', 'list-1', 'One');
        select automated_label from x_account_details
            where id = '00000000-0000-7000-8000-00000000001e';
    """)
    assert result == "present"


def test_an_intake_cursor_is_unique_per_account_and_stream_and_goes_with_the_account(
    loaded_schema: None,
) -> None:
    """One cursor per account and stream. Deleting the account deletes it."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('00000000-0000-7000-8000-0000000000f1',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-f', 'cursor', now()),
                   ('00000000-0000-7000-8000-0000000000f2',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-g', 'other', now());
        insert into conv_intake_cursors (id, tenant_id, account_id, stream, receive_via)
            values ('00000000-0000-7000-8000-0000000000f3',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000f1', 'mentions', 'polling');
        do $$
        begin
            begin
                insert into conv_intake_cursors (id, tenant_id, account_id, stream, receive_via)
                    values ('00000000-0000-7000-8000-0000000000f4',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000f1', 'mentions', 'stream');
                raise exception 'a second mentions cursor was stored';
            exception when unique_violation then
                null;
            end;
            begin
                insert into conv_intake_cursors (id, tenant_id, account_id, stream, receive_via)
                    values ('00000000-0000-7000-8000-0000000000f5',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000000f1', 'private_messages', 'carrier');
                raise exception 'an unknown receive mode was stored';
            exception when check_violation then
                null;
            end;
        end $$;
        insert into conv_intake_cursors (id, tenant_id, account_id, stream, receive_via)
            values ('00000000-0000-7000-8000-0000000000f6',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000f1', 'private_messages', 'webhook'),
                   ('00000000-0000-7000-8000-0000000000f7',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000f2', 'mentions', 'polling');
        delete from conv_accounts where id = '00000000-0000-7000-8000-0000000000f1';
        select case
            when exists (select 1 from conv_intake_cursors
                         where account_id = '00000000-0000-7000-8000-0000000000f1')
                then 'cursor-kept'
            when not exists (select 1 from conv_intake_cursors
                             where id = '00000000-0000-7000-8000-0000000000f7')
                then 'the-other-account-went'
            else 'ok' end;
    """)
    assert result == "ok"


def test_deleting_an_interaction_removes_its_inbox_item_and_a_second_item_is_refused(
    loaded_schema: None,
) -> None:
    """One inbox item per interaction. Deleting the interaction deletes the item."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, received_at)
            values ('00000000-0000-7000-8000-0000000000f8',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-000000000016', now());
        do $$
        begin
            begin
                insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, received_at)
                    values ('00000000-0000-7000-8000-0000000000f9',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000012',
                            '00000000-0000-7000-8000-000000000016', now());
                raise exception 'a second inbox item was stored';
            exception when unique_violation then
                null;
            end;
        end $$;
        delete from conv_interactions where id = '00000000-0000-7000-8000-000000000016';
        select case
            when exists (select 1 from conv_inbox_items
                         where id = '00000000-0000-7000-8000-0000000000f8')
                then 'inbox-item-kept'
            else 'ok' end;
    """)
    assert result == "ok"


def test_x_posts_has_no_author_index(loaded_schema: None) -> None:
    """A quote keeps its author. Nothing indexes posts by that author."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into x_apps (id, tenant_id, name)
            values ('00000000-0000-7000-8000-0000000000fb',
                    '00000000-0000-7000-8000-000000000010', 'posts-app');
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('00000000-0000-7000-8000-000000000012',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-0000000000fb');
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id,
                             author_handle, body)
            values ('00000000-0000-7000-8000-0000000000fa',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012',
                    'quote-1', 'user-1', 'someone', 'a quoted post');
        select case
            when exists (
                select 1 from pg_indexes
                where schemaname = 'public' and tablename = 'x_posts'
                  and indexdef ilike '%author_x_user_id%')
                then 'author-index'
            when exists (
                select 1 from information_schema.columns
                where table_schema = 'public' and table_name = 'x_posts'
                  and column_name in ('raw', 'body_folded', 'entities', 'referenced',
                                      'source', 'possibly_sensitive'))
                then 'dropped-column'
            when (select author_handle from x_posts
                  where id = '00000000-0000-7000-8000-0000000000fa') <> 'someone'
                then 'author-missing'
            else 'ok' end;
    """)
    assert result == "ok"


def test_two_accounts_can_keep_the_same_post_and_removing_one_leaves_the_other(
    loaded_schema: None,
) -> None:
    """A quoted post belongs to one account. The same post id may be kept twice."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('00000000-0000-7000-8000-000000000101',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-p1', 'one', now()),
                   ('00000000-0000-7000-8000-000000000102',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000011',
                    'x.network', 'acct-p2', 'two', now());
        insert into x_apps (id, tenant_id, name)
            values ('00000000-0000-7000-8000-000000000103',
                    '00000000-0000-7000-8000-000000000010', 'two-app');
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('00000000-0000-7000-8000-000000000101',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000103'),
                   ('00000000-0000-7000-8000-000000000102',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000103');
        do $$
        begin
            begin
                insert into x_posts (id, tenant_id, x_post_id, author_x_user_id, body)
                    values ('00000000-0000-7000-8000-000000000104',
                            '00000000-0000-7000-8000-000000000010',
                            'shared-post', 'user-1', 'no account');
                raise exception 'a post was stored with no account';
            exception when not_null_violation then
                null;
            end;
        end $$;
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('00000000-0000-7000-8000-000000000105',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000101',
                    'shared-post', 'user-1', 'kept by one'),
                   ('00000000-0000-7000-8000-000000000106',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000102',
                    'shared-post', 'user-1', 'kept by two');
        delete from conv_accounts where id = '00000000-0000-7000-8000-000000000101';
        select case
            when exists (select 1 from x_posts where id = '00000000-0000-7000-8000-000000000105')
                then 'the-first-post-stayed'
            when not exists (select 1 from x_posts where id = '00000000-0000-7000-8000-000000000106')
                then 'the-second-post-went'
            else 'ok' end;
    """)
    assert result == "ok"


def test_two_drafts_can_quote_one_post_and_deleting_a_draft_keeps_the_run(
    loaded_schema: None,
) -> None:
    """A quote id lives in extras. Deleting the draft keeps the publication and the run."""
    assert loaded_schema is None
    result = _script(_FIXTURE + """
        insert into conv_drafts (id, tenant_id, account_id, action)
            values ('00000000-0000-7000-8000-000000000111',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', 'conversations.reply'),
                   ('00000000-0000-7000-8000-000000000112',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', 'conversations.reply');
        insert into conv_draft_versions (id, tenant_id, draft_id, number, text, language,
                                         written_at, extras)
            values ('00000000-0000-7000-8000-000000000113',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000111', 1, 'one', 'en', now(),
                    '{"quote_x_post_id": "post-q"}'),
                   ('00000000-0000-7000-8000-000000000114',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000112', 1, 'two', 'en', now(),
                    '{"quote_x_post_id": "post-q", "reply_to_x_post_id": "post-r"}');
        insert into conv_publications (id, tenant_id, account_id, action, draft_id)
            values ('00000000-0000-7000-8000-000000000115',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000012', 'conversations.publish',
                    '00000000-0000-7000-8000-000000000111');
        insert into agent_runs (id, tenant_id, trigger, draft_id)
            values ('00000000-0000-7000-8000-000000000116',
                    '00000000-0000-7000-8000-000000000010', 'flows.draft',
                    '00000000-0000-7000-8000-000000000111');
        delete from conv_drafts where id = '00000000-0000-7000-8000-000000000111';
        select case
            when (select count(*) from conv_draft_versions
                  where extras->>'quote_x_post_id' = 'post-q') <> 1
                then 'the-quotes-collapsed'
            when (select extras->>'reply_to_x_post_id' from conv_draft_versions
                  where id = '00000000-0000-7000-8000-000000000114') <> 'post-r'
                then 'the-reply-target-went'
            when (select in_reply_to_id from conv_drafts
                  where id = '00000000-0000-7000-8000-000000000112') is not null
                then 'the-reply-was-an-interaction'
            when not exists (select 1 from conv_publications
                             where id = '00000000-0000-7000-8000-000000000115'
                               and draft_id is null)
                then 'the-publication-went'
            when not exists (select 1 from agent_runs
                             where id = '00000000-0000-7000-8000-000000000116'
                               and draft_id is null)
                then 'the-run-went'
            else 'ok' end;
    """)
    assert result == "ok"


_TENANT = "00000000-0000-7000-8000-000000000010"
_ACCOUNT = "00000000-0000-7000-8000-000000000012"
_PERSON = "00000000-0000-7000-8000-000000000013"
_DIGEST = "decode('01020304', 'hex')"
_OTHER = "decode('aabbccdd', 'hex')"


def _done_effect(request: str, effect: str) -> str:
    """SQL for the fact an execution now needs: this request's send, done and published."""
    return f"""
        alter table approval_requests disable trigger approval_requests_action;
        update approval_requests
            set action = 'conversations.reply', account_id = '{_ACCOUNT}',
                subject_digest = 'sent-text'
            where id = '{request}';
        alter table approval_requests enable trigger approval_requests_action;
        insert into effect_journal (
                id, tenant_id, kind, target, idempotency_key, request_digest, status)
            select '{effect}', tenant_id, action, account_id::text,
                   action || ':' || subject_id::text || ':' || draft_version::text,
                   subject_digest, 'done'
            from approval_requests where id = '{request}';
        insert into conv_publications (
                id, tenant_id, account_id, action, state, draft_id, effect_id)
            select '{effect}', tenant_id, account_id, action, 'published', draft_id, '{effect}'
            from approval_requests where id = '{request}';
    """


def _fail(statement: str, message: str) -> str:
    """SQL that is 'ok' only when *statement* raises *message*."""
    body = statement.strip()
    if not body.endswith(";"):
        body += ";"
    return f"""
        do $$
        begin
            begin
                {body}
                raise exception 'stored';
            exception when others then
                if sqlerrm <> '{message}' then
                    raise exception 'unexpected: %', sqlerrm;
                end if;
            end;
        end $$;
        select 'ok';
    """


def _consent(consent_id: str, digest: str, *, purpose: str = "store_private_text",
             granted: str = "true", withdrawn: str = "null") -> str:
    return f"""
        insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, purpose,
                                     granted, withdrawn_at)
            values ('{consent_id}', '{_TENANT}', 'audience_person', {digest},
                    '{purpose}', {granted}, {withdrawn});
    """


def _private_row(interaction_id: str, *, person: str = _PERSON, consent: str = "null",
                 expires: str = "null", text: str = "secret") -> str:
    consent_sql = "null" if consent == "null" else f"'{consent}'"
    return f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id,
                                       consent_record_id, text_expires_at, text)
            values ('{interaction_id}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.private_message', '{interaction_id}', 'private', now(), now(),
                    '{person}', {consent_sql}, {expires}, '{text}');
    """


def test_private_text_with_no_consent_and_no_expiry_is_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    result = _script(_FIXTURE + _fail(
        _private_row("00000000-0000-7000-8000-000000000201"),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_private_text_expiry_over_30_days_is_refused_on_insert(loaded_schema: None) -> None:
    assert loaded_schema is None
    result = _script(_FIXTURE + _fail(
        _private_row("00000000-0000-7000-8000-000000000202",
                     expires="now() + interval '30 days' + interval '1 second'"),
        "private text expiry is past 30 days"))
    assert result == "ok"


def test_private_text_expiry_over_30_days_is_refused_on_update(loaded_schema: None) -> None:
    assert loaded_schema is None
    row = "00000000-0000-7000-8000-000000000203"
    consent = "00000000-0000-7000-8000-000000000204"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
        update conv_interactions
            set text_expires_at = now() + interval '30 days'
            where id = '{row}';
    """ + _fail(
        f"""update conv_interactions
                set text_expires_at = now() + interval '30 days' + interval '1 second'
                where id = '{row}'""",
        "private text expiry is past 30 days"))
    assert result == "ok"


def test_private_text_with_refused_consent_is_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000205"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST, granted="false")}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-000000000206", consent=consent),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_private_text_with_withdrawn_consent_is_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000207"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST, withdrawn="now()")}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-000000000208", consent=consent),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_private_text_consent_for_another_person_is_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    other = "00000000-0000-7000-8000-000000000209"
    consent = "00000000-0000-7000-8000-00000000020a"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 first_seen, last_seen, subject_key_hash)
            values ('{other}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'other', 'other',
                    now(), now(), {_OTHER});
        {_consent(consent, _DIGEST)}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-00000000020b", person=other, consent=consent),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_private_text_consent_for_another_purpose_is_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-00000000020c"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST, purpose="account_watch")}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-00000000020d", consent=consent),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_a_person_with_no_digest_has_no_valid_consent(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-00000000020e"
    result = _script(_FIXTURE + f"""
        {_consent(consent, _DIGEST)}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-00000000020f", consent=consent),
        "private text needs consent or expiry"))
    assert result == "ok"


def test_withdrawing_consent_clears_every_text_that_cites_it(loaded_schema: None) -> None:
    """A withdrawal clears the text even when an unexpired expiry remains."""
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000210"
    kept = "00000000-0000-7000-8000-000000000211"
    cleared = "00000000-0000-7000-8000-000000000212"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(cleared, consent=consent)}
        {_private_row(kept, consent=consent, expires="now() + interval '10 days'", text="kept")}
        update consent_records set withdrawn_at = now() where id = '{consent}';
        select case
            when (select text from conv_interactions where id = '{cleared}') <> ''
                then 'the-text-stayed'
            when (select text from conv_interactions where id = '{kept}') <> ''
                then 'the-unexpired-text-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_public_row_needs_no_consent_and_no_expiry(loaded_schema: None) -> None:
    assert loaded_schema is None
    row = "00000000-0000-7000-8000-000000000213"
    result = _script(_FIXTURE + f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{row}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'public-row', 'public', now(), now(), 'hello');
        select text from conv_interactions where id = '{row}';
    """)
    assert result == "hello"


def test_forgetting_a_person_clears_their_private_text(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000214"
    row = "00000000-0000-7000-8000-000000000215"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent, expires="now() + interval '10 days'")}
        delete from conv_people where id = '{_PERSON}';
        select case
            when (select text from conv_interactions where id = '{row}') <> ''
                then 'the-private-text-stayed'
            when (select person_id from conv_interactions where id = '{row}') is not null
                then 'the-person-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_changing_a_persons_digest_clears_text_without_valid_consent(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000216"
    row = "00000000-0000-7000-8000-000000000217"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
        update conv_people set subject_key_hash = {_OTHER} where id = '{_PERSON}';
        select case
            when (select text from conv_interactions where id = '{row}') <> ''
                then 'the-text-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_moving_private_text_to_another_person_clears_it_without_valid_consent(
    loaded_schema: None,
) -> None:
    assert loaded_schema is None
    other = "00000000-0000-7000-8000-000000000218"
    consent = "00000000-0000-7000-8000-000000000219"
    row = "00000000-0000-7000-8000-00000000021a"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 first_seen, last_seen, subject_key_hash)
            values ('{other}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'moved', 'moved',
                    now(), now(), {_OTHER});
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
        update conv_interactions set person_id = '{other}' where id = '{row}';
        select case
            when (select text from conv_interactions where id = '{row}') <> ''
                then 'the-text-stayed'
            when (select person_id from conv_interactions where id = '{row}') <> '{other}'
                then 'the-person-did-not-move'
            else 'ok' end;
    """)
    assert result == "ok"


def test_deleting_a_consent_record_clears_private_text_with_no_unexpired_expiry(
    loaded_schema: None,
) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-00000000021b"
    row = "00000000-0000-7000-8000-00000000021c"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
        delete from consent_records where id = '{consent}';
        select case
            when (select text from conv_interactions where id = '{row}') <> ''
                then 'the-text-stayed'
            when (select consent_record_id from conv_interactions where id = '{row}') is not null
                then 'the-consent-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_organisation_may_shorten_the_private_text_cap_and_not_lengthen_it(
    loaded_schema: None,
) -> None:
    assert loaded_schema is None
    short = "00000000-0000-7000-8000-00000000021d"
    long = "00000000-0000-7000-8000-00000000021e"
    result = _script(_FIXTURE + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{short}', '{_TENANT}', 'conversations.private_text.max_days', to_jsonb(7));
    """ + _fail(
        _private_row("00000000-0000-7000-8000-00000000021f",
                     expires="now() + interval '8 days'"),
        "private text expiry exceeds the organisation setting") + _fail(
        f"update tenant_settings set value = to_jsonb(60) where id = '{short}'",
        "the setting is beyond its floor") + _fail(
        _private_row(long, expires="now() + interval '31 days'"),
        "private text expiry is past 30 days"))
    assert result == "ok"


def test_received_at_of_a_private_row_cannot_move(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000220"
    row = "00000000-0000-7000-8000-000000000221"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
    """ + _fail(
        f"""update conv_interactions
                set received_at = received_at + interval '1 day'
                where id = '{row}'""",
        "received_at of a private row cannot move"))
    assert result == "ok"


def test_private_visibility_cannot_become_public(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000222"
    row = "00000000-0000-7000-8000-000000000223"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(row, consent=consent)}
    """ + _fail(
        f"""update conv_interactions set visibility = 'public' where id = '{row}'""",
        "private visibility cannot become public"))
    assert result == "ok"


def test_x_chat_state_is_keyed_by_the_thread_and_the_old_tables_are_gone(
    loaded_schema: None,
) -> None:
    """Only the encryption flag stays, on the shared thread."""
    assert loaded_schema is None
    thread = "00000000-0000-7000-8000-000000000224"
    state = "00000000-0000-7000-8000-000000000225"
    result = _script(_FIXTURE + f"""
        insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility,
                                  status, started_at, last_activity_at)
            values ('{thread}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'chat-1', 'private',
                    'blocked', now(), now());
        insert into x_chat_state (id, tenant_id, thread_id, encrypted)
            values ('{state}', '{_TENANT}', '{thread}', true);
        select case
            when to_regclass('public.x_dm_conversations') is not null then 'dm-conversations'
            when to_regclass('public.x_dm_events') is not null then 'dm-events'
            when to_regclass('public.x_chat_conversations') is not null then 'chat-conversations'
            when to_regclass('public.x_chat_messages') is not null then 'chat-messages'
            when (select status from conv_threads where id = '{thread}') <> 'blocked'
                then 'the-status-was-lost'
            when (select encrypted from x_chat_state where thread_id = '{thread}') is not true
                then 'the-flag-was-lost'
            else 'ok' end;
    """)
    assert result == "ok"


def test_received_at_cannot_be_in_the_future_and_the_cap_counts_from_now(
    loaded_schema: None,
) -> None:
    """A far received_at must not push the expiry cap out. Five minutes of clock skew is allowed."""
    assert loaded_schema is None
    far = "00000000-0000-7000-8000-000000000230"
    skew = "00000000-0000-7000-8000-000000000231"
    over = "00000000-0000-7000-8000-000000000232"
    result = _script(_FIXTURE + _fail(
        _private_row(far, expires="now() + interval '10 years'").replace(
            "now(), now()", "now() + interval '10 years', now() + interval '10 years'", 1),
        "received_at cannot be in the future") + f"""
        {_private_row(skew, expires="now() + interval '1 day'").replace(
            "now(), now()", "now() + interval '4 minutes', now() + interval '4 minutes'", 1)}
    """ + _fail(
        _private_row(over, expires="now() + interval '30 days' + interval '4 minutes'").replace(
            "now(), now()", "now() + interval '4 minutes', now() + interval '4 minutes'", 1),
        "private text expiry is past 30 days") + " select 'ok';")
    assert result == "ok"


def test_a_private_kind_requires_private_visibility(loaded_schema: None) -> None:
    """Any registered private kind, not one hardcoded name."""
    assert loaded_schema is None
    result = _script(_FIXTURE + _fail(
        """insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                    visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-000000000233', '{tenant}', '{account}', 'x.network',
                    'conversations.private_message', 'pub-kind', 'public', now(), now(), 'hello');
        """.format(tenant=_TENANT, account=_ACCOUNT),
        "a private kind requires private visibility") + """
        insert into conv_private_kinds (id, kind)
            values ('00000000-0000-7000-8000-0000000000c2', 'networks.example.whisper');
    """ + _fail(
        f"""insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                    visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-000000000234', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'networks.example.whisper', 'whisper-pub', 'public', now(), now(), 'hello');""",
        "a private kind requires private visibility") + f"""
        {_private_row("00000000-0000-7000-8000-000000000235",
                      expires="now() + interval '1 day'").replace(
            "conversations.private_message", "networks.example.whisper")}
        select 'ok';
    """)
    assert result == "ok"


def test_an_interaction_has_the_visibility_of_its_thread(loaded_schema: None) -> None:
    assert loaded_schema is None
    thread = "00000000-0000-7000-8000-000000000236"
    result = _script(_FIXTURE + f"""
        insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility,
                                  started_at, last_activity_at)
            values ('{thread}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'priv-thread', 'private',
                    now(), now());
    """ + _fail(
        f"""insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                    visibility, occurred_at, received_at, conversation_id, text)
            values ('00000000-0000-7000-8000-000000000237', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'in-private', 'public', now(), now(), '{thread}', 'hi');""",
        "an interaction must have its thread visibility") + " select 'ok';")
    assert result == "ok"


def test_a_private_thread_cannot_become_public(loaded_schema: None) -> None:
    assert loaded_schema is None
    thread = "00000000-0000-7000-8000-000000000238"
    result = _script(_FIXTURE + f"""
        insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility,
                                  started_at, last_activity_at)
            values ('{thread}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'stay-private', 'private',
                    now(), now());
    """ + _fail(
        f"""update conv_threads set visibility = 'public' where id = '{thread}';""",
        "private thread visibility cannot become public"))
    assert result == "ok"


def test_an_update_clears_private_text_when_the_right_to_keep_it_is_gone(
    loaded_schema: None,
) -> None:
    """A passed expiry no longer blocks marking the row or deleting its thread."""
    assert loaded_schema is None
    thread = "00000000-0000-7000-8000-000000000239"
    row = "00000000-0000-7000-8000-00000000023a"
    other = "00000000-0000-7000-8000-00000000023b"
    result = _script(_FIXTURE + f"""
        insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility,
                                  started_at, last_activity_at)
            values ('{thread}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'exp-thread', 'private',
                    now(), now());
        {_private_row(row, expires="now() + interval '1 day'")}
        {_private_row(other, expires="now() + interval '1 day'")}
        update conv_interactions set conversation_id = '{thread}' where id = '{other}';
        alter table conv_interactions disable trigger conv_interactions_private_text;
        update conv_interactions
            set text_expires_at = now() - interval '1 minute'
            where id in ('{row}', '{other}');
        alter table conv_interactions enable trigger conv_interactions_private_text;
        update conv_interactions set language = 'ar' where id = '{row}';
        delete from conv_threads where id = '{thread}';
    """ + _fail(
        f"""update conv_interactions set text = 'rewritten' where id = '{row}';""",
        "private text needs consent or expiry") + f"""
        select case
            when (select text from conv_interactions where id = '{row}') <> ''
                then 'the-expired-text-stayed'
            when (select language from conv_interactions where id = '{row}') <> 'ar'
                then 'the-update-was-lost'
            when (select text from conv_interactions where id = '{other}') <> ''
                then 'deleting-the-thread-left-the-text'
            when (select conversation_id from conv_interactions where id = '{other}') is not null
                then 'the-thread-was-not-deleted'
            else 'ok' end;
    """)
    assert result == "ok"


def test_deleted_on_the_network_clears_the_text(loaded_schema: None) -> None:
    assert loaded_schema is None
    public = "00000000-0000-7000-8000-00000000023c"
    private = "00000000-0000-7000-8000-00000000023d"
    consent = "00000000-0000-7000-8000-00000000023e"
    result = _script(_FIXTURE + f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{public}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'gone-public', 'public', now(), now(), 'hello');
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(private, consent=consent)}
        update conv_interactions set deleted_on_network_at = now()
            where id in ('{public}', '{private}');
        select case
            when (select text from conv_interactions where id = '{public}') <> ''
                then 'the-public-text-stayed'
            when (select text from conv_interactions where id = '{private}') <> ''
                then 'the-private-text-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_release_clears_text_unless_consent_is_valid(loaded_schema: None) -> None:
    assert loaded_schema is None
    expiry_only = "00000000-0000-7000-8000-00000000023f"
    consented = "00000000-0000-7000-8000-000000000240"
    consent = "00000000-0000-7000-8000-000000000241"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST)}
        {_private_row(expiry_only, expires="now() + interval '10 days'")}
        {_private_row(consented, consent=consent)}
        select kazsocial_release_interaction_text('{_TENANT}', '{expiry_only}');
        select kazsocial_release_interaction_text('{_TENANT}', '{consented}');
        select case
            when (select text from conv_interactions where id = '{expiry_only}') <> ''
                then 'expiry-alone-kept-the-text'
            when (select text from conv_interactions where id = '{consented}') <> 'secret'
                then 'valid-consent-was-cleared'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_unreadable_private_text_setting_means_30_days(loaded_schema: None) -> None:
    """A value beyond the floor is refused where it is written. A missing setting still means 30 days.

    The reader still treats a non-number as missing. That path is a key with no
    bound: this setting can no longer store one.
    """
    assert loaded_schema is None
    setting = "00000000-0000-7000-8000-000000000242"
    huge = "00000000-0000-7000-8000-000000000243"
    result = _script(_FIXTURE + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{setting}', '{_TENANT}', 'conversations.private_text.max_days',
                    '100000000000000000000'::jsonb)""",
        "the setting is beyond its floor") + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{setting}', '{_TENANT}', 'conversations.private_text.max_days',
                    '{{"days": 7}}'::jsonb)""",
        "the setting is beyond its floor") + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{setting}', '{_TENANT}', 'not.a.bound',
                    '100000000000000000000'::jsonb);
        {_private_row(huge, expires="now() + interval '1 day'")}
    """ + _fail(
        _private_row("00000000-0000-7000-8000-000000000244",
                     expires="now() + interval '31 days'"),
        "private text expiry is past 30 days") + f"""
        select case
            when kazsocial_tenant_setting_int('{_TENANT}', 'not.a.bound') is not null
                then 'unreadable-became-a-number'
            else 'ok' end;
    """)
    assert result == "ok"


_WORKSPACE = "00000000-0000-7000-8000-000000000011"


def _x_details(app: str) -> str:
    return f"""
        insert into x_apps (id, tenant_id, name)
            values ('{app}', '{_TENANT}', 'app-{app[-4:]}');
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('{_ACCOUNT}', '{_TENANT}', '{app}');
    """


_MEMBER = "00000000-0000-7000-8000-0000000000c4"


def _confirmer() -> str:
    return f"""
        insert into users (id, email, email_folded)
            values ('00000000-0000-7000-8000-0000000000c3',
                    'confirm@repair.test', 'confirm@repair.test')
            on conflict do nothing;
        insert into members (id, tenant_id, user_id)
            values ('{_MEMBER}', '{_TENANT}',
                    '00000000-0000-7000-8000-0000000000c3')
            on conflict do nothing;
    """


def _watch(monitor: str, *, consent: str = "null", active: str = "true",
           kind: str = "account", via: str = "search_recent", person: str = _PERSON) -> str:
    consent_sql = "null" if consent == "null" else f"'{consent}'"
    person_sql = "null" if person == "null" else f"'{person}'"
    extra = ""
    cols = ""
    vals = ""
    if active == "true":
        extra = _confirmer()
        cols = ", confirmed_by, confirmed_at"
        vals = f", '{_MEMBER}', now()"
    return extra + f"""
        insert into x_monitors (id, tenant_id, workspace_id, kind, fetch_via, name, query,
                                person_id, consent_record_id, active{cols})
            values ('{monitor}', '{_TENANT}', '{_WORKSPACE}', '{kind}', '{via}', 'watch',
                    'from:someone', {person_sql}, {consent_sql}, {active}{vals});
    """


def test_an_account_watch_needs_that_consent(loaded_schema: None) -> None:
    """Refused, withdrawn, another person, another purpose, no digest, no consent."""
    assert loaded_schema is None
    no_digest = "00000000-0000-7000-8000-000000000246"
    refused = "00000000-0000-7000-8000-000000000248"
    withdrawn = "00000000-0000-7000-8000-00000000024a"
    other_purpose = "00000000-0000-7000-8000-00000000024c"
    other_person = "00000000-0000-7000-8000-00000000024e"
    good = "00000000-0000-7000-8000-000000000252"
    result = _script(_FIXTURE + f"""
        {_consent(no_digest, _DIGEST, purpose="account_watch")}
    """ + _fail(_watch("00000000-0000-7000-8000-000000000247", consent=no_digest),
                "an account watch needs consent") + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(refused, _DIGEST, purpose="account_watch", granted="false")}
    """ + _fail(_watch("00000000-0000-7000-8000-000000000249", consent=refused),
                "an account watch needs consent") + f"""
        {_consent(withdrawn, _DIGEST, purpose="account_watch", withdrawn="now()")}
    """ + _fail(_watch("00000000-0000-7000-8000-00000000024b", consent=withdrawn),
                "an account watch needs consent") + f"""
        {_consent(other_purpose, _DIGEST)}
    """ + _fail(_watch("00000000-0000-7000-8000-00000000024d", consent=other_purpose),
                "an account watch needs consent") + f"""
        {_consent(other_person, _OTHER, purpose="account_watch")}
    """ + _fail(_watch("00000000-0000-7000-8000-00000000024f", consent=other_person),
                "an account watch needs consent")
        + _fail(_watch("00000000-0000-7000-8000-000000000250"),
                "an account watch needs consent") + f"""
        {_watch("00000000-0000-7000-8000-000000000251", active="false")}
        {_consent(good, _DIGEST, purpose="account_watch")}
        {_watch("00000000-0000-7000-8000-000000000253", consent=good)}
        select 'ok';
    """)
    assert result == "ok"


def test_timeline_and_a_person_are_only_for_an_account_watch(loaded_schema: None) -> None:
    assert loaded_schema is None
    result = _script(_FIXTURE + _fail(
        _watch("00000000-0000-7000-8000-000000000246", kind="keyword", via="timeline",
               person="null", active="false"),
        "timeline is only for an account watch") + _fail(
        _watch("00000000-0000-7000-8000-000000000247", kind="keyword", person=_PERSON,
               active="false"),
        "only an account watch names a person") + """
        select 'ok';
    """)
    assert result == "ok"


def test_withdrawing_account_watch_consent_deletes_only_its_posts(loaded_schema: None) -> None:
    assert loaded_schema is None
    app = "00000000-0000-7000-8000-000000000246"
    consent = "00000000-0000-7000-8000-000000000247"
    watch = "00000000-0000-7000-8000-000000000248"
    other = "00000000-0000-7000-8000-000000000249"
    exclusive = "00000000-0000-7000-8000-00000000024a"
    shared = "00000000-0000-7000-8000-00000000024b"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_x_details(app)}
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(watch, consent=consent)}
        {_confirmer()}
        insert into x_monitors (id, tenant_id, workspace_id, kind, name, query,
                                confirmed_by, confirmed_at)
            values ('{other}', '{_TENANT}', '{_WORKSPACE}', 'keyword', 'brand', 'kazsocial',
                    '{_MEMBER}', now());
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{exclusive}', '{_TENANT}', '{_ACCOUNT}', 'p1', 'acct', 'one'),
                   ('{shared}', '{_TENANT}', '{_ACCOUNT}', 'p2', 'acct', 'two');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-00000000024c', '{_TENANT}', '{watch}',
                    '{exclusive}', 'p1'),
                   ('00000000-0000-7000-8000-00000000024d', '{_TENANT}', '{watch}',
                    '{shared}', 'p2'),
                   ('00000000-0000-7000-8000-00000000024e', '{_TENANT}', '{other}',
                    '{shared}', 'p2');
        update consent_records set withdrawn_at = now() where id = '{consent}';
        set constraints all immediate;
        select case
            when (select active from x_monitors where id = '{watch}') then 'watch-stayed-active'
            when exists (select 1 from x_monitor_matches where monitor_id = '{watch}')
                then 'watch-matches-stayed'
            when exists (select 1 from x_posts where id = '{exclusive}') then 'exclusive-post-stayed'
            when not exists (select 1 from x_posts where id = '{shared}') then 'shared-post-was-deleted'
            when not exists (select 1 from x_monitor_matches
                             where monitor_id = '{other}' and post_id = '{shared}')
                then 'other-match-was-deleted'
            when (select active from x_monitors where id = '{other}') is not true
                then 'other-monitor-stopped'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_changed_consent_hash_stops_only_the_watch_it_no_longer_matches(loaded_schema: None) -> None:
    assert loaded_schema is None
    consent = "00000000-0000-7000-8000-000000000246"
    watch = "00000000-0000-7000-8000-000000000247"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(watch, consent=consent)}
        update consent_records set subject_key_hash = {_OTHER} where id = '{consent}';
        set constraints all immediate;
        select case when (select active from x_monitors where id = '{watch}')
            then 'watch-stayed-active' else 'ok' end;
    """)
    assert result == "ok"


def test_deleting_the_consent_or_the_person_stops_the_watch(loaded_schema: None) -> None:
    assert loaded_schema is None
    app = "00000000-0000-7000-8000-000000000246"
    consent = "00000000-0000-7000-8000-000000000247"
    watch = "00000000-0000-7000-8000-000000000248"
    post = "00000000-0000-7000-8000-000000000249"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_x_details(app)}
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(watch, consent=consent)}
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{post}', '{_TENANT}', '{_ACCOUNT}', 'p1', 'acct', 'one');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-00000000024a', '{_TENANT}', '{watch}',
                    '{post}', 'p1');
        delete from consent_records where id = '{consent}';
        select case
            when (select active from x_monitors where id = '{watch}') then 'watch-stayed-active'
            when exists (select 1 from x_monitor_matches where monitor_id = '{watch}')
                then 'matches-stayed'
            when exists (select 1 from x_posts where id = '{post}') then 'post-stayed'
            else 'ok' end;
    """)
    assert result == "ok"
    person_watch = "00000000-0000-7000-8000-00000000024b"
    person_post = "00000000-0000-7000-8000-00000000024c"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_x_details(app)}
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(person_watch, consent=consent)}
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{person_post}', '{_TENANT}', '{_ACCOUNT}', 'p9', 'acct', 'nine');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-00000000024d', '{_TENANT}', '{person_watch}',
                    '{person_post}', 'p9');
        delete from conv_people where id = '{_PERSON}';
        select case
            when (select active from x_monitors where id = '{person_watch}')
                then 'watch-stayed-active'
            when exists (select 1 from x_posts where id = '{person_post}') then 'post-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_user_metrics_of_another_user_are_refused(loaded_schema: None) -> None:
    assert loaded_schema is None
    app = "00000000-0000-7000-8000-000000000246"
    good = "00000000-0000-7000-8000-000000000247"
    result = _script(_FIXTURE + _x_details(app) + _fail(
        f"""insert into x_user_metrics (id, tenant_id, x_account_id, x_user_id, taken_at)
            values ('00000000-0000-7000-8000-000000000248', '{_TENANT}', '{_ACCOUNT}',
                    'other', now())""",
        "metrics of another user") + _fail(
        f"""insert into x_user_metrics (id, tenant_id, x_user_id, taken_at)
            values ('00000000-0000-7000-8000-000000000249', '{_TENANT}', 'acct', now())""",
        "metrics of another user") + f"""
        insert into x_user_metrics (id, tenant_id, x_account_id, x_user_id, taken_at, followers)
            values ('{good}', '{_TENANT}', '{_ACCOUNT}', 'acct', now(), 10);
    """ + _fail(
        f"update x_user_metrics set x_user_id = 'other' where id = '{good}'",
        "metrics of another user") + """
        select 'ok';
    """)
    assert result == "ok"


def test_release_touches_private_rows_only(loaded_schema: None) -> None:
    assert loaded_schema is None
    public = "00000000-0000-7000-8000-000000000260"
    private = "00000000-0000-7000-8000-000000000261"
    result = _script(_FIXTURE + f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{public}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'pub-260', 'public', now(), now(), 'hello');
        {_private_row(private, expires="now() + interval '1 day'")}
        select kazsocial_release_interaction_text('{_TENANT}', '{public}');
        select kazsocial_release_interaction_text('{_TENANT}', '{private}');
        select case
            when (select text from conv_interactions where id = '{public}') <> 'hello'
                then 'public-was-cleared'
            when (select text from conv_interactions where id = '{private}') <> ''
                then 'private-was-kept'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_thread_with_interactions_cannot_change_visibility(loaded_schema: None) -> None:
    assert loaded_schema is None
    thread = "00000000-0000-7000-8000-000000000262"
    item = "00000000-0000-7000-8000-000000000263"
    result = _script(_FIXTURE + f"""
        insert into conv_threads (id, tenant_id, account_id, network, external_id, visibility,
                                  started_at, last_activity_at)
            values ('{thread}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'stay-public', 'public',
                    now(), now());
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, conversation_id, text)
            values ('{item}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'in-public', 'public', now(), now(), '{thread}', 'hello');
    """ + _fail(
        f"update conv_threads set visibility = 'private' where id = '{thread}'",
        "thread visibility cannot change while it has interactions") + f"""
        update conv_interactions set language = 'en' where id = '{item}';
        select case when (select text from conv_interactions where id = '{item}') = 'hello'
            then 'ok' else 'text-changed' end;
    """)
    assert result == "ok"


def test_a_digest_change_stops_the_watch_only_at_commit(loaded_schema: None) -> None:
    """Rotation in one transaction keeps the watch. A digest left invalid stops it."""
    assert loaded_schema is None
    app = "00000000-0000-7000-8000-000000000264"
    consent = "00000000-0000-7000-8000-000000000265"
    watch = "00000000-0000-7000-8000-000000000266"
    post = "00000000-0000-7000-8000-000000000267"
    rotated = "decode('0a0b0c0d', 'hex')"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_x_details(app)}
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(watch, consent=consent)}
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{post}', '{_TENANT}', '{_ACCOUNT}', 'p-rot', 'acct', 'kept');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-000000000268', '{_TENANT}', '{watch}',
                    '{post}', 'p-rot');
        update conv_people set subject_key_hash = {rotated} where id = '{_PERSON}';
        update consent_records set subject_key_hash = {rotated} where id = '{consent}';
        set constraints all immediate;
        select case when (select active from x_monitors where id = '{watch}')
            then 'ok' else 'rotation-stopped-the-watch' end;
    """)
    assert result == "ok"
    result = _script(_FIXTURE + f"""
        update conv_people set subject_key_hash = {_DIGEST} where id = '{_PERSON}';
        {_x_details(app)}
        {_consent(consent, _DIGEST, purpose="account_watch")}
        {_watch(watch, consent=consent)}
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{post}', '{_TENANT}', '{_ACCOUNT}', 'p-gone', 'acct', 'gone');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-000000000269', '{_TENANT}', '{watch}',
                    '{post}', 'p-gone');
        update conv_people set subject_key_hash = null where id = '{_PERSON}';
        update x_monitors set last_polled_at = now() where id = '{watch}';
        set constraints all immediate;
        select case
            when (select active from x_monitors where id = '{watch}') then 'watch-stayed-active'
            when exists (select 1 from x_monitor_matches where monitor_id = '{watch}')
                then 'matches-stayed'
            when exists (select 1 from x_posts where id = '{post}') then 'post-stayed'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_active_monitor_needs_confirmation(loaded_schema: None) -> None:
    assert loaded_schema is None
    result = _script(_FIXTURE + _fail(
        f"""insert into x_monitors (id, tenant_id, workspace_id, kind, name, query)
            values ('00000000-0000-7000-8000-00000000026a', '{_TENANT}', '{_WORKSPACE}',
                    'keyword', 'brand', 'kazsocial');""",
        "a monitor needs confirmation") + " select 'ok';")
    assert result == "ok"


def test_a_network_deletion_clears_one_copy_and_never_restores_it(loaded_schema: None) -> None:
    """The text, the inbox item, the x_posts row, the match, the slot and the memory go.

    Another account and another tenant keep their copy. Writing the text back does nothing.
    """
    assert loaded_schema is None
    other_account = "00000000-0000-7000-8000-00000000026e"
    other_tenant = "00000000-0000-7000-8000-000000000270"
    result = _script(_FIXTURE + _x_details("00000000-0000-7000-8000-00000000026d") + _watch(
        "00000000-0000-7000-8000-00000000026f", kind="keyword", person="null") + f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-00000000026b', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'post-del', 'public', now(), now(), 'hello');
        insert into conv_inbox_items (id, tenant_id, account_id, interaction_id, received_at)
            values ('00000000-0000-7000-8000-00000000026c', '{_TENANT}', '{_ACCOUNT}',
                    '00000000-0000-7000-8000-00000000026b', now());
        insert into conv_intake_work (id, tenant_id, account_id, interaction_id, status, queued_at)
            values ('00000000-0000-7000-8000-0000000002c0', '{_TENANT}', '{_ACCOUNT}',
                    '00000000-0000-7000-8000-00000000026b', 'pending', now());
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('00000000-0000-7000-8000-000000000271', '{_TENANT}', '{_ACCOUNT}',
                    'post-del', 'acct', 'hello');
        insert into x_monitor_matches (id, tenant_id, monitor_id, post_id, x_post_id)
            values ('00000000-0000-7000-8000-000000000272', '{_TENANT}',
                    '00000000-0000-7000-8000-00000000026f',
                    '00000000-0000-7000-8000-000000000271', 'post-del');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('00000000-0000-7000-8000-000000000273', '{_TENANT}', '{_ACCOUNT}',
                    'digest-aaa'),
                   ('00000000-0000-7000-8000-000000000280', '{_TENANT}', '{_ACCOUNT}',
                    'post-del');
        insert into flow_runs (id, tenant_id, action_id, status, ask_kind,
                               interaction_id, account_id)
            values ('00000000-0000-7000-8000-000000000281', '{_TENANT}', 'flows.draft',
                    'done', 'task', '00000000-0000-7000-8000-00000000026b', '{_ACCOUNT}');
        insert into memory_episodes (id, tenant_id, account_id, person_id, kind, source_kind,
                                     source_id, occurred_at, speaker_kind, provenance, body)
            values ('00000000-0000-7000-8000-000000000274', '{_TENANT}', '{_ACCOUNT}',
                    '{_PERSON}', 'mention', 'interaction', 'post-del', now(), 'the_person',
                    'network_mention', 'hello');
        insert into memory_facts (id, tenant_id, account_id, subject, predicate, object,
                                  provenance, speaker_kind, source_ref)
            values ('00000000-0000-7000-8000-000000000275', '{_TENANT}', '{_ACCOUNT}',
                    's', 'p', 'o', 'network_post', 'the_person', 'post-del');
        insert into memory_facts (id, tenant_id, account_id, subject, predicate, object,
                                  provenance, speaker_kind, source_episode_id)
            values ('00000000-0000-7000-8000-000000000282', '{_TENANT}', '{_ACCOUNT}',
                    's2', 'p', 'o', 'network_post', 'the_person',
                    '00000000-0000-7000-8000-000000000274');
        insert into memory_vectors (id, tenant_id, owner_kind, owner_id, account_id,
                                    body, body_folded, model, dimensions, embedding)
            values ('00000000-0000-7000-8000-000000000283', '{_TENANT}', 'fact',
                    '00000000-0000-7000-8000-000000000282', '{_ACCOUNT}',
                    'v', 'v', 'm', 3, '[0,0,0]');
        insert into memory_facts (id, tenant_id, account_id, subject, predicate, object,
                                  provenance, speaker_kind, source_ref, source_episode_id)
            values ('00000000-0000-7000-8000-000000000284', '{_TENANT}', '{_ACCOUNT}',
                    's3', 'p', 'o', 'network_post', 'the_person', 'still-here',
                    '00000000-0000-7000-8000-000000000274');
        insert into memory_vectors (id, tenant_id, owner_kind, owner_id, account_id,
                                    body, body_folded, model, dimensions, embedding)
            values ('00000000-0000-7000-8000-000000000285', '{_TENANT}', 'fact',
                    '00000000-0000-7000-8000-000000000284', '{_ACCOUNT}',
                    'v', 'v', 'm', 3, '[0,0,0]');
        insert into memory_summaries (id, tenant_id, account_id, person_id, kind, body)
            values ('00000000-0000-7000-8000-000000000286', '{_TENANT}', '{_ACCOUNT}',
                    '{_PERSON}', 'person', 'quoted');
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 display_name, first_seen, last_seen)
            values ('00000000-0000-7000-8000-000000000287', '{_TENANT}', '{_ACCOUNT}',
                    'x.network', 'other-user', 'kept', 'Kept', now(), now());
        insert into memory_summaries (id, tenant_id, account_id, person_id, kind, body)
            values ('00000000-0000-7000-8000-000000000288', '{_TENANT}', '{_ACCOUNT}',
                    '00000000-0000-7000-8000-000000000287', 'person', 'other-summary');
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle,
                                   connected_at)
            values ('{other_account}', '{_TENANT}', '{_WORKSPACE}', 'x.network', 'other-acct',
                    'other', now());
        insert into x_account_details (id, tenant_id, x_app_id)
            values ('{other_account}', '{_TENANT}', '00000000-0000-7000-8000-00000000026d');
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('00000000-0000-7000-8000-000000000276', '{_TENANT}', '{other_account}',
                    'post-del', 'other-acct', 'kept');
        insert into memory_episodes (id, tenant_id, account_id, kind, source_kind, source_id,
                                     occurred_at, speaker_kind, provenance, body)
            values ('00000000-0000-7000-8000-000000000277', '{_TENANT}', '{other_account}',
                    'mention', 'interaction', 'post-del', now(), 'the_person', 'network_mention',
                    'kept');
        -- One platform id in two organisations, as an upgrade can leave it.
        delete from conv_account_holders;
        insert into tenants (id, slug, name_en, name_ar)
            values ('{other_tenant}', 'other', 'Other', 'Other');
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('00000000-0000-7000-8000-000000000278', '{other_tenant}', 'main', 'Main', 'Main');
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle,
                                   connected_at)
            values ('00000000-0000-7000-8000-000000000279', '{other_tenant}',
                    '00000000-0000-7000-8000-000000000278', 'x.network', 'acct', 'repair', now());
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-00000000027a', '{other_tenant}',
                    '00000000-0000-7000-8000-000000000279', 'x.network',
                    'conversations.mention', 'post-del', 'public', now(), now(), 'kept');
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at, post_key)
            values ('00000000-0000-7000-8000-00000000028b', '{_TENANT}', '{_ACCOUNT}',
                    'post-del', 'content', 'deleted', now(), 'digest-aaa');
        update conv_interactions
            set text = 'back', deleted_on_network_at = null
            where id = '00000000-0000-7000-8000-00000000026b';
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('00000000-0000-7000-8000-00000000028a', '{_TENANT}', '{_ACCOUNT}',
                    'post-del', 'acct', 'again');
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at, post_key)
            values ('00000000-0000-7000-8000-0000000002a0', '{_TENANT}', '{_ACCOUNT}',
                    'post-late', 'content', 'withheld', now(), 'digest-late');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-00000000029f', '{_TENANT}', '{_ACCOUNT}',
                    'x.network', 'conversations.mention', 'post-late', 'public', now(), now(),
                    'late-text');
        select case
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-00000000026b') <> '' then 'text-returned'
            when (select deleted_on_network_at from conv_interactions
                  where id = '00000000-0000-7000-8000-00000000026b') is null then 'stamp-cleared'
            when (select body from x_posts
                  where id = '00000000-0000-7000-8000-00000000028a') <> '' then 'replay-post'
            when exists (select 1 from conv_inbox_items
                         where id = '00000000-0000-7000-8000-00000000026c') then 'inbox-stayed'
            when exists (select 1 from x_posts
                         where id = '00000000-0000-7000-8000-000000000271') then 'post-stayed'
            when exists (select 1 from x_monitor_matches
                         where id = '00000000-0000-7000-8000-000000000272') then 'match-stayed'
            when exists (select 1 from flow_answers
                         where id = '00000000-0000-7000-8000-000000000273') then 'slot-stayed'
            when not exists (select 1 from flow_answers
                             where id = '00000000-0000-7000-8000-000000000280') then 'raw-slot-gone'
            when exists (select 1 from flow_runs
                         where id = '00000000-0000-7000-8000-000000000281') then 'run-stayed'
            when exists (select 1 from memory_episodes
                         where id = '00000000-0000-7000-8000-000000000274') then 'episode-stayed'
            when exists (select 1 from memory_facts
                         where id = '00000000-0000-7000-8000-000000000275') then 'fact-stayed'
            when exists (select 1 from memory_facts
                         where id = '00000000-0000-7000-8000-000000000282') then 'episode-fact-stayed'
            when exists (select 1 from memory_vectors
                         where id = '00000000-0000-7000-8000-000000000283') then 'episode-vector-stayed'
            when not exists (select 1 from memory_facts
                             where id = '00000000-0000-7000-8000-000000000284') then 'other-source-gone'
            when not exists (select 1 from memory_vectors
                             where id = '00000000-0000-7000-8000-000000000285') then 'other-vector-gone'
            when (select body from memory_summaries
                  where id = '00000000-0000-7000-8000-000000000286') <> '' then 'summary-kept'
            when (select body from memory_summaries
                  where id = '00000000-0000-7000-8000-000000000288') <> 'other-summary'
                then 'other-summary'
            when (select handled_at from conv_network_deletions
                  where id = '00000000-0000-7000-8000-00000000028b') is null then 'unhandled'
            when not exists (select 1 from x_posts
                             where id = '00000000-0000-7000-8000-000000000276') then 'other-post-gone'
            when not exists (select 1 from memory_episodes
                             where id = '00000000-0000-7000-8000-000000000277') then 'other-episode-gone'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-00000000027a') <> 'kept' then 'other-tenant'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-00000000029f') <> '' then 'late-text'
            when (select status from conv_intake_work
                  where id = '00000000-0000-7000-8000-0000000002c0') <> 'cancelled'
                then 'work-not-cancelled'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_person_deleted_on_the_network_is_not_stored_again(loaded_schema: None) -> None:
    """Text, private text, memory, the watch, the handle and the name go.

    The external id stays. Another account and another tenant keep their copy.
    """
    assert loaded_schema is None
    victim = "00000000-0000-7000-8000-00000000028c"
    other_account = "00000000-0000-7000-8000-00000000028d"
    other_person = "00000000-0000-7000-8000-00000000028e"
    other_tenant = "00000000-0000-7000-8000-00000000028f"
    consent = "00000000-0000-7000-8000-000000000290"
    watch = "00000000-0000-7000-8000-000000000291"
    other_watch = "00000000-0000-7000-8000-000000000292"
    other_consent = "00000000-0000-7000-8000-000000000293"
    result = _script(_FIXTURE + f"""
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 display_name, subject_key_hash, first_seen, last_seen)
            values ('{victim}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'gone-user',
                    'alice', 'Alice', {_OTHER}, now(), now());
        insert into conv_handles (id, tenant_id, person_id, handle, seen_from)
            values ('00000000-0000-7000-8000-000000000294', '{_TENANT}', '{victim}',
                    'alice', now());
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('00000000-0000-7000-8000-000000000295', '{_TENANT}', '{_ACCOUNT}',
                    'x.network', 'conversations.mention', 'post-p', 'public', now(), now(),
                    '{victim}', 'hello');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id,
                                       text_expires_at, text)
            values ('00000000-0000-7000-8000-000000000296', '{_TENANT}', '{_ACCOUNT}',
                    'x.network', 'conversations.private_message', 'dm-p', 'private', now(), now(),
                    '{victim}', now() + interval '1 day', 'secret');
        insert into memory_episodes (id, tenant_id, account_id, person_id, kind, source_kind,
                                     source_id, occurred_at, speaker_kind, provenance, body)
            values ('00000000-0000-7000-8000-000000000297', '{_TENANT}', '{_ACCOUNT}',
                    '{victim}', 'dm_in', 'interaction', 'gone-user', now(), 'the_person',
                    'private_message', 'secret');
        insert into memory_facts (id, tenant_id, account_id, person_id, subject, predicate,
                                  object, provenance, speaker_kind, source_ref)
            values ('00000000-0000-7000-8000-000000000298', '{_TENANT}', '{_ACCOUNT}',
                    '{victim}', 's', 'p', 'o', 'private_message', 'the_person', 'gone-user');
        {_consent(consent, _OTHER, purpose="account_watch")}
        {_watch(watch, consent=consent, person=victim)}
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle,
                                   connected_at)
            values ('{other_account}', '{_TENANT}', '{_WORKSPACE}', 'x.network',
                    'other-acct', 'other', now());
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 display_name, subject_key_hash, first_seen, last_seen)
            values ('{other_person}', '{_TENANT}', '{other_account}', 'x.network', 'gone-user',
                    'kept', 'Kept', {_DIGEST}, now(), now());
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('00000000-0000-7000-8000-000000000299', '{_TENANT}', '{other_account}',
                    'x.network', 'conversations.mention', 'post-p', 'public', now(), now(),
                    '{other_person}', 'kept');
        {_consent(other_consent, _DIGEST, purpose="account_watch")}
        {_watch(other_watch, consent=other_consent, person=other_person)}
        -- One platform id in two organisations, as an upgrade can leave it.
        delete from conv_account_holders;
        insert into tenants (id, slug, name_en, name_ar)
            values ('{other_tenant}', 'other2', 'Other', 'Other');
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('00000000-0000-7000-8000-00000000029a', '{other_tenant}',
                    'main', 'Main', 'Main');
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle,
                                   connected_at)
            values ('00000000-0000-7000-8000-00000000029b', '{other_tenant}',
                    '00000000-0000-7000-8000-00000000029a', 'x.network', 'acct', 'repair', now());
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 display_name, first_seen, last_seen)
            values ('00000000-0000-7000-8000-00000000029c', '{other_tenant}',
                    '00000000-0000-7000-8000-00000000029b', 'x.network', 'gone-user',
                    'tenant', 'Tenant', now(), now());
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at)
            values ('00000000-0000-7000-8000-00000000029d', '{_TENANT}', '{_ACCOUNT}',
                    'gone-user', 'person', 'suspended', now());
        update conv_people set handle = 'alice', display_name = 'Alice' where id = '{victim}';
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('00000000-0000-7000-8000-00000000029e', '{_TENANT}', '{_ACCOUNT}',
                    'x.network', 'conversations.mention', 'post-new', 'public', now(), now(),
                    '{victim}', 'again');
        select case
            when (select handle from conv_people where id = '{victim}') <> '' then 'handle-kept'
            when (select display_name from conv_people where id = '{victim}') <> ''
                then 'name-kept'
            when (select external_user_id from conv_people where id = '{victim}') <> 'gone-user'
                then 'id-lost'
            when exists (select 1 from conv_handles
                         where id = '00000000-0000-7000-8000-000000000294') then 'old-handle'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-000000000295') <> '' then 'public-text'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-000000000296') <> '' then 'private-text'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-00000000029e') <> '' then 'replay-text'
            when exists (select 1 from memory_episodes
                         where id = '00000000-0000-7000-8000-000000000297') then 'episode'
            when exists (select 1 from memory_facts
                         where id = '00000000-0000-7000-8000-000000000298') then 'fact'
            when (select active from x_monitors where id = '{watch}') then 'watch-active'
            when (select handle from conv_people where id = '{other_person}') <> 'kept'
                then 'other-account'
            when (select text from conv_interactions
                  where id = '00000000-0000-7000-8000-000000000299') <> 'kept'
                then 'other-account-text'
            when not (select active from x_monitors where id = '{other_watch}')
                then 'other-watch'
            when (select handle from conv_people
                  where id = '00000000-0000-7000-8000-00000000029c') <> 'tenant'
                then 'other-tenant'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_lifted_tombstone_stores_new_text_and_keeps_the_old(loaded_schema: None) -> None:
    """A reversible hide can lift. Deleted content cannot.

    The old row stays empty. Text stored after the lift is kept, and a new
    hide clears that text. Consent from before the return does not count.
    """
    assert loaded_schema is None
    dead = "00000000-0000-7000-8000-0000000002b0"
    dead_row = "00000000-0000-7000-8000-0000000002b1"
    opened = "00000000-0000-7000-8000-0000000002b2"
    opened_row = "00000000-0000-7000-8000-0000000002b3"
    held = "00000000-0000-7000-8000-0000000002b4"
    held_row = "00000000-0000-7000-8000-0000000002b5"
    post = "00000000-0000-7000-8000-0000000002b6"
    post_row = "00000000-0000-7000-8000-0000000002b7"
    replay = "00000000-0000-7000-8000-0000000002b8"
    old_consent = "00000000-0000-7000-8000-0000000002b9"
    watch_consent = "00000000-0000-7000-8000-0000000002ba"
    public = "00000000-0000-7000-8000-0000000002bb"
    private = "00000000-0000-7000-8000-0000000002bc"
    watch = "00000000-0000-7000-8000-0000000002bd"
    person_row = "00000000-0000-7000-8000-0000000002be"
    fresh = "00000000-0000-7000-8000-0000000002bf"
    new_consent = "00000000-0000-7000-8000-0000000002c0"
    fresh_private = "00000000-0000-7000-8000-0000000002c1"
    episode = "00000000-0000-7000-8000-0000000002c2"
    early = "00000000-0000-7000-8000-0000000002c3"
    new_watch = "00000000-0000-7000-8000-0000000002c5"
    result = _script(_FIXTURE + _x_details("00000000-0000-7000-8000-0000000002c4") + f"""
        update conv_people
            set subject_key_hash = {_OTHER}, handle = 'alice', display_name = 'Alice'
            where id = '{_PERSON}';
        insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, purpose,
                                     granted, recorded_at)
            values ('{old_consent}', '{_TENANT}', 'audience_person', {_OTHER},
                    'store_private_text', true, now() - interval '2 hours'),
                   ('{watch_consent}', '{_TENANT}', 'audience_person', {_OTHER},
                    'account_watch', true, now() - interval '2 hours');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{dead}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-dead', 'public', now(), now(), 'gone'),
                   ('{held}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-held', 'public', now(), now(), 'hidden');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('{public}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-person', 'public', now(), now(), '{_PERSON}', 'hello');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id,
                                       consent_record_id, text)
            values ('{private}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.private_message', 'dm-old', 'private', now(), now(),
                    '{_PERSON}', '{old_consent}', 'secret');
        {_watch(watch, consent=watch_consent)}
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{post}', '{_TENANT}', '{_ACCOUNT}', 'post-x', 'acct', 'hello');
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at)
            values ('{dead_row}', '{_TENANT}', '{_ACCOUNT}', 'post-dead', 'content', 'deleted',
                    now() - interval '1 hour'),
                   ('{held_row}', '{_TENANT}', '{_ACCOUNT}', 'post-held', 'content', 'suspended',
                    now() - interval '1 hour'),
                   ('{post_row}', '{_TENANT}', '{_ACCOUNT}', 'post-x', 'content', 'withheld',
                    now() - interval '1 hour'),
                   ('{opened}', '{_TENANT}', '{_ACCOUNT}', 'post-open', 'content', 'protected',
                    now() - interval '1 hour'),
                   ('{person_row}', '{_TENANT}', '{_ACCOUNT}', 'user', 'person', 'deleted',
                    now() - interval '1 hour');
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{replay}', '{_TENANT}', '{_ACCOUNT}', 'post-x', 'acct', 'again');
    """ + _fail(
        f"""update conv_network_deletions set lifted_at = now() - interval '30 minutes'
            where id = '{dead_row}'""",
        "deleted content cannot be lifted") + _fail(
        f"""insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                               kind, network_at, lifted_at)
            values ('{early}', '{_TENANT}', '{_ACCOUNT}', 'post-early', 'content', 'suspended',
                    now() - interval '1 hour', now() - interval '30 minutes')""",
        "a deletion is lifted by a later update") + f"""
        update conv_network_deletions
            set lifted_at = now() - interval '30 minutes'
            where id in ('{held_row}', '{post_row}', '{opened}', '{person_row}');
        update conv_interactions set text = 'back' where id = '{held}';
        update conv_people set handle = 'alice2', display_name = 'Alice Two' where id = '{_PERSON}';
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{opened_row}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'post-open', 'public', now(), now(), 'now-visible');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('{fresh}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-new', 'public', now(), now(), '{_PERSON}', 'served');
        update x_posts set body = 'visible' where id = '{replay}';
    """ + _fail(
        f"""insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                          visibility, occurred_at, received_at, person_id,
                                          consent_record_id, text)
            values ('{fresh_private}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.private_message', 'dm-new', 'private', now(), now(),
                    '{_PERSON}', '{old_consent}', 'nope')""",
        "private text needs consent or expiry") + _fail(
        f"""update x_monitors set active = true where id = '{watch}'""",
        "an account watch needs consent") + _fail(
        f"""update conv_network_deletions
            set lifted_at = now() - interval '20 minutes' where id = '{opened}'""",
        "a lift is not moved") + f"""
        insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, purpose,
                                     granted)
            values ('{new_consent}', '{_TENANT}', 'audience_person', {_OTHER},
                    'store_private_text', true),
                   ('{new_watch}', '{_TENANT}', 'audience_person', {_OTHER},
                    'account_watch', true);
        update x_monitors
            set active = true, consent_record_id = '{new_watch}'
            where id = '{watch}';
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id,
                                       consent_record_id, text)
            values ('{fresh_private}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.private_message', 'dm-new', 'private', now(), now(),
                    '{_PERSON}', '{new_consent}', 'again');
        insert into memory_episodes (id, tenant_id, account_id, person_id, kind, source_kind,
                                     source_id, occurred_at, speaker_kind, provenance, body)
            values ('{episode}', '{_TENANT}', '{_ACCOUNT}', '{_PERSON}', 'mention', 'interaction',
                    'post-new', now(), 'the_person', 'network_mention', 'served');
        do $$
        begin
            if (select text from conv_interactions where id = '{fresh}') is distinct from 'served'
                then raise exception 'new-text-missing'; end if;
            if (select text from conv_interactions where id = '{fresh_private}')
                is distinct from 'again' then raise exception 'new-private-missing'; end if;
            if (select text from conv_interactions where id = '{opened_row}')
                is distinct from 'now-visible' then raise exception 'opened-text-missing'; end if;
            if (select deleted_on_network_at from conv_interactions where id = '{opened_row}')
                is not null then raise exception 'opened-was-stamped'; end if;
            if (select body from x_posts where id = '{replay}') is distinct from 'visible'
                then raise exception 'new-post-missing'; end if;
            if (select handle from conv_people where id = '{_PERSON}') is distinct from 'alice2'
                then raise exception 'new-handle-missing'; end if;
            if not exists (select 1 from memory_episodes where id = '{episode}')
                then raise exception 'new-episode-missing'; end if;
            if not (select active from x_monitors where id = '{watch}')
                then raise exception 'watch-not-restarted'; end if;
        end $$;
        update conv_network_deletions set lifted_at = null
            where id in ('{person_row}', '{post_row}');
        select case
            when (select text from conv_interactions where id = '{dead}') <> '' then 'dead-text'
            when (select text from conv_interactions where id = '{held}') <> '' then 'old-text'
            when (select deleted_on_network_at from conv_interactions where id = '{held}')
                is null then 'stamp-cleared'
            when (select text from conv_interactions where id = '{public}') <> '' then 'person-old'
            when (select text from conv_interactions where id = '{private}') <> '' then 'old-private'
            when (select text from conv_interactions where id = '{fresh}') <> '' then 'rehide-text'
            when (select text from conv_interactions where id = '{fresh_private}') <> ''
                then 'rehide-private'
            when (select deleted_on_network_at from conv_interactions where id = '{fresh}')
                is null then 'rehide-unstamped'
            when (select handle from conv_people where id = '{_PERSON}') <> '' then 'rehide-handle'
            when (select deleted_on_network_at from conv_people where id = '{_PERSON}')
                is null then 'person-stamp-cleared'
            when (select external_user_id from conv_people where id = '{_PERSON}') <> 'user'
                then 'id-lost'
            when exists (select 1 from memory_episodes where id = '{episode}') then 'episode-back'
            when exists (select 1 from x_posts where id = '{post}') then 'original-post'
            when exists (select 1 from x_posts where id = '{replay}') then 'replay-post'
            when (select text from conv_interactions where id = '{opened_row}')
                is distinct from 'now-visible' then 'opened-lost'
            when (select lifted_at from conv_network_deletions where id = '{dead_row}')
                is not null then 'dead-lifted'
            when (select lifted_at from conv_network_deletions where id = '{opened}')
                is null then 'open-not-lifted'
            when not exists (select 1 from conv_network_deletions where id = '{person_row}')
                then 'tombstone-deleted'
            when (select active from x_monitors where id = '{watch}') then 'watch-restarted'
            else 'ok' end;
    """)
    assert result == "ok"


def test_deleted_content_cannot_be_lifted_by_renaming_it(loaded_schema: None) -> None:
    """Deleted content stays deleted. A lift is not in the future.

    Suspended content may become deleted, and that clears the text again.
    The account, external id and subject of a tombstone do not change.
    """
    assert loaded_schema is None
    dead = "00000000-0000-7000-8000-0000000003e0"
    dead_row = "00000000-0000-7000-8000-0000000003e1"
    held = "00000000-0000-7000-8000-0000000003e2"
    held_row = "00000000-0000-7000-8000-0000000003e3"
    later = "00000000-0000-7000-8000-0000000003e4"
    other_account = "00000000-0000-7000-8000-0000000003e5"
    named = "a tombstone does not change what it names"
    result = _script(_FIXTURE + f"""
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{dead}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-dead', 'public', now(), now(), 'gone'),
                   ('{held}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'conversations.mention',
                    'post-held', 'public', now(), now(), 'hidden');
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at)
            values ('{dead_row}', '{_TENANT}', '{_ACCOUNT}', 'post-dead', 'content', 'deleted',
                    now() - interval '1 hour'),
                   ('{held_row}', '{_TENANT}', '{_ACCOUNT}', 'post-held', 'content', 'suspended',
                    now() - interval '1 hour'),
                   ('{later}', '{_TENANT}', '{_ACCOUNT}', 'post-later', 'content', 'protected',
                    now() - interval '1 hour');
    """ + _fail(
        f"""update conv_network_deletions
            set kind = 'suspended', lifted_at = now() - interval '30 minutes'
            where id = '{dead_row}'""",
        "deleted content stays deleted") + _fail(
        f"""update conv_network_deletions set kind = 'suspended' where id = '{dead_row}'""",
        "deleted content stays deleted") + _fail(
        f"""update conv_network_deletions
            set lifted_at = now() - interval '30 minutes' where id = '{dead_row}'""",
        "deleted content cannot be lifted") + _fail(
        f"""update conv_network_deletions set account_id = '{other_account}'
            where id = '{dead_row}'""",
        named) + _fail(
        f"""update conv_network_deletions set external_id = 'other' where id = '{dead_row}'""",
        named) + _fail(
        f"""update conv_network_deletions set subject = 'person' where id = '{dead_row}'""",
        named) + _fail(
        f"""update conv_network_deletions
            set lifted_at = now() + interval '1 minute' where id = '{later}'""",
        "a lift is not in the future") + f"""
        update conv_network_deletions
            set lifted_at = now() - interval '30 minutes' where id = '{held_row}';
        update conv_interactions set text = 'back' where id = '{held}';
        update conv_network_deletions
            set kind = 'deleted', lifted_at = null where id = '{held_row}';
        select case
            when (select text from conv_interactions where id = '{held}') <> '' then 'not-cleared'
            when (select kind from conv_network_deletions where id = '{held_row}') <> 'deleted'
                then 'not-deleted'
            when (select lifted_at from conv_network_deletions where id = '{held_row}')
                is not null then 'still-lifted'
            when (select text from conv_interactions where id = '{dead}') <> '' then 'dead-text'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_kind_only_deletion_clears_every_copy(loaded_schema: None) -> None:
    """Setting only kind to deleted clears copies stored after a lift.

    PostgreSQL fires "update of lifted_at" only when that column is in the
    statement. The before trigger clears lifted_at itself, so every module
    must also listen for kind. A person tombstone is cleared the same way.
    """
    assert loaded_schema is None
    content = "00000000-0000-7000-8000-0000000005a0"
    content_row = "00000000-0000-7000-8000-0000000005a1"
    person = "00000000-0000-7000-8000-0000000005a2"
    person_talk = "00000000-0000-7000-8000-0000000005a3"
    person_row = "00000000-0000-7000-8000-0000000005a4"
    post = "00000000-0000-7000-8000-0000000005a5"
    episode = "00000000-0000-7000-8000-0000000005a6"
    person_episode = "00000000-0000-7000-8000-0000000005a7"
    answer = "00000000-0000-7000-8000-0000000005a8"
    run = "00000000-0000-7000-8000-0000000005a9"
    app = "00000000-0000-7000-8000-0000000005aa"
    result = _script(_FIXTURE + _x_details(app) + f"""
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at, post_key)
            values ('{content_row}', '{_TENANT}', '{_ACCOUNT}', 'post-second', 'content',
                    'suspended', now() - interval '1 hour', 'digest-second'),
                   ('{person_row}', '{_TENANT}', '{_ACCOUNT}', 'user-2', 'person',
                    'suspended', now() - interval '1 hour', '');
        update conv_network_deletions
            set lifted_at = now() - interval '30 minutes'
            where id in ('{content_row}', '{person_row}');
        insert into conv_people (id, tenant_id, account_id, network, external_user_id, handle,
                                 display_name, first_seen, last_seen)
            values ('{person}', '{_TENANT}', '{_ACCOUNT}', 'x.network', 'user-2',
                    'named', 'Named', now(), now());
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, text)
            values ('{content}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'post-second', 'public', now(), now(), 'again');
        insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                                       visibility, occurred_at, received_at, person_id, text)
            values ('{person_talk}', '{_TENANT}', '{_ACCOUNT}', 'x.network',
                    'conversations.mention', 'dm-2', 'public', now(), now(), '{person}', 'again');
        insert into x_posts (id, tenant_id, x_account_id, x_post_id, author_x_user_id, body)
            values ('{post}', '{_TENANT}', '{_ACCOUNT}', 'post-second', 'acct', 'again');
        insert into memory_episodes (id, tenant_id, account_id, kind, source_kind, source_id,
                                     occurred_at, speaker_kind, provenance, body)
            values ('{episode}', '{_TENANT}', '{_ACCOUNT}', 'mention', 'interaction',
                    'post-second', now(), 'the_person', 'network_mention', 'again');
        insert into memory_episodes (id, tenant_id, account_id, person_id, kind, source_kind,
                                     source_id, occurred_at, speaker_kind, provenance, body)
            values ('{person_episode}', '{_TENANT}', '{_ACCOUNT}', '{person}', 'mention',
                    'interaction', 'user-2', now(), 'the_person', 'network_mention', 'again');
        insert into flow_answers (id, tenant_id, account_id, post_key)
            values ('{answer}', '{_TENANT}', '{_ACCOUNT}', 'digest-second');
        insert into flow_runs (id, tenant_id, action_id, status, ask_kind, interaction_id,
                               account_id)
            values ('{run}', '{_TENANT}', 'flows.draft', 'done', 'task', '{person_talk}',
                    '{_ACCOUNT}');
        update conv_network_deletions set kind = 'deleted'
            where id in ('{content_row}', '{person_row}');
        select case
            when (select text from conv_interactions where id = '{content}') <> ''
                then 'content-text'
            when exists (select 1 from x_posts where id = '{post}') then 'post-kept'
            when exists (select 1 from memory_episodes where id = '{episode}') then 'episode-kept'
            when exists (select 1 from flow_answers where id = '{answer}') then 'answer-kept'
            when (select handle from conv_people where id = '{person}') <> '' then 'person-handle'
            when (select display_name from conv_people where id = '{person}') <> ''
                then 'person-name'
            when (select text from conv_interactions where id = '{person_talk}') <> ''
                then 'person-text'
            when exists (select 1 from memory_episodes where id = '{person_episode}')
                then 'person-episode'
            when exists (select 1 from flow_runs where id = '{run}') then 'person-run'
            when (select lifted_at from conv_network_deletions where id = '{content_row}')
                is not null then 'content-still-lifted'
            when (select lifted_at from conv_network_deletions where id = '{person_row}')
                is not null then 'person-still-lifted'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_approval_card_is_accepted_once_for_the_version_shown(loaded_schema: None) -> None:
    """The linked member who may approve accepts one card, for that draft version, before it expires.

    A draft change voids the card and supersedes the request. A new version needs
    a new request. The first request asks for two approvals, so the first card
    does not close it. A second acceptance, an old version, a revoked link and a member
    without the permission are refused. The member is set active: an invited member
    cannot decide.
    """
    assert loaded_schema is None
    role = "00000000-0000-7000-8000-0000000002e0"
    grant = "00000000-0000-7000-8000-0000000002e1"
    perm = "00000000-0000-7000-8000-0000000002e2"
    connection = "00000000-0000-7000-8000-0000000002e3"
    link = "00000000-0000-7000-8000-0000000002e4"
    other_link = "00000000-0000-7000-8000-0000000002e5"
    draft = "00000000-0000-7000-8000-0000000002e6"
    request = "00000000-0000-7000-8000-0000000002e7"
    card = "00000000-0000-7000-8000-0000000002e8"
    again = "00000000-0000-7000-8000-0000000002e9"
    stale = "00000000-0000-7000-8000-0000000002ea"
    request_2 = "00000000-0000-7000-8000-0000000002eb"
    late = "00000000-0000-7000-8000-0000000002ec"
    request_3 = "00000000-0000-7000-8000-0000000002ed"
    old = "00000000-0000-7000-8000-0000000002ee"
    revoked = "00000000-0000-7000-8000-0000000002ef"
    request_4 = "00000000-0000-7000-8000-0000000002f0"
    result = _script(_FIXTURE + _confirmer() + f"""
        update members set status = 'active' where id = '{_MEMBER}';
        insert into roles (id, tenant_id, key, name_en, name_ar)
            values ('{role}', '{_TENANT}', 'reviewer', 'Reviewer', 'مراجع');
        insert into role_permissions (id, tenant_id, role_id, permission)
            values ('{perm}', '{_TENANT}', '{role}', 'approval.decide');
        insert into channel_connections (id, tenant_id, workspace_id, kind, name)
            values ('{connection}', '{_TENANT}', '{_WORKSPACE}', 'channels.telegram', 'desk');
        insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id,
                                   verified_at)
            values ('{link}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-1', now()),
                   ('{other_link}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-2', now());
        insert into conv_drafts (id, tenant_id, account_id, action)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply');
        insert into approval_requests (id, tenant_id, workspace_id, subject_type, subject_id,
                                       draft_id, requested_by_kind, required_approvals, expires_at)
            values ('{request}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, now() + interval '1 day'),
                   ('{request_2}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, now() + interval '1 day'),
                   ('{request_3}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, now() + interval '1 day'),
                   ('{request_4}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, now() + interval '1 day');
        insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, member_id,
                                            draft_id, draft_version, expires_at)
            values ('{card}', '{_TENANT}', '{request}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day'),
                   ('{again}', '{_TENANT}', '{request}', '{other_link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day'),
                   ('{stale}', '{_TENANT}', '{request_2}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day'),
                   ('{old}', '{_TENANT}', '{request_3}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() - interval '1 minute');
        insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id,
                                   verified_at, revoked_at)
            values ('{revoked}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-3', now(), now());
        insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, member_id,
                                            draft_id, draft_version, expires_at)
            values ('{request_4}', '{_TENANT}', '{request_4}', '{revoked}', '{_MEMBER}', '{draft}',
                    1, now() + interval '1 day');
    """ + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{card}'""",
        "the member may not approve") + f"""
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant}', '{_TENANT}', '{_MEMBER}', '{role}');
    """ + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{old}'""",
        "the card has expired") + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{request_4}'""",
        "the card is not from a linked member") + f"""
        update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{card}';
    """ + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{again}'""",
        "an approval is accepted once") + f"""
        update conv_drafts set current_version = 2 where id = '{draft}';
    """ + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{stale}'""",
        "the card is already decided") + f"""
        insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, member_id,
                                            draft_id, draft_version, expires_at)
            values ('{late}', '{_TENANT}', '{request_2}', '{other_link}', '{_MEMBER}', '{draft}',
                    2, now() + interval '1 day');
    """ + _fail(
        f"""update channel_approval_cards
            set status = 'accepted', decided_at = now() where id = '{late}'""",
        "the request is closed") + f"""
        insert into approval_requests (id, tenant_id, workspace_id, subject_type, subject_id,
                                       draft_id, requested_by_kind, expires_at)
            values ('00000000-0000-7000-8000-0000000002f5', '{_TENANT}', '{_WORKSPACE}',
                    'draft', '{draft}', '{draft}', 'member', now() + interval '1 day');
        insert into channel_approval_cards (id, tenant_id, approval_request_id, link_id, member_id,
                                            draft_id, draft_version, expires_at)
            values ('00000000-0000-7000-8000-0000000002f6', '{_TENANT}',
                    '00000000-0000-7000-8000-0000000002f5', '{other_link}', '{_MEMBER}',
                    '{draft}', 2, now() + interval '1 day');
        update channel_approval_cards
            set status = 'accepted', decided_at = now()
            where id = '00000000-0000-7000-8000-0000000002f6';
        select case
            when (select status from channel_approval_cards where id = '{card}') <> 'accepted'
                then 'first-not-accepted'
            when (select status from channel_approval_cards where id = '{stale}') <> 'void'
                then 'stale-not-void'
            when (select status from approval_requests where id = '{request}') <> 'superseded'
                then 'old-request-lived'
            when (select status from approval_requests where id = '{request_2}') <> 'superseded'
                then 'second-request-lived'
            when (select status from channel_approval_cards
                  where id = '00000000-0000-7000-8000-0000000002f6') <> 'accepted'
                then 'new-request-refused'
            when (select draft_version from channel_approval_cards where id = '{card}') <> 1
                then 'old-version-rewritten'
            when (select draft_version from approval_decisions where request_id = '{request}') <> 1
                then 'decision-version'
            when (select draft_version from approval_decisions
                  where request_id = '00000000-0000-7000-8000-0000000002f5') <> 2
                then 'new-decision-version'
            when (select count(*) from approval_decisions
                  where request_id = '{request}' and decided_by = '{_MEMBER}'
                    and decision = 'approve' and channel = '') <> 1
                then 'decision-missing'
            else 'ok' end;
    """)
    assert result == "ok"


def test_an_approval_card_refuses_the_rows_the_review_accepted(loaded_schema: None) -> None:
    """Scope, status, expiry, fingerprint, immutability and a second member.

    The database clock decides expiry. A decided card writes approval_decisions
    in the same statement. One member accepts once, whatever distinct_approvers says.
    """
    assert loaded_schema is None
    role = "00000000-0000-7000-8000-0000000003a0"
    perm = "00000000-0000-7000-8000-0000000003a1"
    grant = "00000000-0000-7000-8000-0000000003a2"
    user2 = "00000000-0000-7000-8000-0000000003a3"
    member2 = "00000000-0000-7000-8000-0000000003a4"
    grant2 = "00000000-0000-7000-8000-0000000003a5"
    user3 = "00000000-0000-7000-8000-0000000003a6"
    member3 = "00000000-0000-7000-8000-0000000003a7"
    grant3 = "00000000-0000-7000-8000-0000000003a8"
    other_ws = "00000000-0000-7000-8000-0000000003a9"
    unit = "00000000-0000-7000-8000-0000000003aa"
    other_unit = "00000000-0000-7000-8000-0000000003ab"
    other_account = "00000000-0000-7000-8000-0000000003ac"
    connection = "00000000-0000-7000-8000-0000000003ad"
    link = "00000000-0000-7000-8000-0000000003ae"
    link2 = "00000000-0000-7000-8000-0000000003af"
    link_b = "00000000-0000-7000-8000-0000000003b0"
    link_c = "00000000-0000-7000-8000-0000000003b1"
    revoked = "00000000-0000-7000-8000-0000000003b2"
    draft = "00000000-0000-7000-8000-0000000003b3"
    draft2 = "00000000-0000-7000-8000-0000000003b4"
    policy = "00000000-0000-7000-8000-0000000003b5"
    delegation = "00000000-0000-7000-8000-0000000003b6"
    message = "00000000-0000-7000-8000-0000000003b7"
    request_w = "00000000-0000-7000-8000-0000000003c0"
    card_w = "00000000-0000-7000-8000-0000000003c1"
    request_a = "00000000-0000-7000-8000-0000000003c2"
    card_a = "00000000-0000-7000-8000-0000000003c3"
    request_o = "00000000-0000-7000-8000-0000000003c4"
    card_o = "00000000-0000-7000-8000-0000000003c5"
    request_s = "00000000-0000-7000-8000-0000000003c6"
    card_s = "00000000-0000-7000-8000-0000000003c7"
    card_s2 = "00000000-0000-7000-8000-0000000003c8"
    card_b = "00000000-0000-7000-8000-0000000003c9"
    request_r = "00000000-0000-7000-8000-0000000003ca"
    card_r = "00000000-0000-7000-8000-0000000003cb"
    request_n = "00000000-0000-7000-8000-0000000003cc"
    card_n = "00000000-0000-7000-8000-0000000003cd"
    card_n2 = "00000000-0000-7000-8000-0000000003ce"
    card_n3 = "00000000-0000-7000-8000-0000000003cf"
    request_k = "00000000-0000-7000-8000-0000000003d0"
    card_k = "00000000-0000-7000-8000-0000000003d1"
    link_k = "00000000-0000-7000-8000-0000000003d2"
    bad = "00000000-0000-7000-8000-0000000003d3"
    card_rx = "00000000-0000-7000-8000-0000000003d4"
    wrong = "insert or update on table \"channel_approval_cards\" violates foreign key " \
            "constraint \"channel_approval_cards_request_draft\""
    accept = (
        "update channel_approval_cards set status = 'accepted', "
        "decided_at = timestamp '2000-01-01'"
    )
    reject = (
        "update channel_approval_cards set status = 'rejected', "
        "decided_at = timestamp '2000-01-01'"
    )
    result = _script(_FIXTURE + _confirmer() + f"""
        insert into users (id, email, email_folded)
            values ('{user2}', 'two@repair.test', 'two@repair.test'),
                   ('{user3}', 'three@repair.test', 'three@repair.test');
        insert into members (id, tenant_id, user_id, status)
            values ('{member2}', '{_TENANT}', '{user2}', 'active'),
                   ('{member3}', '{_TENANT}', '{user3}', 'active');
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('{other_ws}', '{_TENANT}', 'other', 'Other', 'أخرى');
        insert into org_units (id, tenant_id, name_en, name_ar)
            values ('{unit}', '{_TENANT}', 'Desk', 'مكتب'),
                   ('{other_unit}', '{_TENANT}', 'Other', 'آخر');
        update workspaces set org_unit_id = '{unit}' where id = '{_WORKSPACE}';
        insert into roles (id, tenant_id, key, name_en, name_ar)
            values ('{role}', '{_TENANT}', 'reviewer-b', 'Reviewer', 'مراجع');
        insert into role_permissions (id, tenant_id, role_id, permission)
            values ('{perm}', '{_TENANT}', '{role}', 'approval.decide');
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant}', '{_TENANT}', '{_MEMBER}', '{role}');
        insert into channel_connections (id, tenant_id, workspace_id, kind, name)
            values ('{connection}', '{_TENANT}', '{_WORKSPACE}', 'channels.telegram', 'desk-b');
        insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id,
                                   verified_at)
            values ('{link}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-1', now()),
                   ('{link2}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-2', now()),
                   ('{link_b}', '{_TENANT}', '{member2}', '{connection}', 'staff-b', now()),
                   ('{link_c}', '{_TENANT}', '{member3}', '{connection}', 'staff-c', now()),
                   ('{link_k}', '{_TENANT}', '{_MEMBER}', '{connection}', 'staff-k', now());
        insert into channel_links (id, tenant_id, member_id, connection_id, external_user_id,
                                   verified_at, revoked_at)
            values ('{revoked}', '{_TENANT}', '{member3}', '{connection}', 'staff-x', now(), now());
        insert into conv_drafts (id, tenant_id, account_id, action, created_by)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', '{_MEMBER}'),
                   ('{draft2}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null);
        insert into approval_policies (id, tenant_id, action, second_approver, distinct_approvers)
            values ('{policy}', '{_TENANT}', 'conversations.reply', false, false);
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request_w}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_a}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day'),
                   ('{request_o}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day'),
                   ('{request_s}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_r}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day'),
                   ('{request_k}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day');
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, draft_id, draft_version,
                expires_at, channel, channel_message_id)
            values ('{card_w}', '{_TENANT}', '{request_w}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', 'channels.telegram', '{message}'),
                   ('{card_a}', '{_TENANT}', '{request_a}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', '', null),
                   ('{card_o}', '{_TENANT}', '{request_o}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', '', null),
                   ('{card_s}', '{_TENANT}', '{request_s}', '{link}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', 'channels.telegram', '{message}'),
                   ('{card_s2}', '{_TENANT}', '{request_s}', '{link2}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', '', null),
                   ('{card_r}', '{_TENANT}', '{request_r}', '{link_c}', '{member3}', '{draft}', 1,
                    now() + interval '1 day', 'channels.telegram', '{message}'),
                   ('{card_rx}', '{_TENANT}', '{request_r}', '{revoked}', '{member3}', '{draft}', 1,
                    now() + interval '1 day', '', null),
                   ('{card_k}', '{_TENANT}', '{request_k}', '{link_k}', '{_MEMBER}', '{draft}', 1,
                    now() + interval '1 day', '', null);
    """ + _fail(f"{accept} where id = '{card_w}'", "the member is not active") + f"""
        update members set status = 'suspended' where id = '{_MEMBER}';
    """ + _fail(f"{accept} where id = '{card_w}'", "the member is not active") + f"""
        update members set status = 'removed' where id = '{_MEMBER}';
    """ + _fail(f"{accept} where id = '{card_w}'", "the member is not active") + f"""
        update members set status = 'active' where id = '{_MEMBER}';
        update member_roles set scope_kind = 'workspace', scope_id = '{other_ws}'
            where id = '{grant}';
    """ + _fail(f"{accept} where id = '{card_w}'", "the member may not approve") + f"""
        update member_roles set scope_kind = 'workspace', scope_id = '{_WORKSPACE}'
            where id = '{grant}';
        {accept} where id = '{card_w}';
        update member_roles set conditions = '[\"never\"]'::jsonb, scope_kind = 'tenant',
            scope_id = null where id = '{grant}';
    """ + _fail(f"{accept} where id = '{card_a}'", "the member may not approve") + f"""
        update member_roles set conditions = '[]'::jsonb, scope_kind = 'account',
            scope_id = '{other_account}' where id = '{grant}';
    """ + _fail(f"{accept} where id = '{card_a}'", "the member may not approve") + f"""
        update member_roles set scope_id = '{_ACCOUNT}' where id = '{grant}';
        {accept} where id = '{card_a}';
        update member_roles set scope_kind = 'org_unit', scope_id = '{other_unit}'
            where id = '{grant}';
    """ + _fail(f"{accept} where id = '{card_o}'", "the member may not approve") + f"""
        update member_roles set scope_id = '{unit}' where id = '{grant}';
        {accept} where id = '{card_o}';
        delete from member_roles where id = '{grant}';
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant2}', '{_TENANT}', '{member2}', '{role}');
        insert into delegations (
                id, tenant_id, from_member_id, to_member_id, role_id, starts_at, ends_at)
            values ('{delegation}', '{_TENANT}', '{member2}', '{_MEMBER}', null,
                    now() - interval '1 day', now() + interval '1 day');
    """ + _fail(f"{accept} where id = '{card_s}'", "the member may not approve") + f"""
        update delegations set role_id = '{role}', revoked_at = now() where id = '{delegation}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the member may not approve") + f"""
        update delegations set revoked_at = null, ends_at = now() - interval '1 minute',
            starts_at = now() - interval '1 day' where id = '{delegation}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the member may not approve") + f"""
        update delegations set starts_at = now() + interval '1 hour',
            ends_at = now() + interval '2 hours' where id = '{delegation}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the member may not approve") + f"""
        update delegations set starts_at = now() - interval '1 day',
            ends_at = now() + interval '1 day', workspace_id = '{other_ws}'
            where id = '{delegation}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the member may not approve") + f"""
        update delegations set workspace_id = null where id = '{delegation}';
        update approval_requests set requested_by = '{_MEMBER}' where id = '{request_s}';
    """ + _fail(
        f"{accept} where id = '{card_s}'",
        "the member may not approve their own request") + f"""
        update approval_requests set requested_by = null where id = '{request_s}';
        update approval_policies set second_approver = true where id = '{policy}';
    """ + _fail(
        f"{accept} where id = '{card_s}'",
        "the member may not approve their own request") + f"""
        update approval_policies set second_approver = false where id = '{policy}';
        update conv_drafts set created_by = null where id = '{draft}';
        update approval_requests set status = 'cancelled' where id = '{request_s}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the request is closed") + f"""
        update approval_requests set status = 'rejected' where id = '{request_s}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the request is closed") + _fail(
        f"update approval_requests set status = 'approved' where id = '{request_s}'",
        "a request is approved only by its decisions") + f"""
        update approval_requests set status = 'expired' where id = '{request_s}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the request is closed") + f"""
        update approval_requests set status = 'pending', expires_at = now() - interval '1 minute'
            where id = '{request_s}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the request has expired") + f"""
        update approval_requests set expires_at = now() + interval '1 day' where id = '{request_s}';
        update channel_approval_cards set expires_at = now() - interval '1 minute'
            where id = '{card_s}';
    """ + _fail(f"{accept} where id = '{card_s}'", "the card has expired") + f"""
        update channel_approval_cards set expires_at = now() + interval '1 day'
            where id = '{card_s}';
    """ + _fail(
        f"""insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, draft_id, draft_version,
                expires_at)
            values ('{bad}', '{_TENANT}', '{request_s}', '{link_k}', '{_MEMBER}', '{draft2}', 1,
                    now() + interval '1 day')""",
        wrong) + _fail(
        f"update channel_approval_cards set draft_version = 2 where id = '{card_s}'",
        "the card cannot change") + _fail(
        f"update channel_approval_cards set shown_digest = 'later' where id = '{card_s}'",
        "the card cannot change") + f"""
        {accept} where id = '{card_s}';
    """ + _fail(
        f"update channel_approval_cards set member_id = '{member2}' where id = '{card_s}'",
        "the card cannot change") + _fail(
        f"update channel_approval_cards set expires_at = now() + interval '2 days' "
        f"where id = '{card_s}'",
        "a decided card cannot change") + _fail(
        f"delete from channel_approval_cards where id = '{card_s}'",
        "a decided card cannot be deleted") + f"""
        update channel_links set revoked_at = now() where id = '{link}';
        update channel_approval_cards set updated_at = now() where id = '{card_s}';
        update channel_links set revoked_at = null where id = '{link}';
    """ + _fail(f"{accept} where id = '{card_s2}'", "an approval is accepted once") + f"""
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, draft_id, draft_version,
                expires_at, channel, channel_message_id)
            values ('{card_b}', '{_TENANT}', '{request_s}', '{link_b}', '{member2}', '{draft}', 1,
                    now() + interval '1 day', 'channels.telegram', '{message}');
        {accept} where id = '{card_b}';
        update members set status = 'invited' where id = '{member3}';
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant3}', '{_TENANT}', '{member3}', '{role}');
    """ + _fail(f"{reject} where id = '{card_r}'", "the member is not active") + f"""
        update members set status = 'active' where id = '{member3}';
        delete from member_roles where id = '{grant3}';
    """ + _fail(f"{reject} where id = '{card_r}'", "the member may not approve") + f"""
        insert into member_roles (id, tenant_id, member_id, role_id, scope_kind, scope_id)
            values ('{grant3}', '{_TENANT}', '{member3}', '{role}', 'workspace', '{other_ws}');
    """ + _fail(f"{reject} where id = '{card_r}'", "the member may not approve") + f"""
        update member_roles set scope_kind = 'tenant', scope_id = null where id = '{grant3}';
    """ + _fail(f"{reject} where id = '{card_rx}'", "the card is not from a linked member") + f"""
        update channel_approval_cards set expires_at = now() - interval '1 minute'
            where id = '{card_r}';
    """ + _fail(f"{reject} where id = '{card_r}'", "the card has expired") + f"""
        update channel_approval_cards set expires_at = now() + interval '1 day'
            where id = '{card_r}';
        update approval_requests set status = 'cancelled' where id = '{request_r}';
    """ + _fail(f"{reject} where id = '{card_r}'", "the request is closed") + f"""
        update approval_requests set status = 'pending' where id = '{request_r}';
        {reject} where id = '{card_r}';
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, requested_by_kind,
                expires_at, subject_digest)
            values ('{request_n}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', now() + interval '1 day', '');
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, shown_digest, expires_at)
            values ('{card_n}', '{_TENANT}', '{request_n}', '{link}', '{_MEMBER}', '',
                    now() + interval '1 day');
    """ + _fail(f"{accept} where id = '{card_n}'", "the card is void") + f"""
        update approval_requests set subject_digest = 'shown-1' where id = '{request_n}';
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, shown_digest, expires_at)
            values ('{card_n2}', '{_TENANT}', '{request_n}', '{link2}', '{_MEMBER}', 'shown-1',
                    now() + interval '1 day');
        update approval_requests set subject_digest = 'shown-2' where id = '{request_n}';
    """ + _fail(f"{accept} where id = '{card_n2}'", "the card is already decided") + f"""
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, shown_digest, expires_at)
            values ('{card_n3}', '{_TENANT}', '{request_n}', '{link_k}', '{_MEMBER}', 'shown-1',
                    now() + interval '1 day');
    """ + _fail(f"{accept} where id = '{card_n3}'", "the request is closed") + _fail(
        f"update channel_approval_cards set shown_digest = 'shown-2' where id = '{card_n3}'",
        "the card cannot change") + f"""
        delete from channel_approval_cards where id = '{card_n3}';
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, requested_by_kind,
                expires_at, subject_digest)
            values ('00000000-0000-7000-8000-0000000003d5', '{_TENANT}', '{_WORKSPACE}',
                    'action', '{draft}', 'agent', now() + interval '1 day', 'shown-2');
        insert into channel_approval_cards (
                id, tenant_id, approval_request_id, link_id, member_id, shown_digest, expires_at,
                channel, channel_message_id)
            values ('{card_n3}', '{_TENANT}', '00000000-0000-7000-8000-0000000003d5',
                    '{link_k}', '{_MEMBER}', 'shown-2', now() + interval '1 day',
                    'channels.telegram', '{message}');
        {accept} where id = '{card_n3}';
        {accept} where id = '{card_k}';
        do $$
        begin
            if (select count(*) from approval_decisions
                where request_id = '{request_s}') <> 2 then
                raise exception 'two-members';
            end if;
            if (select delegated_from from approval_decisions
                where request_id = '{request_s}' and decided_by = '{_MEMBER}')
                is distinct from '{member2}' then
                raise exception 'lender-missing';
            end if;
            if (select delegated_from from approval_decisions
                where request_id = '{request_s}' and decided_by = '{member2}')
                is not null then
                raise exception 'own-right-named-a-lender';
            end if;
            if (select status from channel_approval_cards where id = '{card_s2}')
                is distinct from 'pending' then
                raise exception 'second-link';
            end if;
        end $$;
        delete from channel_links where id = '{link_k}';
        delete from approval_requests where id = '{request_s}';
        select case
            when (select decided_at from channel_approval_cards where id = '{card_w}')
                < now() - interval '5 minutes' then 'clock-ignored'
            when (select channel from approval_decisions
                  where request_id = '{request_w}' and decided_by = '{_MEMBER}')
                is distinct from 'channels.telegram' then 'channel-missing'
            when (select channel_message_id from approval_decisions
                  where request_id = '{request_w}' and decided_by = '{_MEMBER}')
                is distinct from '{message}' then 'message-missing'
            when (select count(*) from approval_decisions where request_id = '{request_s}') <> 0
                then 'cascade-left-decisions'
            when exists (select 1 from channel_approval_cards where id = '{card_s}')
                then 'cascade-left-card'
            when exists (select 1 from channel_approval_cards where id = '{card_k}')
                then 'link-cascade-left-card'
            when (select decision from approval_decisions
                  where request_id = '{request_r}' and decided_by = '{member3}')
                is distinct from 'reject' then 'reject-missing'
            when (select decision from approval_decisions
                  where request_id = '00000000-0000-7000-8000-0000000003d5'
                    and decided_by = '{_MEMBER}')
                is distinct from 'approve' then 'subject-missing'
            when (select status from approval_requests where id = '{request_n}')
                is distinct from 'superseded' then 'digest-not-superseded'
            when (select subject_digest from approval_requests where id = '{request_n}')
                is distinct from 'shown-1' then 'digest-rewritten'
            when (select status from channel_approval_cards where id = '{card_n2}')
                is distinct from 'void' then 'digest-not-void'
            when (select status from approval_requests where id = '{request_w}')
                is distinct from 'pending' then 'request-closed-by-card'
            when (select count(*) from approval_decisions where request_id = '{request_a}') <> 1
                then 'account-scope-refused'
            when (select count(*) from approval_decisions where request_id = '{request_o}') <> 1
                then 'org-scope-refused'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_decision_holds_every_road_to_the_text_that_was_approved(loaded_schema: None) -> None:
    """A direct decision is held to the same rule as a card.

    The lender must hold the role now. A changed draft supersedes the request.
    A decision records that version and cannot be rewritten.
    """
    assert loaded_schema is None
    role = "00000000-0000-7000-8000-0000000004a0"
    perm = "00000000-0000-7000-8000-0000000004a1"
    grant_a = "00000000-0000-7000-8000-0000000004a2"
    user_b = "00000000-0000-7000-8000-0000000004a3"
    member_b = "00000000-0000-7000-8000-0000000004a4"
    user_c = "00000000-0000-7000-8000-0000000004a5"
    member_c = "00000000-0000-7000-8000-0000000004a6"
    grant_b = "00000000-0000-7000-8000-0000000004a7"
    other_ws = "00000000-0000-7000-8000-0000000004a8"
    draft = "00000000-0000-7000-8000-0000000004a9"
    draft_done = "00000000-0000-7000-8000-0000000004aa"
    policy = "00000000-0000-7000-8000-0000000004ab"
    request = "00000000-0000-7000-8000-0000000004ac"
    request_2 = "00000000-0000-7000-8000-0000000004ad"
    request_done = "00000000-0000-7000-8000-0000000004ae"
    delegation = "00000000-0000-7000-8000-0000000004af"
    again = "00000000-0000-7000-8000-0000000004b0"
    decision = "00000000-0000-7000-8000-0000000004b1"
    decision_b = "00000000-0000-7000-8000-0000000004b2"
    bare = "00000000-0000-7000-8000-0000000004b3"
    switch = "00000000-0000-7000-8000-0000000004b4"
    switch_2 = "00000000-0000-7000-8000-0000000004b5"
    scope = "00000000-0000-7000-8000-0000000004b6"
    result = _script(_FIXTURE + _confirmer() + f"""
        update members set status = 'active' where id = '{_MEMBER}';
        insert into users (id, email, email_folded)
            values ('{user_b}', 'bee@repair.test', 'bee@repair.test'),
                   ('{user_c}', 'cee@repair.test', 'cee@repair.test');
        insert into members (id, tenant_id, user_id, status)
            values ('{member_b}', '{_TENANT}', '{user_b}', 'active'),
                   ('{member_c}', '{_TENANT}', '{user_c}', 'active');
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('{other_ws}', '{_TENANT}', 'side', 'Side', 'جانب');
        insert into roles (id, tenant_id, key, name_en, name_ar)
            values ('{role}', '{_TENANT}', 'reviewer-e', 'Reviewer', 'مراجع');
        insert into role_permissions (id, tenant_id, role_id, permission)
            values ('{perm}', '{_TENANT}', '{role}', 'approval.decide');
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant_a}', '{_TENANT}', '{_MEMBER}', '{role}');
        insert into conv_drafts (id, tenant_id, account_id, action, created_by)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null),
                   ('{draft_done}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null);
        insert into approval_policies (id, tenant_id, action, second_approver)
            values ('{policy}', '{_TENANT}', 'conversations.reply', false);
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_done}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft_done}',
                    '{draft_done}', 'member', 1, '{policy}', now() + interval '1 day');
        insert into delegations (
                id, tenant_id, from_member_id, to_member_id, role_id, starts_at, ends_at)
            values ('{delegation}', '{_TENANT}', '{member_b}', '{member_c}', '{role}',
                    now() - interval '1 day', now() + interval '1 day');
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_c}', 'approve', '')""",
        "the member may not approve") + f"""
        update delegations set from_member_id = '{_MEMBER}', to_member_id = '{member_b}'
            where id = '{delegation}';
        update members set status = 'suspended' where id = '{_MEMBER}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve") + f"""
        update members set status = 'active' where id = '{_MEMBER}';
        update member_roles set scope_kind = 'workspace', scope_id = '{other_ws}'
            where id = '{grant_a}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve") + f"""
        update member_roles set scope_kind = 'tenant', scope_id = null where id = '{grant_a}';
        update member_roles set conditions = '[\"x\"]'::jsonb where id = '{grant_a}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve") + f"""
        update member_roles set conditions = '[]'::jsonb, expires_at = now() - interval '1 minute'
            where id = '{grant_a}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve") + f"""
        update member_roles set expires_at = null where id = '{grant_a}';
        insert into delegations (
                id, tenant_id, from_member_id, to_member_id, role_id, starts_at, ends_at)
            values ('{again}', '{_TENANT}', '{member_b}', '{member_c}', '{role}',
                    now() - interval '1 day', now() + interval '1 day');
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_c}', 'approve', '')""",
        "the member may not approve") + f"""
        update approval_requests set requested_by = '{_MEMBER}' where id = '{request}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve their own request") + f"""
        update approval_requests set requested_by = null where id = '{request}';
        update conv_drafts set created_by = '{_MEMBER}' where id = '{draft}';
        update approval_policies set second_approver = true where id = '{policy}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '')""",
        "the member may not approve their own request") + f"""
        update approval_policies set second_approver = false where id = '{policy}';
        update conv_drafts set created_by = null where id = '{draft}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel, draft_version)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '', 9)""",
        "the decision does not match the request") + f"""
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel, decided_at,
                delegated_from)
            values ('{decision}', '{_TENANT}', '{request}', '{member_b}', 'approve', '',
                    timestamp '2000-01-01', '{member_c}');
        update conv_drafts set current_version = 2 where id = '{draft}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_b}', '{_TENANT}', '{request}', '{_MEMBER}', 'approve', '')""",
        "the request is closed") + f"""
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request_2}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_b}', '{_TENANT}', '{request_2}', '{_MEMBER}', 'approve', '');
    """ + _fail(
        f"update approval_requests set status = 'approved' where id = '{request_2}'",
        "a request is approved only by its decisions") + f"""
        do $$
        begin
            if (select status from approval_requests where id = '{request_2}')
                is distinct from 'pending' then
                raise exception 'one-approval-approved';
            end if;
            if kazsocial_request_permits('{_TENANT}', '{request_2}') is not false then
                raise exception 'one-approval-permitted';
            end if;
        end $$;
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('00000000-0000-7000-8000-0000000004b9', '{_TENANT}', '{request_2}',
                    '{member_b}', 'approve', '');
        do $$
        begin
            if (select status from approval_requests where id = '{request_2}')
                is distinct from 'approved' then
                raise exception 'two-approvals';
            end if;
            if (select approvals_count from approval_requests where id = '{request_2}')
                is distinct from 2 then
                raise exception 'two-count';
            end if;
            if kazsocial_request_permits('{_TENANT}', '{request_2}') is not true then
                raise exception 'approved-text-refused';
            end if;
        end $$;
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('00000000-0000-7000-8000-0000000004b8', '{_TENANT}', '{request_done}',
                    '{_MEMBER}', 'edit_and_approve', '');
        update approval_requests set claimed_at = now() where id = '{request_done}';
        {_done_effect(request_done, '00000000-0000-7000-8000-0000000004ef')}
        update approval_requests set executed_at = now() where id = '{request_done}';
        update conv_drafts set current_version = 3 where id = '{draft}';
        update conv_drafts set current_version = 2 where id = '{draft_done}';
    """ + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                draft_version, requested_by_kind, expires_at)
            values ('{bare}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    1, 'member', now() + interval '1 day')""",
        "the request does not match the draft") + _fail(
        f"""update approval_decisions set comment = 'later' where id = '{decision}'""",
        "a decision cannot change") + _fail(
        f"""delete from approval_decisions where id = '{decision}'""",
        "a decision cannot be deleted") + f"""
        update approval_requests set status = 'changes_requested' where id = '{request}';
        update approval_requests set status = 'escalated' where id = '{request}';
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, requested_by_kind,
                expires_at, subject_digest)
            values ('{bare}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', now() + interval '1 day', 'text-v1');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{again}', '{_TENANT}', '{bare}', '{_MEMBER}', 'abstain', '');
        insert into kill_switches (id, tenant_id, scope, scope_id)
            values ('{switch}', '{_TENANT}', 'action_type', '{scope}'),
                   ('{switch_2}', '{_TENANT}', 'autonomous', '{scope}');
        do $$
        begin
            begin
                insert into kill_switches (id, tenant_id, scope, scope_id)
                    values ('00000000-0000-7000-8000-0000000004b7', '{_TENANT}',
                            'channel', '{scope}');
                raise exception 'channel-stored';
            exception when check_violation then
                null;
            end;
        end $$;
        select case
            when (select delegated_from from approval_decisions where id = '{decision}')
                is distinct from '{_MEMBER}' then 'lender-not-recorded'
            when (select decided_at from approval_decisions where id = '{decision}')
                < now() - interval '5 minutes' then 'clock-ignored'
            when (select draft_version from approval_decisions where id = '{decision}')
                is distinct from 1 then 'version-not-recorded'
            when (select status from approval_requests where id = '{request}')
                is distinct from 'escalated' then 'status-rejected'
            when (select status from approval_requests where id = '{request_2}')
                is distinct from 'superseded' then 'version-not-superseded'
            when (select draft_version from approval_requests where id = '{request_2}')
                is distinct from 2 then 'request-version'
            when kazsocial_request_permits('{_TENANT}', '{request_2}') is not false
                then 'old-text-permitted'
            when (select status from approval_requests where id = '{request_done}')
                is distinct from 'approved' then 'executed-superseded'
            when kazsocial_request_permits('{_TENANT}', '{request_done}') is not false
                then 'executed-permitted'
            when (select decision from approval_decisions where id = '{again}')
                is distinct from 'abstain' then 'abstain-refused'
            when (select decision from approval_decisions
                  where id = '00000000-0000-7000-8000-0000000004b8')
                is distinct from 'edit_and_approve' then 'edit-refused'
            when (select count(*) from kill_switches
                  where id in ('{switch}', '{switch_2}')) <> 2 then 'scope-refused'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_request_is_approved_only_by_its_decisions(loaded_schema: None) -> None:
    """Status and the count come from the decision rows.

    A direct update to approved or to the count fails. A reject closes the
    request, and so does request_changes. Two distinct members are required
    when the request says so. The author cannot be one of them when the
    policy asks for a second approver. A member who does not hold a required
    role does not count, including when the role is only lent. executed_at is
    set once, only while the request still permits, and it is never cleared.

    required_approvals 0 is a policy auto-approval: the request row records it
    (approved, count 0, the policy, no decision). It still permits only while
    the text is live, and it does not set executed_at.
    """
    assert loaded_schema is None
    role = "00000000-0000-7000-8000-0000000006a0"
    role_lend = "00000000-0000-7000-8000-0000000006a1"
    perm = "00000000-0000-7000-8000-0000000006a2"
    perm_lend = "00000000-0000-7000-8000-0000000006a3"
    grant = "00000000-0000-7000-8000-0000000006a4"
    grant_lend = "00000000-0000-7000-8000-0000000006a5"
    grant_b = "00000000-0000-7000-8000-0000000006bb"
    grant_role = "00000000-0000-7000-8000-0000000006bc"
    user_b = "00000000-0000-7000-8000-0000000006a6"
    member_b = "00000000-0000-7000-8000-0000000006a7"
    draft = "00000000-0000-7000-8000-0000000006a8"
    draft_auto = "00000000-0000-7000-8000-0000000006a9"
    draft_role = "00000000-0000-7000-8000-0000000006aa"
    policy = "00000000-0000-7000-8000-0000000006ab"
    policy_auto = "00000000-0000-7000-8000-0000000006ac"
    policy_off = "00000000-0000-7000-8000-0000000006ad"
    policy_roles = "00000000-0000-7000-8000-0000000006ae"
    policy_second = "00000000-0000-7000-8000-0000000006af"
    request = "00000000-0000-7000-8000-0000000006b0"
    request_exec = "00000000-0000-7000-8000-0000000006b1"
    request_auto = "00000000-0000-7000-8000-0000000006b2"
    request_reject = "00000000-0000-7000-8000-0000000006b3"
    request_changes = "00000000-0000-7000-8000-0000000006b4"
    request_role = "00000000-0000-7000-8000-0000000006b5"
    request_lent = "00000000-0000-7000-8000-0000000006b6"
    request_second = "00000000-0000-7000-8000-0000000006b7"
    request_hold = "00000000-0000-7000-8000-0000000006b8"
    delegation = "00000000-0000-7000-8000-0000000006b9"
    decision = "00000000-0000-7000-8000-0000000006c0"
    decision_b = "00000000-0000-7000-8000-0000000006c1"
    decision_no = "00000000-0000-7000-8000-0000000006c2"
    decision_role = "00000000-0000-7000-8000-0000000006c3"
    decision_lent = "00000000-0000-7000-8000-0000000006c4"
    decision_second = "00000000-0000-7000-8000-0000000006c5"
    decision_hold = "00000000-0000-7000-8000-0000000006c9"
    decision_edit = "00000000-0000-7000-8000-0000000006ca"
    decision_again = "00000000-0000-7000-8000-0000000006cb"
    hand = "00000000-0000-7000-8000-0000000006c6"
    absent = "00000000-0000-7000-8000-0000000006c7"
    stale = "00000000-0000-7000-8000-0000000006c8"
    result = _script(_FIXTURE + _confirmer() + f"""
        update members set status = 'active' where id = '{_MEMBER}';
        insert into users (id, email, email_folded)
            values ('{user_b}', 'bee-tally@repair.test', 'bee-tally@repair.test');
        insert into members (id, tenant_id, user_id, status)
            values ('{member_b}', '{_TENANT}', '{user_b}', 'active');
        insert into roles (id, tenant_id, key, name_en, name_ar)
            values ('{role}', '{_TENANT}', 'reviewer-tally', 'Reviewer', 'مراجع'),
                   ('{role_lend}', '{_TENANT}', 'lender-tally', 'Lender', 'مُقرض');
        insert into role_permissions (id, tenant_id, role_id, permission)
            values ('{perm}', '{_TENANT}', '{role}', 'approval.decide'),
                   ('{perm_lend}', '{_TENANT}', '{role_lend}', 'approval.decide');
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant}', '{_TENANT}', '{_MEMBER}', '{role}'),
                   ('{grant_lend}', '{_TENANT}', '{_MEMBER}', '{role_lend}'),
                   ('{grant_b}', '{_TENANT}', '{member_b}', '{role}');
        insert into conv_drafts (id, tenant_id, account_id, action, created_by)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null),
                   ('{draft_auto}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null),
                   ('{draft_role}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', '{_MEMBER}');
        insert into approval_policies (
                id, tenant_id, action, required_approvals, required_role_ids, second_approver)
            values ('{policy}', '{_TENANT}', 'conversations.reply', 2, '{{}}', false),
                   ('{policy_auto}', '{_TENANT}', 'conversations.reply', 0, '{{}}', false),
                   ('{policy_off}', '{_TENANT}', 'conversations.reply', 0, '{{}}', false),
                   ('{policy_roles}', '{_TENANT}', 'conversations.reply', 1,
                    array['{role_lend}']::uuid[], false),
                   ('{policy_second}', '{_TENANT}', 'conversations.reply', 1, '{{}}', true);
        update approval_policies set active = false where id = '{policy_off}';
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_exec}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day'),
                   ('{request_reject}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_changes}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 2, '{policy}', now() + interval '1 day'),
                   ('{request_hold}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 1, '{policy}', now() + interval '1 day');
    """ + _fail(
        f"update approval_requests set status = 'approved' where id = '{request}'",
        "a request is approved only by its decisions") + _fail(
        f"update approval_requests set approvals_count = 2 where id = '{request}'",
        "approvals are counted from decisions") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id,
                requested_by_kind, status, subject_digest)
            values ('{hand}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', 'approved', 'hand')""",
        "a request is approved only by its decisions") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id,
                requested_by_kind, approvals_count, subject_digest)
            values ('{hand}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', 4, 'hand')""",
        "approvals are counted from decisions") + _fail(
        f"update approval_requests set executed_at = now() where id = '{request}'",
        "an execution is recorded only for an approved request that still permits") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals)
            values ('{absent}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 0)""",
        "a policy auto-approval needs an active policy that requires no person") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id)
            values ('{absent}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 0, '{policy}')""",
        "a policy auto-approval needs an active policy that requires no person") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id)
            values ('{absent}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'member', 0, '{policy_off}')""",
        "a policy auto-approval needs an active policy that requires no person") + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id,
                requested_by_kind, required_approvals, policy_id, subject_digest)
            values ('{absent}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', 0, '{policy_auto}', '')""",
        "a policy auto-approval needs the live text") + f"""
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision}', '{_TENANT}', '{request}', '{_MEMBER}', 'approve', '');
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_again}', '{_TENANT}', '{request}', '{_MEMBER}', 'approve', '')""",
        "an approval is accepted once") + f"""
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_b}', '{_TENANT}', '{request_changes}', '{member_b}',
                    'request_changes', '');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_no}', '{_TENANT}', '{request_reject}', '{_MEMBER}', 'reject', '');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_hold}', '{_TENANT}', '{request_hold}', '{_MEMBER}', 'abstain', '');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_edit}', '{_TENANT}', '{request_exec}', '{_MEMBER}',
                    'edit_and_approve', '');
        do $$
        begin
            if (select status from approval_requests where id = '{request_exec}')
                is distinct from 'approved' then
                raise exception 'edit-not-approved';
            end if;
            if kazsocial_request_permits('{_TENANT}', '{request_exec}') is not true then
                raise exception 'edit-refused';
            end if;
        end $$;
        update approval_requests set claimed_at = now() where id = '{request_exec}';
        {_done_effect(request_exec, '00000000-0000-7000-8000-0000000006ef')}
        update approval_requests set executed_at = now() where id = '{request_exec}';
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{stale}', '{_TENANT}', '{request_reject}', '{member_b}', 'approve', '')""",
        "the request is closed") + _fail(
        f"update approval_requests set required_approvals = 0 where id = '{request}'",
        "the required approvals do not change") + _fail(
        f"update approval_requests set executed_at = timestamp '1999-01-01' "
        f"where id = '{request_exec}'",
        "an execution is recorded once") + _fail(
        f"update approval_requests set executed_at = null where id = '{request_exec}'",
        "an execution is recorded once") + f"""
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request_role}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft_role}',
                    '{draft_role}', 'agent', 1, '{policy_roles}', now() + interval '1 day'),
                   ('{request_lent}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}', '{draft}',
                    'agent', 1, '{policy_roles}', now() + interval '1 day');
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_role}', '{_TENANT}', '{request_role}', '{member_b}',
                    'approve', '')""",
        "the member does not hold a required role") + f"""
        delete from member_roles where id = '{grant_b}';
        insert into delegations (
                id, tenant_id, from_member_id, to_member_id, role_id, starts_at, ends_at)
            values ('{delegation}', '{_TENANT}', '{_MEMBER}', '{member_b}', '{role_lend}',
                    now() - interval '1 day', now() + interval '1 day');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_lent}', '{_TENANT}', '{request_lent}', '{member_b}', 'approve', '');
        insert into member_roles (id, tenant_id, member_id, role_id)
            values ('{grant_role}', '{_TENANT}', '{member_b}', '{role_lend}');
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_role}', '{_TENANT}', '{request_role}', '{member_b}', 'approve', '');
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id, expires_at)
            values ('{request_second}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft_role}',
                    '{draft_role}', 'agent', 1, '{policy_second}', now() + interval '1 day');
    """ + _fail(
        f"""insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_second}', '{_TENANT}', '{request_second}', '{_MEMBER}',
                    'approve', '')""",
        "the member may not approve their own request") + f"""
        insert into approval_decisions (
                id, tenant_id, request_id, decided_by, decision, channel)
            values ('{decision_second}', '{_TENANT}', '{request_second}', '{member_b}',
                    'approve', '');
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id)
            values ('{request_auto}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft_auto}',
                    '{draft_auto}', 'agent', 0, '{policy_auto}');
        do $$
        begin
            if (select status from approval_requests where id = '{request_auto}')
                is distinct from 'approved' then
                raise exception 'auto-not-approved';
            end if;
            if (select approvals_count from approval_requests where id = '{request_auto}')
                is distinct from 0 then
                raise exception 'auto-count';
            end if;
            if (select decided_at from approval_requests where id = '{request_auto}')
                is null then
                raise exception 'auto-not-recorded';
            end if;
            if (select executed_at from approval_requests where id = '{request_auto}')
                is not null then
                raise exception 'auto-executed';
            end if;
            if (select count(*) from approval_decisions where request_id = '{request_auto}')
                <> 0 then
                raise exception 'auto-decision';
            end if;
            -- No person gave this approval, so it counts only while the
            -- organisation says none (governor 0020). Unset does not permit.
            if kazsocial_request_permits('{_TENANT}', '{request_auto}') is not false then
                raise exception 'auto-permitted-unset';
            end if;
            insert into tenant_settings (id, tenant_id, key, value)
                values (gen_random_uuid(), '{_TENANT}', 'governor.public_approval', '"none"');
            if kazsocial_request_permits('{_TENANT}', '{request_auto}') is not true then
                raise exception 'auto-refused';
            end if;
            delete from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'governor.public_approval';
        end $$;
        update conv_drafts set current_version = 2 where id = '{draft_auto}';
        select case
            when (select status from approval_requests where id = '{request}')
                is distinct from 'pending' then 'one-of-two'
            when (select approvals_count from approval_requests where id = '{request}')
                is distinct from 1 then 'count-not-one'
            when (select status from approval_requests where id = '{request_changes}')
                is distinct from 'changes_requested' then 'changes-open'
            when (select status from approval_requests where id = '{request_reject}')
                is distinct from 'rejected' then 'reject-open'
            when (select status from approval_requests where id = '{request_hold}')
                is distinct from 'pending' then 'abstain-approved'
            when (select approvals_count from approval_requests where id = '{request_hold}')
                is distinct from 0 then 'abstain-counted'
            when (select status from approval_requests where id = '{request_role}')
                is distinct from 'approved' then 'role-not-held'
            when (select delegated_from from approval_decisions where id = '{decision_lent}')
                is distinct from '{_MEMBER}' then 'lender-not-the-role'
            when (select status from approval_requests where id = '{request_lent}')
                is distinct from 'approved' then 'lent-role-refused'
            when (select status from approval_requests where id = '{request_second}')
                is distinct from 'approved' then 'second-approver'
            when (select status from approval_requests where id = '{request_auto}')
                is distinct from 'superseded' then 'auto-stayed-approved'
            when (select approvals_count from approval_requests where id = '{request_auto}')
                is distinct from 0 then 'auto-counted-a-person'
            when (select executed_at from approval_requests where id = '{request_auto}')
                is not null then 'auto-executed-itself'
            when kazsocial_request_permits('{_TENANT}', '{request_auto}') is not false
                then 'stale-auto-permitted'
            when (select status from approval_requests where id = '{request_exec}')
                is distinct from 'approved' then 'executed-lost-approval'
            when (select executed_at from approval_requests where id = '{request_exec}')
                is null then 'execution-not-kept'
            when kazsocial_request_permits('{_TENANT}', '{request_exec}') is not false
                then 'executed-still-permits'
            else 'ok' end;
    """)
    assert result == "ok"


def test_applying_a_profile_records_its_set_and_a_missing_module_writes_nothing(
    loaded_schema: None,
) -> None:
    """A valid profile writes its rows. A missing module never reaches the writer."""
    assert loaded_schema is None
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile, ProfileRefused
    from kazsocial.modules.profiles.services.profiles import apply_profile

    modules = find_modules()
    registries = registries_at_start(modules)
    written: list[str] = []
    missing = Profile(
        "profiles.missing", Bilingual("Missing", "ناقص"), "1", modules=("networks.missing",))
    with pytest.raises(ProfileRefused) as caught:
        apply_profile(
            missing, {}, modules, registries, _TENANT, written.append)
    assert written == []
    assert caught.value.problem.code == "missing_module"
    trial = Profile("profiles.trial", Bilingual("Trial", "تجربة"), "1", modules=("i18n",))
    apply_profile(trial, {}, modules, registries, _TENANT, written.append)
    result = _script(_FIXTURE + written[0] + f"""
        select case
            when (select profile_id from profile_installs where tenant_id = '{_TENANT}')
                is distinct from 'profiles.trial' then 'profile'
            when (select profile_version from profile_installs where tenant_id = '{_TENANT}')
                is distinct from '1' then 'version'
            when (select count(*) from profile_modules where tenant_id = '{_TENANT}')
                is distinct from 1 then 'module-count'
            when (select module_id from profile_modules where tenant_id = '{_TENANT}')
                is distinct from 'i18n' then 'module'
            when (select enabled from profile_modules where tenant_id = '{_TENANT}')
                is not true then 'module-off'
            else 'ok' end;
    """)
    assert result == "ok"


def test_each_profile_applies_as_its_declared_set(loaded_schema: None) -> None:
    """Each shipped profile, on its own organisation, matches the set the test lists.

    The ids are listed in ``test_the_four_profiles_match_their_declared_sets``.
    Stored rows are the choices. Floors are not rows: ``kazsocial_option_enabled``
    is true for them. Instagram, WhatsApp and Messenger are not written.
    """
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, examine, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    tenants = {
        "profiles.personal": _TENANT,
        "profiles.company": "00000000-0000-7000-8000-0000000000a1",
        "profiles.corporate": "00000000-0000-7000-8000-0000000000a2",
        "profiles.government": "00000000-0000-7000-8000-0000000000a3",
    }
    extra = ""
    statements: list[str] = []
    expected: list[tuple[str, object]] = []
    for profile_id, tenant in tenants.items():
        if tenant != _TENANT:
            extra += (
                f"insert into tenants (id, slug, name_en, name_ar) "
                f"values ('{tenant}', '{profile_id.split('.')[-1]}', 'Org', 'جهة');\n"
            )
        found, resolved = examine(loaded[profile_id], loaded, modules, registries)
        assert found == ()
        assert resolved is not None
        supplied = (
            {"privacy.residency.region": "SA"} if profile_id == "profiles.government" else None)
        apply_profile(
            loaded[profile_id], loaded, modules, registries, tenant, statements.append,
            supplied=supplied)
        expected.append((tenant, resolved))
    checks = []
    for tenant, resolved in expected:
        modules_sql = ",".join(resolved.modules)
        options_sql = ",".join(resolved.stored_options)
        checks.append(
            f"when (select string_agg(module_id, ',' order by module_id) "
            f"from profile_modules where tenant_id = '{tenant}' and enabled) "
            f"is distinct from '{modules_sql}' then 'modules-{tenant[-2:]}'"
        )
        checks.append(
            f"when (select string_agg(option_id, ',' order by option_id) "
            f"from profile_options where tenant_id = '{tenant}' and enabled) "
            f"is distinct from '{options_sql}' then 'options-{tenant[-2:]}'"
        )
        checks.append(
            f"when kazsocial_option_enabled('{tenant}', 'x.floor.engaged_first') is not true "
            f"then 'floor-{tenant[-2:]}'"
        )
        checks.append(
            f"when exists (select 1 from profile_options as chosen "
            f"join profile_locks as locked on locked.entry_id = chosen.option_id "
            f"and locked.kind = 'floor' where chosen.tenant_id = '{tenant}') "
            f"then 'floor-row-{tenant[-2:]}'"
        )
        checks.append(
            f"when (select profile_id || ':' || profile_version from profile_installs "
            f"where tenant_id = '{tenant}') "
            f"is distinct from '{resolved.id}:{resolved.version}' then 'install-{tenant[-2:]}'"
        )
    result = _script(_FIXTURE + extra + "\n".join(statements) + """
        select case
            """ + "\n            ".join(checks) + f"""
            when exists (
                select 1 from profile_modules
                where module_id in ('networks.instagram', 'networks.whatsapp', 'networks.messenger')
            ) then 'messaging-on'
            when exists (
                select 1 from profile_options
                where option_id in (
                    'model.provider.openai', 'x.workflow.lists.members',
                    'x.workflow.spaces.get', 'x.workflow.draft.from_link')
                  and enabled
            ) then 'held-on'
            when (select value from tenant_settings
                  where tenant_id = '{_TENANT}' and key = 'conversations.private_text.max_days')
                is distinct from '30'::jsonb then 'days'
            when (select value from tenant_settings
                  where tenant_id = '00000000-0000-7000-8000-0000000000a3'
                    and key = 'privacy.residency.region')
                is distinct from '"SA"'::jsonb then 'region'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_floor_a_held_option_and_a_bound_hold_after_install(loaded_schema: None) -> None:
    """A profile's rules still hold after it has been applied.

    A floor is not a row the organisation can switch off or delete. A held
    option cannot be turned on. A module stays on while another enabled
    module requires it. A setting cannot be stored beyond its floor.
    """
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    written: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, _TENANT, written.append)
    floor = "x.floor.engaged_first"
    held = "x.workflow.lists.members"
    result = _script(_FIXTURE + written[0] + _fail(
        f"update tenant_settings set value = to_jsonb(400) "
        f"where tenant_id = '{_TENANT}' and key = 'conversations.private_text.max_days'",
        "the setting is beyond its floor") + _fail(
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', '{floor}', false)",
        "a floor is not a choice") + _fail(
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', '{held}', true)",
        "this option stays off until its platform answers") + _fail(
        f"update profile_modules set enabled = false "
        f"where tenant_id = '{_TENANT}' and module_id = 'storage'",
        "a module cannot be turned off while another module requires it") + f"""
        update profile_options set enabled = false
            where tenant_id = '{_TENANT}' and option_id = '{floor}';
        delete from profile_options
            where tenant_id = '{_TENANT}' and option_id = '{floor}';
        select case
            when exists (
                select 1 from profile_options where tenant_id = '{_TENANT}' and option_id = '{floor}'
            ) then 'floor-row'
            when kazsocial_option_enabled('{_TENANT}', '{floor}') is not true then 'floor-off'
            when exists (
                select 1 from profile_locks where entry_id = '{held}' and kind = 'held'
            ) is not true then 'held-missing'
            else 'ok' end;
    """)
    assert result == "ok"


def test_applying_again_keeps_the_organisations_choices(loaded_schema: None) -> None:
    """A second apply is refused. The choice made after install stays."""
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    written: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, _TENANT, written.append)
    reset: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, _TENANT, reset.append,
        reset=True)
    choice = (
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', 'model.provider.openai', true);"
    )
    refused = (
        "a profile is already applied. A second profile is refused. "
        "Apply one profile with reset true to replace every module and option choice. "
        "ملف تعريف مطبّق مسبقا. يُرفض ملف ثان. طبّق ملفا واحدا مع reset لاستبدال كل خيار."
    )
    result = _script(_FIXTURE + written[0] + choice + _fail(
        written[0], refused) + reset[0] + f"""
        select case
            when (select previous_profile_id from profile_resets
                  where tenant_id = '{_TENANT}')
                is distinct from 'profiles.personal' then 'reset-profile'
            when (select previous_version from profile_resets
                  where tenant_id = '{_TENANT}')
                is distinct from '1' then 'reset-version'
            when (select choices::text from profile_resets
                  where tenant_id = '{_TENANT}')
                not like '%model.provider.openai%' then 'reset-forgot'
            when exists (
                select 1 from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'model.provider.openai'
            ) then 'choice-kept'
            else 'ok' end;
    """)
    assert result == "ok"


def test_truncating_a_rule_table_does_not_open_the_rules(loaded_schema: None) -> None:
    """TRUNCATE skips row triggers. It is refused, and a mismatched digest still refuses the write."""
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import install_rules

    installed = find_modules()
    restore = install_rules(registries_at_start(installed), installed)
    changed = "the rules are changed only by installing them. لا تغير القواعد إلا بتثبيتها."
    mismatch = "the rules do not match what was installed. القواعد لا تطابق ما ثبت."
    missing = "the rules are not installed. القواعد غير مثبتة."
    held = "x.workflow.lists.members"
    floor = "x.floor.engaged_first"
    draft = "00000000-0000-7000-8000-0000000008b0"
    policy = "00000000-0000-7000-8000-0000000008b1"
    request = "00000000-0000-7000-8000-0000000008b2"
    setting = "00000000-0000-7000-8000-0000000008b3"
    tables = (
        "profile_locks", "profile_module_requires", "profile_module_catalog", "setting_bounds",
        "public_actions", "profile_rule_installs", "conv_private_kinds",
        "profile_modules", "profile_options", "profile_installs",
    )
    refused = "".join(_fail(f"truncate {table}", changed) for table in tables)
    held_sql = (
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', '{held}', true)"
    )
    days_sql = (
        f"insert into tenant_settings (id, tenant_id, key, value) "
        f"values (gen_random_uuid(), '{_TENANT}', 'conversations.private_text.max_days', "
        f"to_jsonb(400))"
    )
    floor_sql = f"select kazsocial_option_enabled('{_TENANT}', '{floor}')"
    private_sql = _private_row("00000000-0000-7000-8000-0000000008b4")
    approval_sql = f"""
        insert into approval_requests (
            id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
            requested_by_kind, required_approvals, policy_id)
        values ('{request}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}',
                '{draft}', 'agent', 0, '{policy}')
    """

    def opened(table: str) -> str:
        return (
            "set local session_replication_role = replica;\n"
            f"truncate {table};\n"
            "set local session_replication_role = origin;\n"
        )

    result = _script(_FIXTURE + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{setting}', '{_TENANT}', 'governor.public_approval', '"required"');
        insert into conv_drafts (id, tenant_id, account_id, action, created_by)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null);
        insert into approval_policies (id, tenant_id, action, required_approvals)
            values ('{policy}', '{_TENANT}', 'conversations.reply', 0);
    """ + refused + _fail(
        f"insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        f"visibility, occurred_at, received_at) values ("
        f"'00000000-0000-7000-8000-0000000008b5', '{_TENANT}', '{_ACCOUNT}', 'x.network', "
        f"'conversations.private_message', 'kind-stays', 'public', now(), now())",
        "a private kind requires private visibility") + opened("profile_locks") + _fail(
        held_sql, mismatch) + _fail(days_sql, mismatch) + _fail(
        floor_sql, mismatch) + _fail(approval_sql, mismatch) + _fail(
        private_sql, mismatch) + restore + opened("setting_bounds") + _fail(
        days_sql, mismatch) + restore + opened("public_actions") + _fail(
        approval_sql, mismatch) + restore + opened("profile_rule_installs") + _fail(
        held_sql, missing) + "select 'ok';")
    assert result == "ok"


def test_the_rules_fail_closed_when_they_are_missing_or_changed(loaded_schema: None) -> None:
    """A guard refuses when the rules were not installed, or were changed aside.

    Empty tables, a deleted lock, a partial replace and a stale module list
    each refuse. The ordinary path still holds.
    """
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    written: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, _TENANT, written.append,
        supplied=None)
    stale = written[0].replace("0.1.0", "9.9.9")
    missing = "the rules are not installed. القواعد غير مثبتة."
    changed = "the rules are changed only by installing them. لا تغير القواعد إلا بتثبيتها."
    other = "the rules were installed for other modules. ثبتت القواعد لوحدات أخرى."
    floor = "x.floor.engaged_first"
    held = "x.workflow.lists.members"
    result = _script(_FIXTURE + written[0] + _fail(
        f"delete from profile_locks where entry_id = '{floor}'",
        changed) + f"""
        do $$
        begin
            if (select count(*) from profile_rule_installs) <> 1 then
                raise exception 'install-count';
            end if;
            if (select installed_at from profile_rule_installs) is null then
                raise exception 'install-time';
            end if;
            if (select digest from profile_rule_installs) is distinct from kazsocial_rules_digest() then
                raise exception 'digest';
            end if;
            if not (select modules from profile_rule_installs)
                @> '[{{"id":"storage","version":"0.1.0"}}]'::jsonb then
                raise exception 'modules';
            end if;
            if kazsocial_option_enabled('{_TENANT}', '{floor}') is not true then
                raise exception 'floor-off';
            end if;
            if kazsocial_action_is_public('conversations.reply') is not true then
                raise exception 'reply-private';
            end if;
            if kazsocial_action_is_public('governor.role_grant') is not false then
                raise exception 'grant-public';
            end if;
        end $$;
    """ + _fail(
        f"update tenant_settings set value = to_jsonb(400) "
        f"where tenant_id = '{_TENANT}' and key = 'conversations.private_text.max_days'",
        "the setting is beyond its floor") + _fail(
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', '{held}', true)",
        "this option stays off until its platform answers") + _fail(
        f"delete from profile_locks where entry_id = '{floor}'",
        changed) + _fail(
        "delete from setting_bounds",
        changed) + _fail(
        "insert into profile_locks (id, entry_id, module_id, kind) "
        "values (gen_random_uuid(), 'x.floor.extra', 'networks.x', 'floor')",
        changed) + _fail(
        "delete from public_actions where action_id = 'conversations.reply'",
        changed) + _fail(stale, other) + f"""
        do $$
        begin
            if (select profile_id from profile_installs where tenant_id = '{_TENANT}')
                is distinct from 'profiles.personal' then
                raise exception 'stale-wrote';
            end if;
            if (select count(*) from profile_resets where tenant_id = '{_TENANT}') <> 0 then
                raise exception 'stale-reset';
            end if;
            if not exists (select 1 from profile_locks where entry_id = '{floor}') then
                raise exception 'lock-gone';
            end if;
        end $$;
    """ + """
        set local session_replication_role = replica;
        delete from profile_rule_installs;
        delete from profile_locks;
        delete from profile_module_requires;
        delete from setting_bounds;
        delete from public_actions;
        set local session_replication_role = origin;
    """ + _fail(
        f"insert into profile_options (id, tenant_id, option_id, enabled) "
        f"values (gen_random_uuid(), '{_TENANT}', '{held}', true)",
        missing) + _fail(
        f"insert into tenant_settings (id, tenant_id, key, value) "
        f"values (gen_random_uuid(), '{_TENANT}', 'conversations.private_text.max_days', "
        f"to_jsonb(400))",
        missing) + _fail(
        f"select kazsocial_option_enabled('{_TENANT}', '{floor}')",
        missing) + _fail(
        "select kazsocial_action_is_public('conversations.reply')",
        missing) + _fail(
        _private_row("00000000-0000-7000-8000-0000000008a0"),
        missing))
    assert result == "ok"


def test_sql_visibility_is_public_private_or_unknown(loaded_schema: None) -> None:
    """A missing action is unknown. It is not the same answer as a private action."""
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    written: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, _TENANT, written.append,
        supplied=None)
    result = _script(_FIXTURE + written[0] + """
        do $$
        begin
            if kazsocial_action_visibility('conversations.reply') is distinct from 'public' then
                raise exception 'reply-visibility';
            end if;
            if kazsocial_action_is_public('conversations.reply') is not true then
                raise exception 'reply-public';
            end if;
            if kazsocial_action_visibility('conversations.send_private') is distinct from 'private' then
                raise exception 'private-visibility';
            end if;
            if kazsocial_action_is_public('conversations.send_private') is not false then
                raise exception 'private-public';
            end if;
            if kazsocial_action_visibility('governor.role_grant') is distinct from 'unknown' then
                raise exception 'unknown-visibility';
            end if;
            if kazsocial_action_is_public('governor.role_grant') is not false then
                raise exception 'unknown-public';
            end if;
        end $$;
        select 'ok';
    """)
    assert result == "ok"


def test_an_email_is_checked_in_sql_by_its_type(loaded_schema: None) -> None:
    """Email accepts a hyphen and @. A token does not. A boolean rejects text."""
    assert loaded_schema is None
    email = "00000000-0000-7000-8000-0000000000e1"
    flag = "00000000-0000-7000-8000-0000000000e2"
    bound = "00000000-0000-7000-8000-0000000000e3"
    result = _script(_FIXTURE + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{email}', '{_TENANT}', 'tenancy.contact.email',
                    '"user-name@example.com"');
    """ + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{email}', '{_TENANT}', 'tenancy.contact.email', '"not an email"')""",
        "the setting is beyond its floor") + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{email}', '{_TENANT}', 'governor.public_approval', '"a@b.co"')""",
        "the setting is beyond its floor") + f"""
        set local session_replication_role = replica;
        insert into setting_bounds (id, key, value_type)
            values ('{bound}', 'sample.flag', 'boolean');
        update profile_rule_installs set digest = kazsocial_rules_digest();
        set local session_replication_role = origin;
    """ + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{flag}', '{_TENANT}', 'sample.flag', '"true"')""",
        "the setting is beyond its floor") + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{flag}', '{_TENANT}', 'sample.flag', 'true');
        select case
            when (select value #>> '{{}}' from tenant_settings
                  where id = '{email}') is distinct from 'user-name@example.com'
                then 'email'
            when (select value_type from setting_bounds where key = 'tenancy.contact.email')
                is distinct from 'email' then 'email-type'
            when (select value_type from setting_bounds where key = 'governor.public_approval')
                is distinct from 'token' then 'token-type'
            when (select value_type from setting_bounds
                  where key = 'conversations.private_text.max_days')
                is distinct from 'integer' then 'integer-type'
            when (select value from tenant_settings where id = '{flag}') is distinct from 'true'::jsonb
                then 'flag'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_token_choice_and_an_unbounded_integer_are_checked_in_sql(loaded_schema: None) -> None:
    """SQL refuses a token outside the declared choices, and a non-number.

    ``sometimes`` fits the token pattern and is not a public-approval choice.
    An integer setting with no numeric floor still has to be a number.
    """
    assert loaded_schema is None
    choice = "00000000-0000-7000-8000-0000000000f1"
    whole = "00000000-0000-7000-8000-0000000000f2"
    bound = "00000000-0000-7000-8000-0000000000f3"
    result = _script(_FIXTURE + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{choice}', '{_TENANT}', 'governor.public_approval', '"sometimes"')""",
        "the setting is beyond its floor",
    ) + f"""
        set local session_replication_role = replica;
        insert into setting_bounds (id, key, value_type)
            values ('{bound}', 'sample.unbounded', 'integer');
        update profile_rule_installs set digest = kazsocial_rules_digest();
        set local session_replication_role = origin;
    """ + _fail(
        f"""insert into tenant_settings (id, tenant_id, key, value)
            values ('{whole}', '{_TENANT}', 'sample.unbounded', '"12"')""",
        "the setting is beyond its floor",
    ) + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{choice}', '{_TENANT}', 'governor.public_approval', '"required"');
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{whole}', '{_TENANT}', 'sample.unbounded', '12');
        select case
            when (select choices from setting_bounds where key = 'governor.public_approval')
                is distinct from array['none','required'] then 'choices-missing'
            when (select value #>> '{{}}' from tenant_settings where id = '{choice}')
                is distinct from 'required' then 'choice'
            when (select value from tenant_settings where id = '{whole}')
                is distinct from '12'::jsonb then 'integer'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_public_action_is_not_auto_approved_when_approval_is_required(
    loaded_schema: None,
) -> None:
    """While public approval is required, a policy that needs nobody is refused for a public action.

    A private action can still auto-approve. The public ids come from the registries.
    """
    assert loaded_schema is None
    draft = "00000000-0000-7000-8000-0000000007a0"
    policy_public = "00000000-0000-7000-8000-0000000007a1"
    policy_private = "00000000-0000-7000-8000-0000000007a2"
    request_public = "00000000-0000-7000-8000-0000000007a3"
    request_private = "00000000-0000-7000-8000-0000000007a4"
    setting = "00000000-0000-7000-8000-0000000007a5"
    result = _script(_FIXTURE + f"""
        insert into tenant_settings (id, tenant_id, key, value)
            values ('{setting}', '{_TENANT}', 'governor.public_approval', '"required"');
        insert into conv_drafts (id, tenant_id, account_id, action, created_by)
            values ('{draft}', '{_TENANT}', '{_ACCOUNT}', 'conversations.reply', null);
        insert into approval_policies (id, tenant_id, action, required_approvals)
            values ('{policy_public}', '{_TENANT}', 'conversations.reply', 0),
                   ('{policy_private}', '{_TENANT}', 'governor.role_grant', 0);
    """ + _fail(
        f"""insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id, draft_id,
                requested_by_kind, required_approvals, policy_id)
            values ('{request_public}', '{_TENANT}', '{_WORKSPACE}', 'draft', '{draft}',
                    '{draft}', 'agent', 0, '{policy_public}')""",
        "a public action needs a person to approve it") + f"""
        insert into approval_requests (
                id, tenant_id, workspace_id, subject_type, subject_id,
                requested_by_kind, required_approvals, policy_id, subject_digest)
            values ('{request_private}', '{_TENANT}', '{_WORKSPACE}', 'action', '{draft}',
                    'agent', 0, '{policy_private}', 'kept');
        select case
            when (select status from approval_requests where id = '{request_private}')
                is distinct from 'approved' then 'private-not-approved'
            when exists (select 1 from approval_requests where id = '{request_public}')
                then 'public-stored'
            else 'ok' end;
    """)
    assert result == "ok"


def test_a_reply_window_or_an_approved_template_allows_a_private_send(loaded_schema: None) -> None:
    """A closed window refuses a free-form send. An approved template allows one.

    Each messaging network keeps its own account row. A private kind of that
    network cannot be stored as public. Lifting a suspension does not restore text.
    """
    assert loaded_schema is None
    instagram = "00000000-0000-7000-8000-0000000002d0"
    whatsapp = "00000000-0000-7000-8000-0000000002d1"
    messenger = "00000000-0000-7000-8000-0000000002d2"
    template = "00000000-0000-7000-8000-0000000002d3"
    deletion = "00000000-0000-7000-8000-0000000002d4"
    result = _script(_FIXTURE + f"""
        do $$
        declare
            closed boolean := kazsocial_private_send_allowed(
                now() - interval '1 minute', 'pending', now(), 'timed');
            absent boolean := kazsocial_private_send_allowed(null, null, now(), 'timed');
            unknown boolean := kazsocial_private_send_allowed(null, null, now());
            rejected boolean := kazsocial_private_send_allowed(null, 'rejected', now(), 'timed');
        begin
            if closed is not true then null; else raise exception 'closed-not-refused'; end if;
            if closed is false then null; else raise exception 'closed-not-false'; end if;
            if absent is not true then null; else raise exception 'absent-not-refused'; end if;
            if absent is false then null; else raise exception 'absent-not-false'; end if;
            if unknown is not true then null; else raise exception 'unknown-not-refused'; end if;
            if unknown is false then null; else raise exception 'unknown-not-false'; end if;
            if rejected is not true then null; else raise exception 'rejected-not-refused'; end if;
            if rejected is false then null; else raise exception 'rejected-not-false'; end if;
            if kazsocial_private_send_allowed(
                now() + interval '1 minute', 'pending', now(), 'timed') is not true then
                raise exception 'an open window refused a free-form send';
            end if;
            if kazsocial_private_send_allowed(null, null, now(), 'none') is not true then
                raise exception 'a network with no window was refused';
            end if;
            if kazsocial_private_send_allowed(null, 'approved', now(), 'timed') is not true then
                raise exception 'an approved template was refused';
            end if;
        end $$;
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id, handle,
                                   connected_at)
            values ('{instagram}', '{_TENANT}', '{_WORKSPACE}', 'instagram.network', 'ig-1',
                    'ig', now()),
                   ('{whatsapp}', '{_TENANT}', '{_WORKSPACE}', 'whatsapp.network', 'wa-1',
                    'wa', now()),
                   ('{messenger}', '{_TENANT}', '{_WORKSPACE}', 'messenger.network', 'me-1',
                    'me', now());
        insert into instagram_account_details (id, tenant_id, network, page_id)
            values ('{instagram}', '{_TENANT}', 'instagram.network', 'page-1');
        insert into whatsapp_account_details (id, tenant_id, network, messaging_account_id)
            values ('{whatsapp}', '{_TENANT}', 'whatsapp.network', 'messaging-1');
        insert into messenger_account_details (id, tenant_id, network)
            values ('{messenger}', '{_TENANT}', 'messenger.network');
        insert into conv_message_templates (id, tenant_id, account_id, network, external_id,
                                            name, language, status, approved_at)
            values ('{template}', '{_TENANT}', '{whatsapp}', 'whatsapp.network', 'tpl-1',
                    'hello', 'en', 'approved', now());
        update conv_accounts set reply_window = 'none' where id = '{_ACCOUNT}';
        update conv_accounts set reply_window = 'timed' where id = '{whatsapp}';
    """ + _fail(
        f"""insert into conv_message_templates (
                id, tenant_id, account_id, network, external_id, name, language, status)
            values ('00000000-0000-7000-8000-0000000002d7', '{_TENANT}', '{_ACCOUNT}',
                    'whatsapp.network', 'tpl-x', 'hello', 'en', 'pending')""",
        "insert or update on table \"conv_message_templates\" violates foreign key "
        "constraint \"conv_message_templates_account_network\"") + """
        do $$
        begin
            begin
                insert into conv_message_templates (
                    id, tenant_id, account_id, network, external_id, name, language, status)
                    values ('00000000-0000-7000-8000-0000000002d5',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-0000000002d1',
                            'whatsapp.network', 'tpl-bare', 'hello', 'en', 'approved');
                raise exception 'approved without a time';
            exception when check_violation then
                null;
            end;
            if (select page_id from instagram_account_details
                where id = '00000000-0000-7000-8000-0000000002d0') <> 'page-1' then
                raise exception 'instagram page was not stored';
            end if;
            if (select messaging_account_id from whatsapp_account_details
                where id = '00000000-0000-7000-8000-0000000002d1') <> 'messaging-1' then
                raise exception 'whatsapp account was not stored';
            end if;
            if (select count(*) from messenger_account_details) <> 1 then
                raise exception 'messenger account was not stored';
            end if;
            if (select count(*) from conv_private_kinds
                where kind in ('instagram.private_message', 'whatsapp.message', 'whatsapp.call',
                               'messenger.message')) <> 4 then
                raise exception 'a private kind was not registered';
            end if;
            if kazsocial_template_send_allowed(
                '00000000-0000-7000-8000-000000000010',
                '00000000-0000-7000-8000-0000000002d1',
                '00000000-0000-7000-8000-0000000002d3') is not true then
                raise exception 'own-template-refused';
            end if;
            if kazsocial_template_send_allowed(
                '00000000-0000-7000-8000-000000000010',
                '00000000-0000-7000-8000-0000000002d0',
                '00000000-0000-7000-8000-0000000002d3') is not false then
                raise exception 'other-account-template';
            end if;
            if (select reply_window from conv_accounts
                where id = '00000000-0000-7000-8000-000000000012') <> 'none' then
                raise exception 'x-window-not-none';
            end if;
            if (select reply_window from conv_accounts
                where id = '00000000-0000-7000-8000-0000000002d1') <> 'timed' then
                raise exception 'wa-window-not-timed';
            end if;
        end $$;
    """ + _fail(
        f"""insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id,
                    visibility, occurred_at, received_at, text)
            values ('00000000-0000-7000-8000-0000000002d6', '{_TENANT}', '{instagram}',
                    'instagram.network', 'instagram.private_message', 'dm-1', 'public',
                    now(), now(), 'hello');""",
        "a private kind requires private visibility") + f"""
        insert into conv_network_deletions (id, tenant_id, account_id, external_id, subject,
                                            kind, network_at)
            values ('{deletion}', '{_TENANT}', '{instagram}', 'ig-user', 'person', 'suspended',
                    now() - interval '1 hour');
        update conv_network_deletions
            set lifted_at = now() - interval '30 minutes' where id = '{deletion}';
        select case
            when (select lifted_at from conv_network_deletions where id = '{deletion}') is null
                then 'lift-lost'
            when (select count(*) from conv_message_templates where id = '{template}') <> 1
                then 'template-lost'
            else 'ok' end;
    """)
    assert result == "ok"


def test_adding_bluesky_keeps_the_company_choices_byte_for_byte(loaded_schema: None) -> None:
    """Company stays byte for byte. Each refusal writes nothing. A second add is a no-op.

    The direct SQL calls are the negative controls. Removing Bluesky turns its
    options off, keeps the rows, and leaves the floors answering.
    """
    assert loaded_schema is None
    import sys

    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_builtin, find_plugins
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile, ProfileRefused
    from kazsocial.modules.profiles.services.profiles import (
        _installed_json, _sql_list, add_module, apply_profile, examine,
        install_rules, load_registered, remove_module,
    )

    root = Path(__file__).resolve().parents[1] / "examples" / "bluesky"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    class _Entry:
        name = "bluesky.network"
        value = "kazsocial_bluesky_network"

    extra = find_plugins((_Entry(),))
    builtin = find_builtin()
    seen = {module.id for module in builtin}
    modules = tuple(sorted(
        (*builtin, *(item for item in extra if item.id not in seen)), key=lambda item: item.id))
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    rules = install_rules(registries, modules)
    present = _installed_json(modules)
    company_sql: list[str] = []
    apply_profile(
        loaded["profiles.company"], loaded, modules, registries, _TENANT, company_sql.append)
    found, resolved = examine(loaded["profiles.company"], loaded, modules, registries)
    assert found == () and resolved is not None

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        assert sql == f"select kazsocial_tenant_settings_json('{_TENANT}'::uuid)::text"
        return json.dumps([{"key": key, "value": value} for key, value in resolved.settings])

    added: list[str] = []
    add_module(
        "bluesky.network", loaded, modules, registries, _TENANT, added.append,
        query=query,
    )
    changed: list[str] = []
    with pytest.raises(ProfileRefused) as caught:
        add_module(
            "governor", {}, modules, registries, _TENANT, changed.append,
            query=query,
            settings={
                "governor.public_approval": "none",
                "governor.circuit.default": "open",
            },
        )
    assert changed == []
    assert caught.value.problem.code == "setting_changed"
    other = "00000000-0000-7000-8000-0000000000c8"
    trial_sql: list[str] = []
    apply_profile(
        Profile("profiles.trial", Bilingual("Trial", "تجربة"), "1", modules=("i18n",)),
        {}, modules, registries, other, trial_sql.append)
    removed: list[str] = []
    remove_module("bluesky.network", modules, registries, _TENANT, removed.append)
    blocked: list[str] = []
    remove_module("storage", modules, registries, _TENANT, blocked.append)

    def invoke(
        module: str, module_ids: tuple[str, ...], options: tuple[str, ...],
        off: tuple[str, ...] = (), settings: str = "'{}'::jsonb",
        inputs: tuple[str, ...] = (), tenant: str = _TENANT,
    ) -> str:
        return (
            f"select kazsocial_add_module('{tenant}', '{module}', {_sql_list(module_ids)}, "
            f"{_sql_list(options)}, {_sql_list(off)}, {settings}, {_sql_list(inputs)}, {present})"
        )

    def choices(tenant: str) -> str:
        return f"""
            select 'module' as kind, id::text as id, module_id as name,
                   (enabled::text || ':' || kept_floors::text) as state,
                   created_at::text as created_at, updated_at::text as updated_at
            from profile_modules where tenant_id = '{tenant}'
            union all
            select 'option', id::text, option_id, enabled::text,
                   created_at::text, updated_at::text
            from profile_options where tenant_id = '{tenant}'
            union all
            select 'setting', id::text, key, value::text,
                   created_at::text, updated_at::text
            from tenant_settings where tenant_id = '{tenant}'
            union all
            select 'install', id::text, profile_id, profile_version,
                   applied_at::text, updated_at::text
            from profile_installs where tenant_id = '{tenant}'
        """

    def unchanged(table: str, tenant: str) -> str:
        return f"""
            do $$
            declare bad text;
            begin
                select old.kind || ' ' || old.name into bad
                from {table} as old
                left join ({choices(tenant)}) as now
                  on now.kind = old.kind and now.id = old.id
                where now.id is null
                   or now.name is distinct from old.name
                   or now.state is distinct from old.state
                   or now.created_at is distinct from old.created_at
                   or now.updated_at is distinct from old.updated_at
                limit 1;
                if bad is not null then
                    raise exception 'choice changed: %', bad;
                end if;
            end $$;
        """

    def identical(table: str, tenant: str) -> str:
        return f"""
            do $$
            declare bad text;
            begin
                if (select count(*) from {table}) is distinct from (
                    select count(*) from ({choices(tenant)}) as rows
                ) then
                    raise exception 'choice count changed';
                end if;
                select coalesce(old.kind, now.kind) || ' ' || coalesce(old.name, now.name)
                    into bad
                from {table} as old
                full join ({choices(tenant)}) as now
                  on now.kind = old.kind and now.id = old.id
                where now.id is null or old.id is null
                   or now.name is distinct from old.name
                   or now.state is distinct from old.state
                   or now.created_at is distinct from old.created_at
                   or now.updated_at is distinct from old.updated_at
                limit 1;
                if bad is not null then
                    raise exception 'choice changed: %', bad;
                end if;
            end $$;
        """

    direct = invoke(
        "bluesky.network",
        ("bluesky.network", "governor"),
        ("bluesky.network", "bluesky.direct_message", "bluesky.deletion"),
    )
    back = invoke(
        "bluesky.network",
        ("bluesky.network", "governor"),
        ("bluesky.deletion", "bluesky.mention"),
    )
    conflict = invoke(
        "governor", ("governor",), (),
        settings=(
            "'{\"governor.public_approval\": \"none\", "
            "\"governor.circuit.default\": \"open\"}'::jsonb"
        ),
    )
    result = _script(_FIXTURE + rules + f"""
        insert into tenants (id, slug, name_en, name_ar)
            values ('{other}', 'adder', 'Adder', 'مضيف');
    """ + trial_sql[0] + company_sql[0] + f"""
        insert into profile_modules (id, tenant_id, module_id, enabled)
            values ('00000000-0000-7000-8000-0000000000c2', '{_TENANT}', 'evals', false);
        insert into profile_options (id, tenant_id, option_id, enabled)
            values ('00000000-0000-7000-8000-0000000000c1', '{_TENANT}', 'profiles.load', false);
        create temp table choice_before as {choices(_TENANT)};
    """ + _fail(
        conflict,
        "The organisation already set governor.public_approval. Leave it out of this addition, "
        "or apply one profile with reset true to start over. "
        "الجهة ضبطت governor.public_approval مسبقا. اتركه خارج هذه الإضافة، "
        "أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.",
    ) + _fail(
        invoke("networks.x", ("networks.x",), ("x.workflow.lists.members",)),
        "a held option stays off. Do not turn it on in this addition. "
        "الخيار الموقوف يبقى متوقفا. لا تشغله في هذه الإضافة.",
    ) + _fail(
        invoke("conversations", ("conversations",), (), ("x.floor.engaged_first",)),
        "a floor is not a choice and cannot be loosened. Leave it out of this addition. "
        "القاعدة ليست خيارا ولا يمكن تخفيفها. اتركها خارج هذه الإضافة.",
    ) + _fail(
        invoke(
            "bluesky.network", ("bluesky.network",), ("bluesky.network",),
            settings="'{\"bluesky.write.points_per_hour\": 5001}'::jsonb",
        ),
        "The setting bluesky.write.points_per_hour is beyond its floor. "
        "Use a value inside the floor or leave the key out. "
        "الإعداد bluesky.write.points_per_hour يتجاوز قاعدته. "
        "استخدم قيمة داخل القاعدة أو اترك المفتاح.",
    ) + _fail(
        invoke(
            "profiles", ("profiles",), (),
            settings="'{\"tenancy.contact.email\": \"not-an-email\"}'::jsonb",
        ),
        "The setting tenancy.contact.email is beyond its floor. "
        "Use a value inside the floor or leave the key out. "
        "الإعداد tenancy.contact.email يتجاوز قاعدته. "
        "استخدم قيمة داخل القاعدة أو اترك المفتاح.",
    ) + _fail(
        invoke("privacy", ("privacy",), (), inputs=("privacy.residency.region",)),
        "The installer must supply privacy.residency.region before this module can be added. "
        "يجب على المثبّت تقديم privacy.residency.region قبل إضافة هذه الوحدة.",
    ) + _fail(
        invoke("networks.missing", ("networks.missing",), ()),
        "Module networks.missing is not installed. Install it before adding it. "
        "الوحدة networks.missing غير مثبتة. ثبتها قبل إضافتها.",
    ) + _fail(
        invoke("bluesky.network", ("bluesky.network",), ("bluesky.network",), tenant=other),
        "adding a network must set governor.circuit.default and governor.public_approval, "
        "or the organisation must already have set them. "
        "إضافة شبكة يجب أن تضبط governor.circuit.default و governor.public_approval، "
        "أو أن تكون الجهة قد ضبطتهما.",
    ) + _fail(
        invoke("evals", ("evals",), ()),
        "the organisation turned this module off. This addition does not turn it on. "
        "Apply one profile with reset true to start over. "
        "الجهة أوقفت هذه الوحدة. هذه الإضافة لا تشغلها. "
        "طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.",
    ) + _fail(
        invoke("profiles", ("profiles",), ("profiles.load",)),
        "Module profiles ships more than one profile. Name the profile. "
        "الوحدة profiles تشحن أكثر من ملف. سمّ الملف.",
    ) + _fail(
        invoke("profiles", ("profiles",), (), ("channel.telegram",)),
        "this addition would turn off a choice the organisation made. "
        "Leave that option out, or apply one profile with reset true to start over. "
        "هذه الإضافة ستوقف خيارا اتخذته الجهة. اترك ذلك الخيار، "
        "أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.",
    ) + _fail(
        invoke("i18n", ("i18n",), (), tenant="00000000-0000-7000-8000-0000000000c9"),
        "apply a profile before adding a module. Reset starts over and replaces every choice. "
        "طبّق ملفا قبل إضافة وحدة. reset يبدأ من جديد ويستبدل كل خيار.",
    ) + """
        set local session_replication_role = replica;
        update profile_rule_installs set digest = 'stale';
        set local session_replication_role = origin;
    """ + _fail(
        added[0],
        "the rules do not match what was installed. القواعد لا تطابق ما ثبت.",
    ) + rules + unchanged("choice_before", _TENANT) + added[0] + f"""
        create temp table choice_after as {choices(_TENANT)};
    """ + added[0] + identical("choice_after", _TENANT) + f"""
        do $$
        begin
            if (select profile_id from profile_installs where tenant_id = '{_TENANT}')
                is distinct from 'profiles.company' then
                raise exception 'profile changed';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'governor.circuit.default')
                is distinct from '"open"' then
                raise exception 'circuit changed';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'governor.public_approval')
                is distinct from '"required"' then
                raise exception 'approval changed';
            end if;
            if (select enabled::text || ':' || kept_floors::text from profile_modules
                where tenant_id = '{_TENANT}' and module_id = 'bluesky.network')
                is distinct from 'true:false' then
                raise exception 'bluesky module';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'bluesky.write.points_per_hour')
                is distinct from '5000' then
                raise exception 'points';
            end if;
            if exists (
                select 1 from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.held.app_password'
            ) then
                raise exception 'held stored';
            end if;
            if kazsocial_option_enabled('{_TENANT}', 'bluesky.floor.no_spam') is not true then
                raise exception 'floor off before removal';
            end if;
            if (select profile_id from profile_installs where tenant_id = '{other}')
                is distinct from 'profiles.trial' then
                raise exception 'trial changed';
            end if;
            if exists (
                select 1 from profile_modules
                where tenant_id = '{other}' and module_id = 'bluesky.network'
            ) then
                raise exception 'refused network was stored';
            end if;
        end $$;
        insert into tenant_settings (id, tenant_id, key, value)
            values ('00000000-0000-7000-8000-0000000000c3', '{_TENANT}',
                    'tenancy.contact.email', '"kept@example.com"');
        create temp table bsky_options as
            select id from profile_options
            where tenant_id = '{_TENANT}' and option_id like 'bluesky.%';
        update profile_options set enabled = false
            where tenant_id = '{_TENANT}' and option_id = 'bluesky.direct_message';
    """ + removed[0] + unchanged("choice_before", _TENANT) + f"""
        do $$
        begin
            if (select enabled::text || ':' || kept_floors::text from profile_modules
                where tenant_id = '{_TENANT}' and module_id = 'bluesky.network')
                is distinct from 'false:true' then
                raise exception 'bluesky not removed';
            end if;
            if (select count(*) from bsky_options) is distinct from (
                select count(*) from profile_options
                where tenant_id = '{_TENANT}' and option_id like 'bluesky.%'
            ) then
                raise exception 'bluesky options deleted';
            end if;
            if exists (
                select 1 from profile_options
                where tenant_id = '{_TENANT}' and option_id like 'bluesky.%' and enabled
            ) then
                raise exception 'bluesky option still on';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'bluesky.write.points_per_hour')
                is distinct from '5000' then
                raise exception 'points deleted';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'tenancy.contact.email')
                is distinct from '"kept@example.com"' then
                raise exception 'marker deleted';
            end if;
            if kazsocial_option_enabled('{_TENANT}', 'bluesky.floor.no_spam') is not true then
                raise exception 'floor loosened';
            end if;
            if kazsocial_option_enabled('{_TENANT}', 'x.floor.engaged_first') is not true then
                raise exception 'x floor loosened';
            end if;
        end $$;
    """ + _fail(
        removed[0],
        "the module is not on. Leave it, or apply one profile with reset true to start over. "
        "هذه الوحدة ليست مضاءة. اتركها، أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.",
    ) + _fail(
        blocked[0],
        "a module cannot be turned off while another module requires it. Leave it on. "
        "لا يمكن إيقاف الوحدة بينما وحدة أخرى تحتاج إليها. اتركها مضاءة.",
    ) + added[0] + f"""
        do $$
        begin
            if (select enabled::text || ':' || kept_floors::text from profile_modules
                where tenant_id = '{_TENANT}' and module_id = 'bluesky.network')
                is distinct from 'true:false' then
                raise exception 'bluesky not restored';
            end if;
            if (select enabled::text || ':' || coalesce(off_cause, '') from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.direct_message')
                is distinct from 'false:organisation' then
                raise exception 'direct message was turned back on';
            end if;
            if (select enabled from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.deletion') is not true then
                raise exception 'deletion not restored';
            end if;
            if (select enabled from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.mention') is not true then
                raise exception 'mention not restored';
            end if;
            if kazsocial_option_enabled('{_TENANT}', 'bluesky.floor.no_spam') is not true then
                raise exception 'floor off after return';
            end if;
        end $$;
    """ + unchanged("choice_before", _TENANT) + removed[0] + direct + ";" + f"""
        do $$
        begin
            if (select enabled::text || ':' || kept_floors::text from profile_modules
                where tenant_id = '{_TENANT}' and module_id = 'bluesky.network')
                is distinct from 'true:false' then
                raise exception 'direct sql did not restore the module';
            end if;
            if (select enabled::text || ':' || coalesce(off_cause, '') from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.direct_message')
                is distinct from 'false:organisation' then
                raise exception 'direct sql overrode the organisation';
            end if;
            if (select enabled from profile_options
                where tenant_id = '{_TENANT}' and option_id = 'bluesky.mention') is not true then
                raise exception 'direct sql did not restore mention';
            end if;
            if (select value::text from tenant_settings
                where tenant_id = '{_TENANT}' and key = 'governor.circuit.default')
                is distinct from '"open"' then
                raise exception 'circuit changed on return';
            end if;
        end $$;
        update profile_modules
            set enabled = false, kept_floors = false
            where tenant_id = '{_TENANT}' and module_id = 'bluesky.network';
    """ + _fail(
        back,
        "the organisation turned this module off. This addition does not turn it on. "
        "Apply one profile with reset true to start over. "
        "الجهة أوقفت هذه الوحدة. هذه الإضافة لا تشغلها. "
        "طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.",
    ) + "select 'ok';")
    assert result == "ok"


def test_add_module_reads_kazsocial_tenant_settings_json(loaded_schema: None) -> None:
    """The service reads the database function. A caller map cannot change the value."""
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import ProfileRefused
    from kazsocial.modules.profiles.services.profiles import add_module

    tenant = "00000000-0000-7000-8000-0000000000d1"
    row = "00000000-0000-7000-8000-0000000000d2"
    cleanup = (
        f"delete from tenant_settings where tenant_id = '{tenant}'; "
        f"delete from tenants where id = '{tenant}';"
    )
    apply_sql(cleanup)
    modules = find_builtin()
    registries = registries_at_start(modules)
    try:
        apply_sql(
            "insert into tenants (id, slug, name_en, name_ar) "
            f"values ('{tenant}', 'reader', 'Reader', 'قارئ'); "
            "insert into tenant_settings (id, tenant_id, key, value) "
            f"values ('{row}', '{tenant}', 'governor.public_approval', '\"required\"');"
        )
        seen: list[str] = []

        def query(sql: str) -> str:
            seen.append(sql)
            return apply_sql(sql).strip()

        written: list[str] = []
        stale = {"governor.public_approval": "none"}
        with pytest.raises(TypeError):
            add_module(  # type: ignore[call-arg]
                "i18n", {}, modules, registries, tenant, written.append,
                query=query, existing_settings=stale,
            )
        with pytest.raises(ProfileRefused) as caught:
            add_module(
                "i18n", {}, modules, registries, tenant, written.append,
                query=query, settings={"governor.public_approval": "none"},
            )
        assert written == []
        assert caught.value.problem.code == "setting_changed"
        assert seen == [f"select kazsocial_tenant_settings_json('{tenant}'::uuid)::text"]
        assert "required" in apply_sql(seen[0])
        assert stale["governor.public_approval"] == "none"
    finally:
        apply_sql(cleanup)


def test_sql_does_not_trust_the_caller_module_lists(loaded_schema: None) -> None:
    """A direct caller cannot omit a dependency or rewrite another module's options.

    The thin organisation has only i18n. Adding networks.x with that module
    alone, and with no required-input list, must not store the network.
    Removing it with a foreign option, and without its own option, must not
    change either row.
    """
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.modules.profiles.services.profiles import (
        _installed_json, apply_profile, examine, load_registered,
    )

    assert loaded_schema is None
    modules = find_modules()
    registries = registries_at_start(modules)
    present = _installed_json(modules)
    thin = "00000000-0000-7000-8000-0000000000e1"
    full = "00000000-0000-7000-8000-0000000000e2"
    loaded = load_registered(modules)
    tiny = Profile("profiles.onlyi18n", Bilingual("Only", "فقط"), "1", modules=("i18n",))
    found, resolved = examine(tiny, {}, modules, registries)
    assert found == () and resolved is not None
    thin_sql: list[str] = []
    apply_profile(tiny, {}, modules, registries, thin, thin_sql.append)
    full_sql: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, full, full_sql.append,
    )
    settings = (
        '\'{"governor.circuit.default": "open", '
        '"governor.public_approval": "none"}\'::jsonb'
    )
    script = f"""
        begin;
        insert into tenants (id, slug, name_en, name_ar) values
            ('{thin}', 'thin-mod', 'Thin', 'رقيقة'),
            ('{full}', 'full-mod', 'Full', 'كاملة');
        {thin_sql[0]}
        {full_sql[0]}
        do $body$
        begin
            begin
                perform kazsocial_add_module(
                    '{thin}', 'networks.x', array['networks.x'],
                    array['x.network'], array[]::text[], {settings},
                    array[]::text[], {present});
                raise exception 'addition accepted a module without its dependencies';
            exception
                when others then
                    if sqlerrm like 'addition accepted%'
                       or sqlerrm not like '%missing a module it requires%' then
                        raise;
                    end if;
            end;
            if exists (
                select 1 from profile_modules
                where tenant_id = '{thin}' and module_id = 'networks.x'
            ) then
                raise exception 'dependency-free addition stored the network';
            end if;
            begin
                perform kazsocial_remove_module(
                    '{full}', 'networks.x', array['channel.telegram'], {present});
                raise exception 'removal accepted another module option';
            exception
                when others then
                    if sqlerrm like 'removal accepted%'
                       or sqlerrm not like '%option of another module%' then
                        raise;
                    end if;
            end;
            begin
                perform kazsocial_remove_module(
                    '{full}', 'networks.x', array['x.workflow.mentions.poll'], {present});
                raise exception 'removal left the network option out';
            exception
                when others then
                    if sqlerrm like 'removal left%'
                       or sqlerrm not like '%leaves an option of the module%' then
                        raise;
                    end if;
            end;
            begin
                perform kazsocial_add_module(
                    '{full}', 'profiles', array['profiles'],
                    array[]::text[], array[]::text[], '{{}}'::jsonb,
                    array[]::text[], {present}, 'profiles.government');
                raise exception 'addition accepted an empty input list';
            exception
                when others then
                    if sqlerrm like 'addition accepted an empty%'
                       or sqlerrm not like '%privacy.residency.region%' then
                        raise;
                    end if;
            end;
            if exists (
                select 1 from profile_options
                where tenant_id = '{full}' and option_id = 'channel.telegram' and not enabled
            ) then
                raise exception 'foreign option was turned off';
            end if;
            if exists (
                select 1 from profile_modules
                where tenant_id = '{full}' and module_id = 'networks.x' and not enabled
            ) then
                raise exception 'the network module was turned off';
            end if;
            if not exists (
                select 1 from profile_options
                where tenant_id = '{full}' and option_id = 'x.network' and enabled
            ) then
                raise exception 'the network option was not left on';
            end if;
        end
        $body$;
        rollback;
    """
    apply_sql(script)


def test_an_explicit_off_during_removal_is_not_restored(loaded_schema: None) -> None:
    """Remove a network, turn one of its options off, then add it. That option stays off.

    The same for the module. An organisation off is not a removal, so the
    next addition does not turn it back on.
    """
    import json

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        add_module, choice_sql, examine, load_registered, module_choice_sql, remove_module,
    )

    assert loaded_schema is None
    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    tenant = "00000000-0000-7000-8000-0000000000e3"
    found, resolved = examine(loaded["profiles.personal"], loaded, modules, registries)
    assert found == () and resolved is not None
    applied: list[str] = []
    from kazsocial.modules.profiles.services.profiles import apply_profile
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, tenant, applied.append,
    )
    removed: list[str] = []
    remove_module("networks.x", modules, registries, tenant, removed.append)
    option = "x.workflow.mentions.poll"
    turned = choice_sql(registries, tenant, option, False)
    added: list[str] = []

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        assert "kazsocial_tenant_settings_json" in sql
        return json.dumps([{"key": key, "value": value} for key, value in resolved.settings])

    add_module(
        "networks.x", loaded, modules, registries, tenant, added.append,
        query=query, options_on=(),
    )
    module_off = module_choice_sql(modules, set(), tenant, "networks.x", False)
    script = f"""
        begin;
        insert into tenants (id, slug, name_en, name_ar)
            values ('{tenant}', 'off-origin', 'Off', 'إيقاف');
        {applied[0]}
        {removed[0]}
        {turned}
        {added[0]}
        do $body$
        begin
            if (select enabled::text || ':' || coalesce(off_cause, '')
                from profile_options
                where tenant_id = '{tenant}' and option_id = '{option}')
                is distinct from 'false:organisation' then
                raise exception 'explicit option off was restored';
            end if;
            if (select enabled from profile_modules
                where tenant_id = '{tenant}' and module_id = 'networks.x')
                is not true then
                raise exception 'the network did not return';
            end if;
        end
        $body$;
        {removed[0]}
        {module_off}
        {added[0]}
        rollback;
    """
    with pytest.raises(AssertionError, match="turned this module off"):
        apply_sql(script)
    stayed = apply_sql(
        "select enabled::text || ':' || kept_floors::text from profile_modules "
        f"where tenant_id = '{tenant}' and module_id = 'networks.x'"
    ).strip()
    assert stayed == ""


def test_a_repeated_restore_keeps_the_organisation_off_and_reports_it(loaded_schema: None) -> None:
    """Disable bluesky.mention, remove Bluesky, then restore the same addition twice.

    The first restore leaves mention off and turns a removal option back on.
    The same statement again does not raise. The Resolved from the call made
    while the module is absent lists the options the database will store as
    on, so mention is absent and bluesky.deletion is present.
    """
    import sys

    from kazsocial.kernel.loader import find_builtin, find_modules, find_plugins
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        add_module, choice_sql, examine, install_rules, load_registered, remove_module,
    )

    assert loaded_schema is None
    root = Path(__file__).resolve().parents[1] / "examples" / "bluesky"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    class _Entry:
        name = "bluesky.network"
        value = "kazsocial_bluesky_network"

    extra = find_plugins((_Entry(),))
    builtin = find_builtin()
    seen = {module.id for module in builtin}
    modules = tuple(sorted(
        (*builtin, *(item for item in extra if item.id not in seen)), key=lambda item: item.id))
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    found, company = examine(loaded["profiles.company"], loaded, modules, registries)
    assert found == () and company is not None
    tenant = "00000000-0000-7000-8000-0000000000e4"
    applied: list[str] = []
    from kazsocial.modules.profiles.services.profiles import apply_profile
    apply_profile(
        loaded["profiles.company"], loaded, modules, registries, tenant, applied.append,
    )

    def settings_of(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([{"key": key, "value": value} for key, value in company.settings])

    statement: list[str] = []
    add_module(
        "bluesky.network", loaded, modules, registries, tenant, statement.append,
        query=settings_of,
    )
    assert "bluesky.mention" in statement[0]
    turned = choice_sql(registries, tenant, "bluesky.mention", False)
    removed: list[str] = []
    remove_module("bluesky.network", modules, registries, tenant, removed.append)
    base = find_modules()
    original_rules = install_rules(registries_at_start(base), base)
    try:
        apply_sql(install_rules(registries, modules))
        apply_sql(
            "begin;\n"
            "insert into tenants (id, slug, name_en, name_ar) "
            f"values ('{tenant}', 'restore-twice', 'Restore', 'إعادة');\n"
            f"{applied[0]}\n{statement[0]}\n{turned}\n{removed[0]}\ncommit;"
        )

        def live(sql: str) -> str:
            return apply_sql(sql).strip()

        reported: list[str] = []
        resolved = add_module(
            "bluesky.network", loaded, modules, registries, tenant, reported.append,
            query=live,
        )
        script = f"""
            begin;
            {statement[0]}
            do $body$
            begin
                if (select enabled::text || ':' || coalesce(off_cause, '')
                    from profile_options
                    where tenant_id = '{tenant}' and option_id = 'bluesky.mention')
                    is distinct from 'false:organisation' then
                    raise exception 'first restore turned reply on';
                end if;
                if (select enabled from profile_options
                    where tenant_id = '{tenant}' and option_id = 'bluesky.deletion')
                    is not true then
                    raise exception 'first restore left deletion off';
                end if;
            end
            $body$;
            {statement[0]}
            do $body$
            begin
                if (select enabled::text || ':' || coalesce(off_cause, '')
                    from profile_options
                    where tenant_id = '{tenant}' and option_id = 'bluesky.mention')
                    is distinct from 'false:organisation' then
                    raise exception 'second restore turned reply on';
                end if;
                if (select enabled from profile_options
                    where tenant_id = '{tenant}' and option_id = 'bluesky.deletion')
                    is not true then
                    raise exception 'second restore left deletion off';
                end if;
                if (select enabled from profile_modules
                    where tenant_id = '{tenant}' and module_id = 'bluesky.network')
                    is not true then
                    raise exception 'second restore left the module off';
                end if;
            end
            $body$;
            commit;
        """
        apply_sql(script)
        assert "bluesky.mention" not in resolved.stored_options
        assert "bluesky.mention" not in resolved.options_on
        assert "bluesky.deletion" in resolved.stored_options
        again: list[str] = []
        repeated = add_module(
            "bluesky.network", loaded, modules, registries, tenant, again.append,
            query=live,
        )
        apply_sql(again[0])
        assert "bluesky.mention" not in repeated.stored_options
        assert "bluesky.deletion" in repeated.stored_options
        stored = apply_sql(
            "select enabled::text || ':' || coalesce(off_cause, '') from profile_options "
            f"where tenant_id = '{tenant}' and option_id = 'bluesky.mention'"
        ).strip()
        assert stored == "false:organisation"
    finally:
        apply_sql(original_rules)


def test_concurrent_add_and_remove_cannot_leave_a_requirement_off(loaded_schema: None) -> None:
    """One transaction adds security while another removes storage.

    security requires storage. Both calls can pass their checks before either
    writes. The organisation must not end with security on and storage off.
    The two calls use two connections. A trigger waits on a lock this test
    holds, so both reach that wait only after their own checks.
    """
    import subprocess
    import time
    from concurrent.futures import ThreadPoolExecutor

    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.modules.profiles.services.profiles import (
        add_module, apply_profile, remove_module,
    )

    assert loaded_schema is None
    modules = find_modules()
    registries = registries_at_start(modules)
    tenant = "00000000-0000-7000-8000-0000000000e5"
    tiny = Profile(
        "profiles.storageonly", Bilingual("Storage", "تخزين"), "1",
        modules=("i18n", "storage"),
    )
    applied: list[str] = []
    apply_profile(tiny, {}, modules, registries, tenant, applied.append)
    added: list[str] = []

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        if "kazsocial_tenant_settings_json" in sql:
            return "[]"
        raise AssertionError(sql)

    add_module(
        "security", {}, modules, registries, tenant, added.append,
        query=query, options_on=(),
    )
    removed: list[str] = []
    remove_module("storage", modules, registries, tenant, removed.append)
    apply_sql(
        "insert into tenants (id, slug, name_en, name_ar) "
        f"values ('{tenant}', 'race-dep', 'Race', 'سباق');\n"
        f"{applied[0]}"
    )
    container = os.environ["KAZSOCIAL_TEST_PG_CONTAINER"]
    command = [
        "docker", "exec", "-i", container, "psql", "-v", "ON_ERROR_STOP=1",
        "-U", "postgres", "-d", _TEST_DATABASE, "-q", "-t", "-A",
    ]
    lock = 88002323
    holder = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert holder.stdin is not None
    holder.stdin.write(
        f"select pg_advisory_lock({lock}); select pg_sleep(12); "
        f"select pg_advisory_unlock({lock});\n".encode()
    )
    holder.stdin.close()
    try:
        seen = ""
        for _ in range(50):
            seen = apply_sql(
                "select count(*) from pg_locks "
                f"where locktype = 'advisory' and objid = {lock} and granted"
            ).strip()
            if seen == "1":
                break
            time.sleep(0.1)
        assert seen == "1"
        apply_sql(
            "create or replace function kazsocial_test_hold_profile() returns trigger "
            "language plpgsql as $$ begin "
            f"perform pg_advisory_lock({lock}); perform pg_advisory_unlock({lock}); "
            "return new; end $$; "
            "drop trigger if exists kazsocial_test_hold_profile on profile_modules; "
            "create trigger kazsocial_test_hold_profile before insert or update "
            "on profile_modules for each row "
            "execute function kazsocial_test_hold_profile();"
        )

        def run(sql: str) -> str:
            proc = subprocess.run(command, input=sql.encode(), capture_output=True)
            err = proc.stderr.decode("utf-8", "replace")
            out = proc.stdout.decode("utf-8", "replace")
            if proc.returncode == 0:
                return ""
            return (err or out or f"exit {proc.returncode}")[-400:]

        with ThreadPoolExecutor(max_workers=2) as pool:
            adding = pool.submit(run, f"begin; {added[0]} commit;")
            removing = pool.submit(run, f"begin; {removed[0]} commit;")
            add_error = adding.result(timeout=30)
            remove_error = removing.result(timeout=30)
        state = apply_sql(
            "select module_id || ':' || enabled::text from profile_modules "
            f"where tenant_id = '{tenant}' and module_id in ('security', 'storage') "
            "order by module_id"
        )
        assert not ("security:true" in state and "storage:false" in state), (
            state, add_error, remove_error,
        )
    finally:
        holder.wait(timeout=20)
        apply_sql(
            "drop trigger if exists kazsocial_test_hold_profile on profile_modules; "
            "drop function if exists kazsocial_test_hold_profile();"
        )


def test_an_upgrade_from_0007_removal_surfaces_unresolved_options(loaded_schema: None) -> None:
    """Remove a network on the 0007 schema, then upgrade and add it again.

    Migration 0007 turns the network's options off and records no origin.
    The upgrade must not store those options as the organisation's own off.
    They stay off, the module comes back, and the service names them.
    An option turned off on a module that stayed on stays the organisation's.
    Turning one unresolved option on does not turn its siblings on.
    """
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        _installed_json, add_module, apply_profile, choice_sql, examine,
        install_rules, load_registered, remove_module,
    )

    assert loaded_schema is None
    schema = "kazsocial_upgrade24"
    tenant = "00000000-0000-7000-8000-0000000000e6"
    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    found, resolved = examine(loaded["profiles.personal"], loaded, modules, registries)
    assert found == () and resolved is not None
    assert "networks.x" in resolved.modules
    assert "x.network" in resolved.stored_options
    assert "channel.telegram" in resolved.stored_options
    x_ids = tuple(sorted(item for item in resolved.stored_options if item.startswith("x.")))
    applied: list[str] = []
    apply_profile(
        loaded["profiles.personal"], loaded, modules, registries, tenant, applied.append,
    )
    removed: list[str] = []
    remove_module("networks.x", modules, registries, tenant, removed.append)
    present = _installed_json(modules)
    files = discover()
    cut = next(
        index for index, item in enumerate(files)
        if item.source == "profiles" and item.version == "0008"
    )
    choices = []
    for option_id in resolved.stored_options:
        if option_id in x_ids:
            choices.append({
                "option_id": option_id, "enabled": False,
                "off_cause": "unresolved", "removed_with": "networks.x",
            })
        elif option_id == "channel.telegram":
            choices.append({
                "option_id": option_id, "enabled": False,
                "off_cause": "organisation", "removed_with": None,
            })
        else:
            choices.append({
                "option_id": option_id, "enabled": True,
                "off_cause": None, "removed_with": None,
            })

    def query(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return json.dumps(choices)
        return json.dumps([
            {"key": key, "value": value} for key, value in resolved.settings
        ])

    def cause(option_id: str) -> str:
        return (
            "select enabled::text || ':' || coalesce(off_cause, '') || ':' || "
            f"coalesce(removed_with, '') from profile_options "
            f"where tenant_id = '{tenant}' and option_id = '{option_id}'"
        )

    prefix = f"set search_path to {schema}, public;\n"
    population = "\n".join((
        "insert into tenants (id, slug, name_en, name_ar) "
        f"values ('{tenant}', 'upgrade-0007', 'Upgrade', 'ترقية');",
        "select kazsocial_install_rules("
        f"'[]'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, {present});",
        applied[0],
        "update profile_options set enabled = false "
        f"where tenant_id = '{tenant}' and option_id = 'channel.telegram';",
        removed[0],
    ))
    body = [
        f"drop schema if exists {schema} cascade;",
        f"create schema {schema};",
        f"set search_path to {schema}, public;",
    ]
    for item in files[:cut]:
        body.append(f"-- kazsocial-file: {item.label}")
        body.append(item.path.read_text(encoding="utf-8"))
    body.append(population)
    for item in files[cut:]:
        body.append(f"-- kazsocial-file: {item.label}")
        body.append(item.path.read_text(encoding="utf-8"))
    body.append(install_rules(registries, modules))
    body.append(
        "do $upgrade$\n"
        "begin\n"
        "    if (select enabled::text || ':' || coalesce(off_cause, '') || ':' || "
        "coalesce(removed_with, '') from profile_options "
        f"where tenant_id = '{tenant}' and option_id = 'x.network') "
        "is distinct from 'false:unresolved:networks.x' then\n"
        "        raise exception 'upgrade stored a removed option as the organisation off';\n"
        "    end if;\n"
        "    if (select enabled::text || ':' || coalesce(off_cause, '') || ':' || "
        "coalesce(removed_with, '') from profile_options "
        f"where tenant_id = '{tenant}' and option_id = 'channel.telegram') "
        "is distinct from 'false:organisation:' then\n"
        "        raise exception 'upgrade changed an option whose module stayed on';\n"
        "    end if;\n"
        "end\n"
        "$upgrade$;\n"
    )
    try:
        apply_sql("\n".join(body))
        reported: list[str] = []
        result = add_module(
            "networks.x", loaded, modules, registries, tenant, reported.append,
            query=query, options_on=x_ids, settings={},
        )
        assert result.unresolved == x_ids
        assert "x.network" not in result.stored_options
        assert "x.network" not in result.options_on
        assert "channel.telegram" not in result.unresolved
        turned = choice_sql(registries, tenant, "x.network", True)
        apply_sql(
            prefix
            + reported[0] + "\n"
            + "do $upgrade$\n"
            "begin\n"
            "    if (select enabled from profile_modules "
            f"where tenant_id = '{tenant}' and module_id = 'networks.x') is not true then\n"
            "        raise exception 're-adding the network left the module off';\n"
            "    end if;\n"
            "    if (" + cause("x.network") + ") is distinct from 'false:unresolved:networks.x' then\n"
            "        raise exception 're-adding the network turned an unresolved option on';\n"
            "    end if;\n"
            "    if (" + cause("x.workflow.mentions.poll") + ") "
            "is distinct from 'false:unresolved:networks.x' then\n"
            "        raise exception 're-adding the network changed another unresolved option';\n"
            "    end if;\n"
            "    if (" + cause("channel.telegram") + ") "
            "is distinct from 'false:organisation:' then\n"
            "        raise exception 're-adding the network changed another module option';\n"
            "    end if;\n"
            "end\n"
            "$upgrade$;\n"
            + turned + "\n"
            + "do $upgrade$\n"
            "begin\n"
            "    if (" + cause("x.network") + ") is distinct from 'true::' then\n"
            "        raise exception 'a deliberate on did not clear the unresolved origin';\n"
            "    end if;\n"
            "    if (" + cause("x.workflow.mentions.poll") + ") "
            "is distinct from 'false:unresolved:networks.x' then\n"
            "        raise exception 'a deliberate on restored a sibling option';\n"
            "    end if;\n"
            "end\n"
            "$upgrade$;\n"
        )
    finally:
        apply_sql(f"drop schema if exists {schema} cascade;")


def test_an_upgrade_keeps_an_old_execution_and_records_it_as_a_claim(
    loaded_schema: None,
) -> None:
    """A row written before the claim/execution split kept its executed_at and gained a claim.

    The old executed_at meant claimed-or-ran, so the upgrade never clears it
    (an old approval is never sent twice); it copies it into claimed_at.
    """
    assert loaded_schema is None
    schema = "kazsocial_upgrade_claim"
    tenant = "00000000-0000-7000-8000-0000000000f1"
    workspace = "00000000-0000-7000-8000-0000000000f2"
    request = "00000000-0000-7000-8000-0000000000f3"
    subject = "00000000-0000-7000-8000-0000000000f4"
    files = discover()
    cut = next(
        index for index, item in enumerate(files)
        if item.source == "governor" and item.version == "0013"
    )
    body = [
        f"drop schema if exists {schema} cascade;",
        f"create schema {schema};",
        f"set search_path to {schema}, public;",
    ]
    for item in files[:cut]:
        body.append(f"-- kazsocial-file: {item.label}")
        body.append(item.path.read_text(encoding="utf-8"))
    body.append(
        f"insert into tenants (id, slug, name_en, name_ar) "
        f"values ('{tenant}', 'upgrade-claim', 'Upgrade', 'ترقية');"
        f"insert into workspaces (id, tenant_id, slug, name_en, name_ar) "
        f"values ('{workspace}', '{tenant}', 'home', 'Home', 'البيت');"
        "alter table approval_requests disable trigger user;"
        f"insert into approval_requests (id, tenant_id, workspace_id, subject_type, "
        f"subject_id, requested_by_kind, status, subject_digest, executed_at) values "
        f"('{request}', '{tenant}', '{workspace}', 'thread', '{subject}', 'agent', "
        f"'approved', 'digest', now() - interval '1 hour');"
        "alter table approval_requests enable trigger user;"
    )
    for item in files[cut:]:
        body.append(f"-- kazsocial-file: {item.label}")
        body.append(item.path.read_text(encoding="utf-8"))
    body.append(
        "do $upgrade$\n"
        "begin\n"
        "    if (select claimed_at is not null and executed_at is not null "
        f"from approval_requests where id = '{request}') is not true then\n"
        "        raise exception 'the upgrade dropped an old execution or its claim';\n"
        "    end if;\n"
        "end\n"
        "$upgrade$;\n"
    )
    try:
        apply_sql("\n".join(body))
    finally:
        apply_sql(f"drop schema if exists {schema} cascade;")


# A person and a post can share an external id. Notes are content.
_NOTE_TENANT = "00000000-0000-7000-8000-00000000f281"
_NOTE_WORKSPACE = "00000000-0000-7000-8000-00000000f282"
_NOTE_ACCOUNT = "00000000-0000-7000-8000-00000000f283"
_NOTE_PACKAGES = {
    "place": {
        "path": "templates/network/kazsocial_place_network/migrations/0001_notes.sql",
        "table": "place_notes",
        "trigger": "place_network_deletions",
        "functions": (
            "kazsocial_place_on_network_deletion()",
            "kazsocial_place_refuse_tombstone_text()",
            "kazsocial_place_content_lock(uuid, uuid, text, text)",
        ),
        "pause": 88002821,
    },
    "bluesky": {
        "path": "examples/bluesky/kazsocial_bluesky_network/migrations/0001_notes.sql",
        "table": "bluesky_notes",
        "trigger": "bluesky_network_deletions",
        "functions": (
            "kazsocial_bluesky_on_network_deletion()",
            "kazsocial_bluesky_refuse_tombstone_text()",
            "kazsocial_bluesky_content_lock(uuid, uuid, text, text)",
        ),
        "pause": 88002822,
    },
    "mastodon": {
        "path": "examples/mastodon/kazsocial_mastodon_network/migrations/0001_notes.sql",
        "table": "mastodon_notes",
        "trigger": "mastodon_network_deletions",
        "functions": (
            "kazsocial_mastodon_on_network_deletion()",
            "kazsocial_mastodon_refuse_tombstone_text()",
            "kazsocial_mastodon_content_lock(uuid, uuid, text, text)",
        ),
        "pause": 88002823,
    },
}


def _note_sql(network: str) -> dict[str, object]:
    spec = dict(_NOTE_PACKAGES[network])
    spec["sql"] = (Path(__file__).resolve().parents[1] / str(spec["path"])).read_text(
        encoding="utf-8",
    )
    return spec


def _install_notes(spec: dict[str, object]) -> None:
    """Install one note migration. A private kind cannot be deleted, so a repeat skips it."""
    import re

    _drop_notes(spec)
    sql = re.sub(
        r"(insert into conv_private_kinds \(id, kind\)\s+values \([^)]+\));",
        r"\1 on conflict do nothing;",
        str(spec["sql"]),
    )
    apply_sql(sql)


def _drop_notes(spec: dict[str, object]) -> None:
    functions = spec["functions"]
    assert isinstance(functions, tuple)
    drops = "\n".join(f"drop function if exists {name};" for name in functions)
    apply_sql(
        f"drop trigger if exists {spec['trigger']} on conv_network_deletions;\n"
        f"drop table if exists {spec['table']};\n"
        f"{drops}\n"
        f"delete from conv_accounts where id = '{_NOTE_ACCOUNT}';\n"
        f"delete from workspaces where id = '{_NOTE_WORKSPACE}';\n"
        f"delete from tenants where id = '{_NOTE_TENANT}';"
    )


def _note_org() -> str:
    return f"""
        insert into tenants (id, slug, name_en, name_ar)
            values ('{_NOTE_TENANT}', 'note28', 'Notes', 'Notes');
        insert into workspaces (id, tenant_id, slug, name_en, name_ar)
            values ('{_NOTE_WORKSPACE}', '{_NOTE_TENANT}', 'main', 'Main', 'Main');
        insert into conv_accounts (id, tenant_id, workspace_id, network, external_id,
                                   handle, connected_at)
            values ('{_NOTE_ACCOUNT}', '{_NOTE_TENANT}', '{_NOTE_WORKSPACE}',
                    'place.network', 'acct-28', 'notes', now());
    """


@pytest.mark.parametrize("network", ("place", "bluesky", "mastodon"))
def test_a_person_tombstone_leaves_the_post_note(loaded_schema: None, network: str) -> None:
    """A person and a post share external id 42.

    A person tombstone must leave the post's note. A content tombstone
    still clears that note.
    """
    assert loaded_schema is None
    spec = _note_sql(network)
    table = spec["table"]
    note = "00000000-0000-7000-8000-00000000f286"
    person = "00000000-0000-7000-8000-00000000f287"
    content = "00000000-0000-7000-8000-00000000f288"
    _install_notes(spec)
    try:
        result = _script(_note_org() + f"""
            insert into {table} (id, tenant_id, account_id, external_id, body)
                values ('{note}', '{_NOTE_TENANT}', '{_NOTE_ACCOUNT}', '42', 'post-note');
            insert into conv_network_deletions (id, tenant_id, account_id, external_id,
                                                subject, kind, network_at)
                values ('{person}', '{_NOTE_TENANT}', '{_NOTE_ACCOUNT}', '42',
                        'person', 'suspended', now());
            do $check$
            begin
                if (select body from {table} where id = '{note}')
                    is distinct from 'post-note' then
                    raise exception 'person tombstone cleared the post note';
                end if;
            end
            $check$;
            insert into conv_network_deletions (id, tenant_id, account_id, external_id,
                                                subject, kind, network_at)
                values ('{content}', '{_NOTE_TENANT}', '{_NOTE_ACCOUNT}', '42',
                        'content', 'deleted', now());
            do $check$
            begin
                if (select body from {table} where id = '{note}') is distinct from '' then
                    raise exception 'content tombstone left the post note';
                end if;
            end
            $check$;
            select 'ok';
        """)
        assert result == "ok"
    finally:
        _drop_notes(spec)


def _advisory_session(sql: str) -> subprocess.Popen[bytes]:
    command = _runner()
    if command is None:
        pytest.skip("no disposable Postgres: set KAZSOCIAL_TEST_PG_CONTAINER or KAZSOCIAL_TEST_DATABASE")
    proc = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    proc.stdin.write(sql.encode("utf-8"))
    proc.stdin.close()
    proc.stdin = None  # closed: communicate() on Linux would flush it again
    return proc


def _finish_session(proc: subprocess.Popen[bytes], timeout: float) -> str:
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        raise AssertionError((err or out).decode("utf-8", "replace")[-500:]) from None
    if proc.returncode != 0:
        raise AssertionError((err or out).decode("utf-8", "replace")[-500:])
    return out.decode("utf-8", "replace")


def _lock_count(where: str) -> int:
    text = apply_sql(f"select count(*) from pg_locks where locktype = 'advisory' and {where}")
    return int(text.strip() or "0")


@pytest.mark.parametrize("network", ("place", "bluesky", "mastodon"))
def test_a_content_note_and_a_tombstone_cannot_both_commit_text(
    loaded_schema: None, network: str,
) -> None:
    """A content insert and a content tombstone overlap before either commits.

    The note insert checks the tombstone, then waits, still uncommitted.
    The tombstone runs during that wait. Both may commit. The note must
    not still hold text. The pause lock forces that order on two connections.
    """
    import time

    assert loaded_schema is None
    spec = _note_sql(network)
    table = str(spec["table"])
    pause = int(spec["pause"])
    note = "00000000-0000-7000-8000-00000000f284"
    deletion = "00000000-0000-7000-8000-00000000f285"
    _install_notes(spec)
    apply_sql(_note_org())
    holder = _advisory_session(
        f"select pg_advisory_lock({pause}); select pg_sleep(45); "
        f"select pg_advisory_unlock({pause});\n"
    )
    note_session: subprocess.Popen[bytes] | None = None
    tombstone: subprocess.Popen[bytes] | None = None
    try:
        deadline = time.time() + 15
        while _lock_count(f"classid = 0 and objid = {pause} and objsubid = 1 and granted") < 1:
            if time.time() > deadline:
                raise AssertionError("the pause lock was not taken")
            time.sleep(0.05)
        note_session = _advisory_session(
            "begin;\n"
            f"insert into {table} (id, tenant_id, account_id, external_id, body) "
            f"values ('{note}', '{_NOTE_TENANT}', '{_NOTE_ACCOUNT}', '42', 'kept');\n"
            f"select pg_advisory_lock({pause});\n"
            "commit;\n"
            "select 'note-done';\n"
        )
        deadline = time.time() + 15
        waiting = (
            f"classid = 0 and objid = {pause} and objsubid = 1 and not granted"
        )
        while _lock_count(waiting) < 1:
            if note_session.poll() is not None:
                raise AssertionError(_finish_session(note_session, 1))
            if time.time() > deadline:
                seen = apply_sql(
                    "select classid::text || ':' || objid::text || ':' || objsubid::text "
                    "|| ':' || granted::text from pg_locks where locktype = 'advisory'"
                )
                raise AssertionError(f"the note insert did not pause\n{seen}")
            time.sleep(0.05)
        tombstone = _advisory_session(
            "begin;\n"
            "insert into conv_network_deletions (id, tenant_id, account_id, external_id, "
            "subject, kind, network_at) "
            f"values ('{deletion}', '{_NOTE_TENANT}', '{_NOTE_ACCOUNT}', '42', "
            "'content', 'deleted', now());\n"
            "commit;\n"
            "select 'tombstone-done';\n"
        )
        deadline = time.time() + 15
        overlapped = False
        while time.time() < deadline:
            if _lock_count(waiting) < 1:
                raise AssertionError("the note committed before the tombstone overlapped it")
            if tombstone.poll() is not None or _lock_count(f"not granted and not ({waiting})") > 0:
                overlapped = True
                break
            time.sleep(0.05)
        if not overlapped:
            raise AssertionError("the tombstone did not run while the note was open")
        pid = apply_sql(
            "select pid from pg_locks where locktype = 'advisory' and granted "
            f"and classid = 0 and objid = {pause} and objsubid = 1"
        ).strip().splitlines()[0].strip()
        apply_sql(f"select pg_terminate_backend({pid})")
        _finish_session(note_session, 20)
        _finish_session(tombstone, 20)
        body = apply_sql(f"select body from {table} where id = '{note}'").strip()
        assert body == "", body
    finally:
        for proc in (holder, note_session, tombstone):
            if proc is not None and proc.poll() is None:
                proc.kill()
        granted = apply_sql(
            "select pid from pg_locks where locktype = 'advisory' and granted "
            f"and classid = 0 and objid = {pause} and objsubid = 1"
        )
        for pid in granted.splitlines():
            pid = pid.strip()
            if pid.isdigit():
                apply_sql(f"select pg_terminate_backend({int(pid)})")
        _drop_notes(spec)


def test_a_profile_off_is_stored_when_the_module_is_added(loaded_schema: None) -> None:
    """A profile that disables an option must leave that choice stored.

    Bluesky's mention is moved to options_off. Adding the module stores the
    row disabled, with the same origin apply records. A later addition that
    names mention does not turn it on.
    """
    import json
    from dataclasses import replace

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        add_module, apply_profile, examine, load_registered,
    )

    assert loaded_schema is None
    modules = find_modules()
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    tenant = "00000000-0000-7000-8000-0000000000e8"
    found, company = examine(loaded["profiles.company"], loaded, modules, registries)
    assert found == () and company is not None
    applied: list[str] = []
    apply_profile(
        loaded["profiles.company"], loaded, modules, registries, tenant, applied.append,
    )
    source = loaded["bluesky.profile"]
    assert "bluesky.mention" in source.options_on
    disabled = replace(
        source,
        options_on=tuple(item for item in source.options_on if item != "bluesky.mention"),
        options_off=("bluesky.mention",),
    )
    profiles = dict(loaded)
    profiles["bluesky.profile"] = disabled

    def settings_of(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        if "kazsocial_tenant_settings_json" in sql:
            return json.dumps([
                {"key": key, "value": value} for key, value in company.settings
            ])
        raise AssertionError(sql)

    first: list[str] = []
    added = add_module(
        "bluesky.network", profiles, modules, registries, tenant, first.append,
        query=settings_of, settings={}, profile_id="bluesky.profile",
    )
    assert "bluesky.mention" not in added.options_on
    assert "bluesky.deletion" in added.options_on

    def later(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return json.dumps([{
                "option_id": "bluesky.mention", "enabled": False,
                "off_cause": "organisation", "removed_with": None,
            }])
        return settings_of(sql)

    second: list[str] = []
    again = add_module(
        "bluesky.network", loaded, modules, registries, tenant, second.append,
        query=later, settings={}, profile_id="bluesky.profile",
    )
    assert "bluesky.mention" not in again.options_on
    result = _script(f"""
        insert into tenants (id, slug, name_en, name_ar)
            values ('{tenant}', 'profile-off', 'Off', 'إيقاف');
        {applied[0]}
        {first[0]}
        do $body$
        begin
            if (select enabled::text || ':' || coalesce(off_cause, '')
                from profile_options
                where tenant_id = '{tenant}' and option_id = 'bluesky.mention')
                is distinct from 'false:organisation' then
                raise exception 'profile off was not stored';
            end if;
        end
        $body$;
        {second[0]}
        do $body$
        begin
            if (select enabled::text || ':' || coalesce(off_cause, '')
                from profile_options
                where tenant_id = '{tenant}' and option_id = 'bluesky.mention')
                is distinct from 'false:organisation' then
                raise exception 'later addition turned the profile off on';
            end if;
        end
        $body$;
        select 'ok';
    """)
    assert result == "ok"



def test_the_held_option_install_read_and_start_as_an_ordinary_role(
    loaded_schema: None,
) -> None:
    """Repair 6: forced row security leaves an ordinary installer one organisation.

    Two organisations hold the option. Installed by a role that is neither
    superuser nor bypassrls, both rows must be reconciled, the read must exclude
    a held id whatever is stored, and a start must report only its own
    organisation's disagreement.
    """
    assert loaded_schema is None
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import install_rules

    installed = find_modules()
    install_sql = install_rules(registries_at_start(installed), installed)
    tenant_a = "00000000-0000-7000-8000-0000000009a1"
    tenant_b = "00000000-0000-7000-8000-0000000009a2"
    held = "x.workflow.lists.members"
    result = _script(f"""
        drop role if exists kazsocial_plain_owner;
        create role kazsocial_plain_owner nologin nosuperuser nobypassrls;
        grant usage on schema public to kazsocial_plain_owner;
        grant select, insert, update, delete on all tables in schema public to kazsocial_plain_owner;
        grant execute on all functions in schema public to kazsocial_plain_owner;
        insert into tenants (id, slug, name_en, name_ar) values
            ('{tenant_a}', 'held-a', 'Held A', 'أ'),
            ('{tenant_b}', 'held-b', 'Held B', 'ب');
        set local session_replication_role = replica;
        insert into profile_options (id, tenant_id, option_id, enabled, off_cause) values
            (gen_random_uuid(), '{tenant_a}', '{held}', true, null),
            (gen_random_uuid(), '{tenant_b}', '{held}', true, null);
        set local session_replication_role = origin;
        create temp table held_result (name text, value text);
        grant all on held_result to kazsocial_plain_owner;
        select set_config('kazsocial.tenant_id', '{tenant_a}', true);
        set local role kazsocial_plain_owner;
        {install_sql}
        reset role;
        insert into held_result
            select 'install-a', enabled::text from profile_options
            where tenant_id = '{tenant_a}' and option_id = '{held}';
        insert into held_result
            select 'install-b', enabled::text from profile_options
            where tenant_id = '{tenant_b}' and option_id = '{held}';
        set local session_replication_role = replica;
        update profile_options set enabled = true, off_cause = null
            where tenant_id = '{tenant_a}' and option_id = '{held}';
        set local session_replication_role = origin;
        set local role kazsocial_plain_owner;
        do $$
        declare
            got text;
        begin
            perform set_config('kazsocial.tenant_id', '{tenant_a}', true);
            begin
                got := kazsocial_option_enabled('{tenant_a}', '{held}')::text;
            exception when others then
                got := 'refused';
            end;
            insert into held_result values ('read-a', got);
            begin
                perform kazsocial_require_rules();
                got := 'allowed';
            exception when others then
                got := 'refused';
            end;
            insert into held_result values ('start-a', got);
            perform set_config('kazsocial.tenant_id', '{tenant_b}', true);
            begin
                got := kazsocial_option_enabled('{tenant_b}', '{held}')::text;
            exception when others then
                got := 'refused';
            end;
            insert into held_result values ('read-b', got);
            begin
                perform kazsocial_require_rules();
                got := 'allowed';
            exception when others then
                got := 'refused';
            end;
            insert into held_result values ('start-b', got);
        end $$;
        reset role;
        select string_agg(name || '=' || value, ';' order by name) from held_result;
    """)
    assert result == (
        "install-a=false;install-b=false;read-a=refused;read-b=false;"
        "start-a=refused;start-b=allowed"
    )


def _module_closure(roots: list[str], modules: tuple) -> list[str]:
    """The named modules plus every module they require, including indirect ones."""
    by_id = {module.id: module for module in modules}
    enabled: set[str] = set()
    waiting = list(roots)
    while waiting:
        module_id = waiting.pop()
        if module_id in enabled:
            continue
        enabled.add(module_id)
        module = by_id.get(module_id)
        if module is not None:
            waiting.extend(module.manifest.requires)
    return sorted(enabled)


def test_an_extra_module_without_its_inputs_is_refused(loaded_schema: None) -> None:
    """An addition that names one module must not enable another that lacks its inputs.

    The root is i18n, which ships no profile and no required input. The same
    call also names Mastodon. Mastodon's dependencies are in the list, and the
    governor settings a network needs are supplied. Mastodon's own contact
    address is not. The call is refused and Mastodon is not stored.
    """
    import sys

    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_builtin, find_modules, find_plugins
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.modules.profiles.services.profiles import (
        _installed_json, _sql_list, apply_profile, install_rules,
    )

    assert loaded_schema is None
    root = Path(__file__).resolve().parents[1] / "examples" / "mastodon"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    class _Entry:
        name = "mastodon.network"
        value = "kazsocial_mastodon_network"

    extra = find_plugins((_Entry(),))
    builtin = find_builtin()
    seen = {module.id for module in builtin}
    modules = tuple(sorted(
        (*builtin, *(item for item in extra if item.id not in seen)),
        key=lambda item: item.id,
    ))
    registries = registries_at_start(modules)
    tenant = "00000000-0000-7000-8000-0000000000e7"
    tiny = Profile(
        "profiles.onlyi18n", Bilingual("Only", "فقط"), "1", modules=("i18n",),
    )
    applied: list[str] = []
    apply_profile(tiny, {}, modules, registries, tenant, applied.append)
    present = _installed_json(modules)
    named = _sql_list(_module_closure(["i18n", "mastodon.network"], modules))
    settings = (
        '\'{"governor.circuit.default": "closed", '
        '"governor.public_approval": "required"}\'::jsonb'
    )
    supplied = (
        '\'{"governor.circuit.default": "closed", '
        '"governor.public_approval": "required", '
        '"mastodon.contact.email": "ops@example.com"}\'::jsonb'
    )
    base = find_modules()
    original = install_rules(registries_at_start(base), base)
    try:
        apply_sql(install_rules(registries, modules))
        apply_sql(f"""
            begin;
            insert into tenants (id, slug, name_en, name_ar)
                values ('{tenant}', 'extra-input', 'Extra', 'إضافية');
            {applied[0]}
            do $body$
            begin
                begin
                    perform kazsocial_add_module(
                        '{tenant}', 'i18n', {named},
                        array[]::text[], array[]::text[], {settings},
                        array[]::text[], {present}, null);
                    raise exception 'addition enabled an extra module without its inputs';
                exception
                    when others then
                        if sqlerrm like 'addition enabled%'
                           or sqlerrm not like '%mastodon.contact.email%' then
                            raise;
                        end if;
                end;
                if exists (
                    select 1 from profile_modules
                    where tenant_id = '{tenant}' and module_id = 'mastodon.network'
                ) then
                    raise exception 'extra module was stored without its input';
                end if;
                if (select enabled from profile_modules
                    where tenant_id = '{tenant}' and module_id = 'i18n')
                    is not true then
                    raise exception 'the root module was not left on';
                end if;
                perform kazsocial_add_module(
                    '{tenant}', 'i18n', {named},
                    array[]::text[], array[]::text[], {supplied},
                    array[]::text[], {present}, null);
                if (select enabled from profile_modules
                    where tenant_id = '{tenant}' and module_id = 'mastodon.network')
                    is not true then
                    raise exception 'an extra module with its input was not stored';
                end if;
            end
            $body$;
            rollback;
        """)
    finally:
        apply_sql(original)


def _run_sql(sql: str) -> tuple[int, str, str]:
    """One psql session. The return code is non-zero when the script is refused."""
    command = _runner()
    assert command is not None
    proc = subprocess.run(command, input=sql.encode("utf-8"), capture_output=True, timeout=45)
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def _lock_halves(tenant: str) -> str:
    """SQL expressions for the advisory-lock identity ``kazsocial_profile_lock`` uses."""
    return (
        f"hashtextextended('kazsocial-profile-{tenant}', 0)",
        f"((hashtextextended('kazsocial-profile-{tenant}', 0) >> 32) & 4294967295)::oid",
        f"(hashtextextended('kazsocial-profile-{tenant}', 0) & 4294967295)::oid",
    )


def test_a_deliberate_enable_cannot_skip_its_dependency(loaded_schema: None) -> None:
    """Enabling security after storage was removed must not leave security on.

    The enable is prepared while storage is on. A second connection takes the
    profile lock, turns storage off, and commits only once the enable is
    waiting on that lock. The enable then runs. Security must stay off.
    """
    from concurrent.futures import ThreadPoolExecutor

    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.ports import Profile
    from kazsocial.modules.profiles.services.profiles import apply_profile, module_choice_sql

    assert loaded_schema is None
    modules = find_modules()
    registries = registries_at_start(modules)
    tenant = "00000000-0000-7000-8000-0000000000e9"
    tiny = Profile(
        "profiles.storageonly", Bilingual("Storage", "تخزين"), "1",
        modules=("i18n", "storage"),
    )
    applied: list[str] = []
    apply_profile(tiny, {}, modules, registries, tenant, applied.append)
    enable = module_choice_sql(modules, {"i18n", "storage"}, tenant, "security", True)
    disable = module_choice_sql(modules, set(), tenant, "storage", False)
    _key, high, low = _lock_halves(tenant)
    apply_sql(
        "insert into tenants (id, slug, name_en, name_ar) "
        f"values ('{tenant}', 'enable-race', 'Enable', 'تشغيل');\n"
        f"{applied[0]}\n"
        "insert into profile_modules (id, tenant_id, module_id, enabled, kept_floors) "
        f"values (gen_random_uuid(), '{tenant}', 'security', false, false);\n"
        "create or replace function kazsocial_test_wait_for_profile_waiter(p_tenant uuid) "
        "returns void language plpgsql as $$ "
        "declare key bigint := hashtextextended('kazsocial-profile-' || p_tenant::text, 0); "
        "declare high oid := ((key >> 32) & 4294967295)::oid; "
        "declare low oid := (key & 4294967295)::oid; "
        "begin loop exit when exists ("
        "select 1 from pg_locks where locktype = 'advisory' and not granted "
        "and classid = high and objid = low and objsubid = 1); end loop; end $$;"
    )
    remover = (
        "begin;\n"
        "set local statement_timeout = '30s';\n"
        f"{disable}\n"
        f"select kazsocial_test_wait_for_profile_waiter('{tenant}');\n"
        "commit;\n"
    )
    enabler = (
        "begin;\n"
        "set local statement_timeout = '30s';\n"
        f"{enable}\n"
        "commit;\n"
    )
    wait_held = (
        "set statement_timeout = '30s';\n"
        "do $body$ declare high oid := " + high + "; declare low oid := " + low + "; begin "
        "loop exit when exists (select 1 from pg_locks where locktype = 'advisory' "
        "and granted and classid = high and objid = low and objsubid = 1); end loop; "
        "end $body$;\n"
    )
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            removing = pool.submit(_run_sql, remover)
            apply_sql(wait_held)
            enabling = pool.submit(_run_sql, enabler)
            remove_code, remove_out, remove_err = removing.result(timeout=45)
            enable_code, enable_out, enable_err = enabling.result(timeout=45)
        state = apply_sql(
            "select module_id || ':' || enabled::text from profile_modules "
            f"where tenant_id = '{tenant}' and module_id in ('security', 'storage') "
            "order by module_id"
        )
        assert remove_code == 0, (remove_err, remove_out)
        assert enable_code != 0, (enable_out, enable_err, state)
        assert "security:false" in state and "storage:false" in state, (
            state, enable_err, remove_err,
        )
        assert "security:true" not in state
    finally:
        apply_sql("drop function if exists kazsocial_test_wait_for_profile_waiter(uuid);")


def test_add_module_reports_the_committed_options(loaded_schema: None) -> None:
    """The return is the state the locked write left, both times.

    ``bluesky.fetch_new`` was enabled apart from the profile. Removal turns it
    off with the module, and the addition turns it back on. ``bluesky.mention``
    has no row, so the addition inserts it. ``bluesky.direct_message`` is the
    organisation's own off. ``bluesky.quote_in`` is unresolved. The first return
    and the second return name the same enabled options, and the second does
    not drop ``bluesky.fetch_new`` while the database keeps it on.
    """
    import sys

    from kazsocial.kernel.loader import find_builtin, find_modules, find_plugins
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import (
        add_module, apply_profile, choice_sql, examine, install_rules,
        load_registered, remove_module,
    )

    assert loaded_schema is None
    root = Path(__file__).resolve().parents[1] / "examples" / "bluesky"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    class _Entry:
        name = "bluesky.network"
        value = "kazsocial_bluesky_network"

    extra = find_plugins((_Entry(),))
    builtin = find_builtin()
    seen = {module.id for module in builtin}
    modules = tuple(sorted(
        (*builtin, *(item for item in extra if item.id not in seen)),
        key=lambda item: item.id,
    ))
    registries = registries_at_start(modules)
    loaded = load_registered(modules)
    found, company = examine(loaded["profiles.company"], loaded, modules, registries)
    assert found == () and company is not None
    tenant = "00000000-0000-7000-8000-0000000000ea"
    applied: list[str] = []
    apply_profile(
        loaded["profiles.company"], loaded, modules, registries, tenant, applied.append,
    )

    def stored_settings(sql: str) -> str:
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([
            {"key": key, "value": value} for key, value in company.settings
        ])

    prepared: list[str] = []
    add_module(
        "bluesky.network", loaded, modules, registries, tenant, prepared.append,
        query=stored_settings,
    )
    turned_on = choice_sql(registries, tenant, "bluesky.fetch_new", True)
    turned_off = choice_sql(registries, tenant, "bluesky.direct_message", False)
    removed: list[str] = []
    remove_module("bluesky.network", modules, registries, tenant, removed.append)
    base = find_modules()
    original = install_rules(registries_at_start(base), base)

    def live(sql: str) -> str:
        return apply_sql(sql).strip()

    try:
        apply_sql(install_rules(registries, modules))
        apply_sql(
            "insert into tenants (id, slug, name_en, name_ar) "
            f"values ('{tenant}', 'committed-options', 'Committed', 'مثبت');\n"
            f"{applied[0]}\n{prepared[0]}\n{turned_on}\n{turned_off}\n{removed[0]}\n"
            "update profile_options set enabled = false, off_cause = 'unresolved', "
            f"removed_with = 'bluesky.network' where tenant_id = '{tenant}' "
            "and option_id = 'bluesky.quote_in';\n"
            f"delete from profile_options where tenant_id = '{tenant}' "
            "and option_id = 'bluesky.mention';\n"
        )

        def run(sql: str) -> str:
            return apply_sql(sql).strip()

        first = add_module(
            "bluesky.network", loaded, modules, registries, tenant, run, query=live,
        )
        assert "bluesky.fetch_new" in first.stored_options
        assert "bluesky.mention" in first.stored_options
        assert "bluesky.deletion" in first.stored_options
        assert "bluesky.direct_message" not in first.stored_options
        assert "bluesky.quote_in" in first.unresolved
        assert "bluesky.quote_in" not in first.stored_options
        second = add_module(
            "bluesky.network", loaded, modules, registries, tenant, run, query=live,
        )
        assert "bluesky.fetch_new" in second.stored_options
        assert "bluesky.mention" in second.stored_options
        assert "bluesky.deletion" in second.stored_options
        assert "bluesky.direct_message" not in second.stored_options
        assert "bluesky.quote_in" in second.unresolved
        assert "bluesky.quote_in" not in second.stored_options
        kept = apply_sql(
            "select enabled::text from profile_options "
            f"where tenant_id = '{tenant}' and option_id = 'bluesky.fetch_new'"
        ).strip()
        assert kept == "true"
    finally:
        apply_sql(original)
