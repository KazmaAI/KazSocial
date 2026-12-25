"""Approvals, X accounts, the stop switch and the web's reads: fakes only, no
socket, no database. Every name and id here is made up."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.api.reads import Reads
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, DeliveryUnknown, PolicyRefused
from kazsocial.kernel.options import Status
from kazsocial.modules.channels.services.service import ChannelService
from kazsocial.modules.governor.ports import (
    DecisionKind, DecisionSurface, KillScope, KillSwitch, RequestStatus, RiskLevel,
)
from kazsocial.modules.governor.services.kill_switch import KillSwitchService
from kazsocial.modules.governor.services.service import ApprovalService
from kazsocial.modules.networks.x.ports import XAccountStatus
from kazsocial.modules.networks.x.services.accounts import XAccountService
from kazsocial.options.registry import by_id
from test_start import run
from test_web_api import MEMBER, TENANT, _app, _call

CTX = Context(TENANT, Actor(ActorKind.MEMBER, MEMBER), "test-trace")


class Database:
    """Runs the work; ``execute`` of an audit line may fail."""

    def __init__(self, *, row=None, audit_fails: bool = False) -> None:
        self.row, self.audit_fails, self.written = row, audit_fails, []

    async def transaction(self, ctx, work):
        return await work(self)

    async def fetch_one(self, sql, params=()):
        return self.row

    async def fetch_value(self, sql, params=()):
        return True

    async def execute(self, sql, params=()):
        if self.audit_fails and "kazsocial_audit_append" in sql:
            raise RuntimeError("made-up failure")
        self.written.append(sql)


class Switches:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def engage(self, ctx, scope, reason, *, scope_id=None, action=None):
        self.calls.append("engage")
        return KillSwitch(uuid4(), scope, True, reason, None, datetime.now(timezone.utc))

    async def release(self, ctx, switch_id, reason):
        self.calls.append("release")


def test_stopping_works_when_the_audit_line_fails_and_releasing_does_not() -> None:
    async def scenario() -> None:
        switches = Switches()
        service = KillSwitchService(
            switches, Database(row={"scope": "tenant", "scope_id": None}, audit_fails=True))
        assert (await service.engage(CTX, KillScope.TENANT, "made up")).engaged
        with pytest.raises(RuntimeError):
            await service.release(CTX, uuid4(), "made up")
        assert switches.calls == ["engage"]

    run(scenario())


class Records:
    def __init__(self) -> None:
        self.states: list = []

    async def get_account(self, ctx, account_id):
        return SimpleNamespace(id=account_id)

    async def set_account_status(self, ctx, account_id, status, detail=""):
        self.states.append(status)

    async def current_token(self, ctx, account_id, kind):
        return object()


class SilentX:
    def __init__(self, records) -> None:
        self.records = records

    async def oauth2_revoke(self, ctx, account_id):
        assert self.records.states == [XAccountStatus.DISCONNECTED]  # closed before X is asked
        self.records.states.append(XAccountStatus.NEEDS_REAUTH)  # as the adapter does
        raise DeliveryUnknown("made up")


def test_a_silent_x_leaves_the_account_closed_and_the_revocation_unknown() -> None:
    async def scenario() -> None:
        records = Records()
        service = XAccountService(SilentX(records), None, records, None, None, None, None)
        found = await service.disconnect(CTX, uuid4())
        assert found == {"revocation": "unknown", "subscription": "not_removed"}
        assert records.states[-1] is XAccountStatus.DISCONNECTED

    run(scenario())


def test_words_that_changed_since_they_were_seen_are_not_approved() -> None:
    async def scenario() -> None:
        row = {"draft_id": uuid4(), "draft_version": 2}
        database = Database(row=row)
        service = ApprovalService(None, None, None, {}, database=database, drafts=object())
        for seen in (1, None):
            with pytest.raises(PolicyRefused) as refused:
                await service.decide(
                    CTX, uuid4(), DecisionKind.APPROVE, DecisionSurface.WEB, seen_version=seen)
            assert refused.value.policy_id == "approval.version"
        assert database.written == []

    run(scenario())


def _found(request_id):
    return SimpleNamespace(
        id=request_id, action="x.post", status=RequestStatus.APPROVED, summary="made up",
        risk=RiskLevel.HIGH, workspace_id=None, account_id=None, requested_by=None,
        created_at=datetime.now(timezone.utc), expires_at=None, subject_id=uuid4())


class Approvals:
    def __init__(self) -> None:
        self.decided: list = []
        self.revised: list = []

    async def read(self, ctx, request_id):
        return SimpleNamespace(current_version=3)

    async def decide(self, ctx, request_id, kind, surface, comment="", *, seen_version=None,
                     own_words=None):
        self.decided.append((kind, surface, seen_version))
        return _found(request_id)

    async def revise(self, ctx, draft_id, text, *, expected_version):
        self.revised.append((text, expected_version))
        return expected_version + 1


def test_a_web_approval_needs_the_drafts_version_in_if_match() -> None:
    async def scenario() -> None:
        approvals = Approvals()
        app = _app(approvals=approvals)
        path = f"/v1/approval-requests/{uuid4()}/approve"
        for number, headers in enumerate(([], [("if-match", '"2"')], [("if-match", '"3"')])):
            status, _, _ = await _call(
                app, "POST", path, {}, headers=[("idempotency-key", f"made-up-{number}"), *headers])
            assert status == (200 if number == 2 else 412)
        assert approvals.decided == [(DecisionKind.APPROVE, DecisionSurface.WEB, 3)]

    run(scenario())


def test_the_web_never_reads_or_edits_a_draft_without_the_right() -> None:
    """The draft service asks the right; without it the draft is not stored."""
    touched: list = []

    class Drafts:
        async def get(self, ctx, draft_id):
            raise ConfigError("The draft is not stored. غير مخزن: draft.")

        async def versions(self, ctx, draft_id):
            touched.append("read")

        async def edit(self, ctx, version):
            touched.append("edit")

    class Approvals:
        async def revise(self, ctx, draft_id, text, *, expected_version):
            touched.append("revise")

    async def scenario() -> None:
        app = _app(drafts=Drafts(), approvals=Approvals())
        path = f"/v1/drafts/{uuid4()}"
        status, _, body = await _call(app, "GET", path)
        assert status == 404 and "versions" not in body
        status, _, _ = await _call(
            app, "PATCH", path, {"text": "made up", "language": "en"},
            headers=[("if-match", '"1-drafting"')])
        assert status == 404 and touched == []

    run(scenario())


def test_a_refused_connection_destroys_only_the_new_secrets() -> None:
    old = "secret://00000000-0000-0000-0000-000000000001"
    new = "secret://00000000-0000-0000-0000-000000000002"
    deleted, saved = [], []

    class Vault:
        async def delete(self, ctx, ref):
            deleted.append(str(ref.id))

    class Store:
        async def update_connection(self, ctx, connection):
            saved.append(connection)

    async def scenario() -> None:
        from kazsocial.modules.channels.ports import ChannelConnection

        stored = ChannelConnection(
            id=uuid4(), kind="telegram", name="made up", adapter="made.up",
            secret_refs={"token": old})
        draft = ChannelConnection(
            id=stored.id, kind="telegram", name="made up", adapter="made.up",
            secret_refs={"token": old, "webhook_secret": new})
        service = ChannelService.__new__(ChannelService)
        service.secrets, service.store = Vault(), Store()
        await service._drop_secrets(CTX, draft, stored)
        assert deleted == ["00000000-0000-0000-0000-000000000002"]
        assert saved[0].secret_refs == {"token": old}

    run(scenario())


def test_what_is_wired_says_so() -> None:
    options = by_id()
    for option_id in (
        "approvals.queue", "approvals.read", "approvals.decide", "approvals.edit",
        "approvals.kill_switch.engage", "approvals.kill_switch.release",
        "approvals.kill_switch.status", "x.account.connect", "x.account.connect_complete",
        "x.account.disconnect", "x.account.list", "x.account.get", "notify.mark_read",
    ):
        assert options[option_id].status is Status.WIRED, option_id
    for option_id in ("x.account.move", "x.account.default", "approvals.edit_before_approve"):
        assert options[option_id].status is Status.STUB, option_id
