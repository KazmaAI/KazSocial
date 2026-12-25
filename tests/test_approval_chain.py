"""An approval that nobody answers moves to the next person, once.

The chain, the desk's earlier card, the bell and the policy history. Time never
approves. Quiet hours and a suspended organisation wait. A rejection or an
expiry, a request to delete a post included, tells its maker once.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import threading
from uuid import UUID, uuid4

import pytest

from kazsocial.api.handlers import HANDLERS
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.channels.notifiers.store_postgres import PostgresNotificationStore
from kazsocial.modules.channels.services.desk import closing_words
from kazsocial.modules.channels.services.notifications import NotificationService
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.flows.services.loop import FlowService
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresApprovalStore
from kazsocial.modules.governor.ports import (
    ApprovalMode, ApprovalPolicy, ApprovalPolicyId, ApprovalStep, ApproverKind, ApproverRef,
    ExpiryAction,
)
from kazsocial.modules.governor.services.policies import ApprovalPolicyService
from test_schema_postgres import require_test_database
from test_start import MemoryVault, _as_role, _conninfo, _wait_and_create, run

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
_REF = "secret://00000000-0000-7000-8000-0000000000c1"
_APP_REF = "secret://00000000-0000-7000-8000-0000000000c2"
_POST = "the secret post words"


def _bridge(container: str) -> int:
    """A loopback port into the container's Postgres. No new container."""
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
    yield type("Ready", (), {"migrator": migrator, "app": app, "started": started, "dsn": database})()


def _sql(ready, statement: str) -> str:
    return run(ready.migrator.fetch_text(statement))


def _exec(ready, statement: str) -> None:
    run(ready.migrator.execute(statement))


class _Org:
    def __init__(self, tenant, workspace, maker, ada, bo, role, label) -> None:
        self.tenant, self.workspace = tenant, workspace
        self.maker, self.ada, self.bo, self.role, self.label = maker, ada, bo, role, label


def _org(ready, label: str, *, locale: str = "ar") -> _Org:
    tenant, workspace = uuid4(), uuid4()
    maker, ada, bo = uuid4(), uuid4(), uuid4()
    role = uuid4()
    _exec(ready, (
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'chain-{label}', 'Chain', 'سلسلة', 'company')"
    ))
    _exec(ready, (
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'home', 'Home', 'البيت')"
    ))
    for member, name in ((maker, "maker"), (ada, "ada"), (bo, "bo")):
        user = uuid4()
        _exec(ready, (
            "insert into users (id, email, email_folded, display_name) values "
            f"('{user}', '{name}-{label}@chain.test', '{name}-{label}@chain.test', '{name}')"
        ))
        _exec(ready, (
            "insert into members (id, tenant_id, user_id, status, display_name) values "
            f"('{member}', '{tenant}', '{user}', 'active', '{name}')"
        ))
    _exec(ready, (
        "insert into member_preferences (id, tenant_id, member_id, locale) values "
        f"('{uuid4()}', '{tenant}', '{maker}', '{locale}')"
    ))
    ada_role = uuid4()
    for found, key, title in ((ada_role, f"ada-{label}", "Ada"), (role, f"desk-{label}", "Desk")):
        _exec(ready, (
            "insert into roles (id, tenant_id, key, name_en, name_ar) values "
            f"('{found}', '{tenant}', '{key}', '{title}', '{title}')"
        ))
        _exec(ready, (
            "insert into role_permissions (id, tenant_id, role_id, permission) values "
            f"('{uuid4()}', '{tenant}', '{found}', 'approval.decide')"
        ))
    _exec(ready, (
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{uuid4()}', '{tenant}', '{ada}', '{ada_role}', 'tenant')"
    ))
    _exec(ready, (
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{uuid4()}', '{tenant}', '{bo}', '{role}', 'tenant')"
    ))
    return _Org(tenant, workspace, maker, ada, bo, role, label)


