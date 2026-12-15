"""The migrations apply, in discover() order, on a real Postgres with pgvector.

The test skips when no disposable database is named. Set
``KAZMAX_TEST_PG_CONTAINER`` to a Postgres container (the ``pgvector`` image)
or ``KAZMAX_TEST_PSQL`` to a ``psql`` command that connects to one. Agents run
this before every commit (docs/09-progress.md).
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from kazmax.modules.storage.services.migrations import discover

_RESET = "drop schema if exists public cascade; create schema public;\n"


def _runner() -> list[str] | None:
    """The command that runs one SQL script on the disposable database, or None."""
    container = os.environ.get("KAZMAX_TEST_PG_CONTAINER")
    if container:
        return ["docker", "exec", "-i", container, "psql", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", "-d", "kazmax", "-q", "-t", "-A"]
    psql = os.environ.get("KAZMAX_TEST_PSQL")
    if psql:
        return psql.split()
    if shutil.which("psql") and os.environ.get("KAZMAX_TEST_DATABASE"):
        return ["psql", os.environ["KAZMAX_TEST_DATABASE"], "-v", "ON_ERROR_STOP=1", "-q", "-t", "-A"]
    return None


def apply_sql(sql: str) -> str:
    """Run *sql* on the disposable database. Skip the test when none is configured."""
    command = _runner()
    if command is None:
        pytest.skip("no disposable Postgres: set KAZMAX_TEST_PG_CONTAINER or KAZMAX_TEST_DATABASE")
    proc = subprocess.run(command, input=sql.encode("utf-8"), capture_output=True)
    err = proc.stderr.decode("utf-8", "replace")
    out = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise AssertionError((err or out)[-4000:])
    return out


def fresh_schema() -> None:
    """An empty public schema on the disposable database."""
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
               '|policy:archived:policy_deleted:automatic'
            then
                raise exception 'flows after delete: %', got;
            end if;
            if exists (select 1 from conv_people where id = '00000000-0000-7000-8000-000000000013') then
                raise exception 'the person row is still there';
            end if;
            begin
                update flows set status = 'active', stopped = ''
                    where id = '00000000-0000-7000-8000-000000000021';
                raise exception 'the person flow became active for anyone';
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
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, interaction_id)
            values
            ('00000000-0000-7000-8000-000000000041', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.notify', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016'),
            ('00000000-0000-7000-8000-000000000042', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.tag', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016'),
            ('00000000-0000-7000-8000-000000000043', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.handoff', 'done', 'unknown',
             '00000000-0000-7000-8000-000000000016'),
            ('00000000-0000-7000-8000-000000000044', '00000000-0000-7000-8000-000000000010',
             '00000000-0000-7000-8000-000000000031', 'flows.draft', 'done', 'task',
             '00000000-0000-7000-8000-000000000016');
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, interaction_id)
            values ('00000000-0000-7000-8000-000000000045', '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000031', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016');
        do $$
        begin
            begin
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, interaction_id)
                    values ('00000000-0000-7000-8000-000000000046',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000031', 'flows.send_private', 'queued',
                            'question', '00000000-0000-7000-8000-000000000016');
                raise exception 'a second reply was stored';
            exception when unique_violation then
                null;
            end;
            begin
                update flow_runs set action_id = 'flows.answer'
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
        insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, interaction_id)
            values ('00000000-0000-7000-8000-000000000052',
                    '00000000-0000-7000-8000-000000000010',
                    '00000000-0000-7000-8000-000000000051', 'flows.answer', 'done', 'question',
                    '00000000-0000-7000-8000-000000000016');
        delete from flows where id = '00000000-0000-7000-8000-000000000051';
        do $$
        begin
            begin
                insert into flows (id, tenant_id, name, trigger_id, action_id, approval)
                    values ('00000000-0000-7000-8000-000000000053',
                            '00000000-0000-7000-8000-000000000010', 'again', 'flows.interaction',
                            'flows.answer', 'automatic');
                insert into flow_runs (id, tenant_id, flow_id, action_id, status, ask_kind, interaction_id)
                    values ('00000000-0000-7000-8000-000000000054',
                            '00000000-0000-7000-8000-000000000010',
                            '00000000-0000-7000-8000-000000000053', 'flows.answer', 'done', 'question',
                            '00000000-0000-7000-8000-000000000016');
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
    from kazmax.kernel.loader import find_builtin
    from kazmax.kernel.registry import RegistryKind, build_registries
    from kazmax.modules.agent.services.limits import unregistered_trigger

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
    from kazmax.modules.analytics.kinds import METRICS
    from kazmax.modules.analytics.ports import Metric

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
        end $$;
        select count(*)::text from flows where name = 'closed-policy';
    """)
    assert result == "1"