def _policy(ready, org: _Org, steps, *, ending: str = "expire") -> UUID:
    policy = uuid4()
    minutes = 30
    _exec(ready, (
        "insert into approval_policies (id, tenant_id, workspace_id, action, name, "
        "required_approvals, expires_after_s, on_expiry) values "
        f"('{policy}', '{org.tenant}', '{org.workspace}', 'conversations.reply', 'Desk chain', "
        f"1, {minutes * 60}, '{ending}')"
    ))
    for position, (kind, ref) in enumerate(steps):
        _exec(ready, (
            "insert into approval_policy_steps (id, tenant_id, policy_id, position, "
            "approver_kind, approver_id, within_minutes) values "
            f"('{uuid4()}', '{org.tenant}', '{policy}', {position}, '{kind}', '{ref}', {minutes})"
        ))
    return policy


def _request(ready, org: _Org, policy: UUID, *, action: str = "conversations.reply",
             due: bool = True) -> UUID:
    request = uuid4()
    when = "now() - interval '1 minute'" if due else "now() + interval '1 hour'"
    _exec(ready, (
        "insert into approval_requests (id, tenant_id, policy_id, workspace_id, subject_type, "
        "subject_id, requested_by_kind, requested_by, status, required_approvals, expires_at, "
        "summary, subject_digest, action) values ("
        f"'{request}', '{org.tenant}', '{policy}', '{org.workspace}', 'action', '{uuid4()}', "
        f"'member', '{org.maker}', 'pending', 1, {when}, '{_POST}', 'digest-1', '{action}')"
    ))
    return request


def _advance(ready, org: _Org) -> str:
    return _sql(ready, f"select count(*) from kazsocial_advance_approval_chain('{org.tenant}')")


def _ctx(org: _Org, member: UUID, *rights: str) -> Context:
    return Context(
        tenant_id=TenantId(org.tenant), actor=Actor(ActorKind.MEMBER, member),
        trace_id="chain", permissions=frozenset(rights),
    )


def test_the_earlier_card_says_the_request_was_passed_on() -> None:
    words = closing_words("passed_on")
    assert "next person" in words
    assert "الشخص التالي" in words


def test_history_is_a_page_for_people_who_may_see_policies() -> None:
    handler = HANDLERS[("GET", "/v1/approval-policies/{id}/history")]
    assert handler.asks == ("approval.view",)
    page = open("src/kazsocial/ui/web/pages/policies.js", encoding="utf-8").read()
    assert "/v1/approval-policies/${policy.id}/history" in page


def test_two_workers_ask_the_next_person_once(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    policy = _policy(ready, org, (("member", org.ada), ("member", org.bo)))
    request = _request(ready, org, policy)

    async def once(dsn: str, looked: asyncio.Event, other: asyncio.Event) -> int:
        import psycopg

        conn = await psycopg.AsyncConnection.connect(dsn)
        try:
            async with conn.transaction():
                await conn.execute("set local lock_timeout = '3s'")
                row = await (await conn.execute(
                    "select count(*) from kazsocial_advance_approval_chain(%s)", (org.tenant,),
                )).fetchone()
                # Neither ends before the other has looked: they do overlap.
                looked.set()
                await asyncio.wait_for(other.wait(), 20)
                return int(row[0])
        finally:
            await conn.close()

    async def both() -> None:
        one, two = asyncio.Event(), asyncio.Event()
        first, second = await asyncio.gather(
            once(ready.dsn, one, two), once(ready.dsn, two, one))
        assert sorted((first, second)) == [0, 1]

    run(both())
    assert _sql(ready, f"select step_index::text from approval_requests where id = '{request}'") == "1"
    assert _sql(
        ready,
        "select kazsocial_member_may_review"
        f"('{org.tenant}', '{org.ada}', '{request}')::text",
    ) == "false"
    assert _sql(
        ready,
        "select kazsocial_member_may_review"
        f"('{org.tenant}', '{org.bo}', '{request}')::text",
    ) == "true"
    assert _sql(
        ready,
        "select kazsocial_request_closing"
        f"('{org.tenant}', '{request}', '{org.ada}')",
    ) == "passed_on"
    async def ask() -> None:
        seen: list = []

        async def record(ctx, rows) -> None:
            seen.append(rows)

        flow = FlowService(PostgresFlowStore({"database": ready.app}))
        flow.on_approval_move = record
        await flow.advance_approvals(_ctx(org, org.maker))
        await flow.advance_approvals(_ctx(org, org.maker))
        asked = [row for batch in seen for row in batch if row["kind"] == "ask"]
        assert len(asked) == 1
        assert str(asked[0]["member_id"]) == str(org.bo)
        notices = NotificationService(
            PostgresNotificationStore({"database": ready.app}), {}, None, None,
        )
        await notices.tell_approval(_ctx(org, org.maker), asked)
        await notices.tell_approval(_ctx(org, org.maker), asked)

    run(ask())
    assert _sql(
        ready,
        "select count(*)::text from notifications "
        f"where tenant_id = '{org.tenant}' and member_id = '{org.bo}'",
    ) == "1"


def test_the_earlier_person_is_late_and_the_first_decision_counts(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    cy = uuid4()
    user = uuid4()
    _exec(ready, (
        "insert into users (id, email, email_folded, display_name) values "
        f"('{user}', 'cy-{org.tenant}@chain.test', 'cy-{org.tenant}@chain.test', 'cy')"
    ))
    _exec(ready, (
        "insert into members (id, tenant_id, user_id, status, display_name) values "
        f"('{cy}', '{org.tenant}', '{user}', 'active', 'cy')"
    ))
    _exec(ready, (
        "insert into member_roles (id, tenant_id, member_id, role_id, scope_kind) values "
        f"('{uuid4()}', '{org.tenant}', '{cy}', '{org.role}', 'tenant')"
    ))
    policy = _policy(ready, org, (("member", org.ada), ("role", org.role)))
    request = _request(ready, org, policy)
    assert _advance(ready, org) == "2"
    with pytest.raises(Exception, match="may not approve"):
        _exec(ready, (
            "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, "
            "channel, subject_digest) values "
            f"('{uuid4()}', '{org.tenant}', '{request}', '{org.ada}', 'approve', 'web', 'digest-1')"
        ))
    _exec(ready, (
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, "
        "channel, subject_digest) values "
        f"('{uuid4()}', '{org.tenant}', '{request}', '{org.bo}', 'approve', 'web', 'digest-1')"
    ))
    assert _sql(ready, f"select status from approval_requests where id = '{request}'") == "approved"
    with pytest.raises(Exception, match="closed"):
        _exec(ready, (
            "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, "
            "channel, subject_digest) values "
            f"('{uuid4()}', '{org.tenant}', '{request}', '{cy}', 'approve', 'web', 'digest-1')"
        ))


def test_a_finished_chain_expires_or_waits_and_time_never_approves(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    expired = _request(ready, org, _policy(ready, org, (("member", org.ada),), ending="expire"))
    assert _advance(ready, org) == "0"
    assert _sql(ready, f"select status from approval_requests where id = '{expired}'") == "expired"
    waiting = _request(ready, org, _policy(ready, org, (("member", org.bo),), ending="wait"))
    assert _advance(ready, org) == "0"
    assert _sql(
        ready,
        f"select status || ' ' || coalesce(expires_at::text, 'open') "
        f"from approval_requests where id = '{waiting}'",
    ).startswith("pending open")


def test_quiet_hours_and_a_suspended_organisation_wait(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    request = _request(ready, org, _policy(ready, org, (("member", org.ada), ("member", org.bo))))
    _exec(ready, (
        "insert into quiet_hours (id, tenant_id, workspace_id, timezone, weekdays, "
        "starts_at_local, ends_at_local) values "
        f"('{uuid4()}', '{org.tenant}', '{org.workspace}', 'UTC', '{{0,1,2,3,4,5,6}}', "
        "'00:00', '23:59:59')"
    ))
    assert _advance(ready, org) == "0"
    assert _sql(ready, f"select step_index::text from approval_requests where id = '{request}'") == "0"
    _exec(ready, f"update quiet_hours set archived = true where tenant_id = '{org.tenant}'")
    _exec(ready, f"update tenants set status = 'suspended' where id = '{org.tenant}'")
    assert _advance(ready, org) == "0"
    _exec(ready, f"update tenants set status = 'active' where id = '{org.tenant}'")
    assert _advance(ready, org) == "1"
    assert _sql(ready, f"select step_index::text from approval_requests where id = '{request}'") == "1"


def test_a_rejection_and_an_expiry_tell_the_maker_once(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    policy = _policy(ready, org, (("member", org.ada),))
    rejected = _request(ready, org, policy, due=False)
    _exec(ready, (
        "insert into approval_decisions (id, tenant_id, request_id, decided_by, decision, "
        "channel, comment, subject_digest) values "
        f"('{uuid4()}', '{org.tenant}', '{rejected}', '{org.ada}', 'reject', 'web', "
        "'because it is late', 'digest-1')"
    ))
    deleted = _request(
        ready, org, policy, action="conversations.delete", due=True,
    )
    # A delete with no chain still expires by the old clock, and is told too.
    _exec(ready, f"delete from approval_policy_steps where policy_id = '{policy}'")
    _exec(ready, f"select kazsocial_expire_due_approvals('{org.tenant}')")

    async def tell() -> None:
        import psycopg

        conn = await psycopg.AsyncConnection.connect(ready.dsn)
        try:
            rows = await (await conn.execute(
                "select request_id, step_index, kind, member_id, locale, reason_en, reason_ar "
                "from kazsocial_claim_approval_closures(%s) order by kind",
                (org.tenant,),
            )).fetchall()
            await conn.commit()
        finally:
            await conn.close()
        notices = NotificationService(
            PostgresNotificationStore({"database": ready.app}), {}, None, None,
        )
        shaped = [
            {"request_id": row[0], "step_index": row[1], "kind": row[2], "member_id": row[3],
             "locale": row[4], "reason_en": row[5], "reason_ar": row[6]}
            for row in rows
        ]
        await notices.tell_approval(_ctx(org, org.maker), shaped)
        await notices.tell_approval(_ctx(org, org.maker), shaped)

    run(tell())
    body = _sql(
        ready,
        "select string_agg(event_type || '|' || locale || '|' || coalesce(body_ar, '') "
        "|| '|' || coalesce(body_en, ''), ' || ' order by event_type) "
        "from notifications "
        f"where tenant_id = '{org.tenant}' and member_id = '{org.maker}'",
    )
    assert body.count("ar") >= 1
    assert "because it is late" in body or "انتهى وقت البت" in body
    assert _POST not in body
    assert _sql(
        ready,
        "select count(*)::text from notifications "
        f"where tenant_id = '{org.tenant}' and member_id = '{org.maker}'",
    ) == "2"
    assert _sql(ready, f"select status from approval_requests where id = '{deleted}'") == "expired"


def test_a_policy_keeps_who_changed_it_and_no_message(ready) -> None:
    org = _org(ready, uuid4().hex[:8])
    service = ApprovalPolicyService(
        PostgresApprovalStore({"database": ready.app}), ready.started.registries,
    )
    ctx = _ctx(org, org.ada, "approval_policy.manage", "approval.view")
    bare = _ctx(org, org.ada)
    policy = ApprovalPolicy(
        id=ApprovalPolicyId(new_id()), name="Desk chain",
        action_types=frozenset({"conversations.reply"}), mode=ApprovalMode.SEQUENTIAL,
        steps=(
            ApprovalStep((ApproverRef(ApproverKind.MEMBER, str(org.ada)),), 1, 15),
            ApprovalStep((ApproverRef(ApproverKind.ROLE, f"desk-{org.label}"),), 1, 20),
        ),
        on_expiry=ExpiryAction.ESCALATE,
    )

    async def save_real() -> None:
        with pytest.raises(NotPermitted):
            await service.history(bare, policy.id)
        await service.save_policy(ctx, policy)
        changed = ApprovalPolicy(
            id=policy.id, name="Desk chain", action_types=policy.action_types,
            mode=ApprovalMode.SEQUENTIAL,
            steps=(
                ApprovalStep((ApproverRef(ApproverKind.MEMBER, str(org.ada)),), 1, 10),
                policy.steps[1],
            ),
            on_expiry=ExpiryAction.ESCALATE,
        )
        await service.save_policy(ctx, changed)
        found = await service.history(ctx, policy.id)
        assert [item.steps[0].minutes for item in found] == [15, 10]
        assert found[0].who == "ada"
        assert found[1].changed_at >= found[0].changed_at

    run(save_real())
    raw = _sql(
        ready,
        "select string_agg(snapshot::text, ' ') from approval_policy_changes "
        f"where policy_id = '{policy.id}'",
    )
    assert _POST not in raw
    assert "secret" not in raw
