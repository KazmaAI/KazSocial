"""Sending an invitation again, changing a member and refusing a request: fakes only."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import ConfigError, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.paging import PageOf
from kazsocial.modules.privacy.ports import DsrStatus
from kazsocial.modules.privacy.services.subjects import DataSubjectService
from kazsocial.modules.tenancy.ports import InvitationKind, InvitationStatus
from kazsocial.modules.tenancy.services.members import MemberService
from test_start import run
from test_web_api_2 import CTX


class Members:
    def __init__(self, status=InvitationStatus.PENDING) -> None:
        self.done: list = []
        self.old = SimpleNamespace(
            id=uuid4(), kind=InvitationKind.EMAIL, status=status, role_keys=("viewer",),
            email="new@example.test", workspace_id=None)

    async def list_invitations(self, ctx, page):
        return PageOf((self.old,), None)

    async def create_invitation(self, ctx, request, invited_by):
        self.done.append("made")
        return SimpleNamespace(email=request.email), "made-up-token"

    async def set_invitation_status(self, ctx, invitation_id, status):
        self.done.append(status)


class Mail:
    async def invitation(self, email, token, locale, message):
        self.sent = (email, token)


def test_an_invitation_sent_again_ends_the_old_link() -> None:
    members, mail = Members(), Mail()

    async def scenario() -> None:
        service = MemberService(members, None, None, mail)
        await service.resend_invitation(CTX, members.old.id)
        assert members.done == ["made", InvitationStatus.REVOKED]
        assert mail.sent == ("new@example.test", "made-up-token")
        with pytest.raises(PolicyRefused):
            await service.resend_invitation(CTX, uuid4())

    run(scenario())


def test_a_used_invitation_is_not_sent_again() -> None:
    members = Members(InvitationStatus.ACCEPTED)

    async def scenario() -> None:
        with pytest.raises(PolicyRefused):
            await MemberService(members, None, None, Mail()).resend_invitation(CTX, members.old.id)
        assert members.done == []

    run(scenario())


def test_only_the_name_and_kind_of_a_member_change() -> None:
    async def scenario() -> None:
        with pytest.raises(ConfigError):
            await MemberService(Members(), None, None).change_member(
                CTX, uuid4(), {"org_unit_id": "x"})

    run(scenario())


def test_a_closed_request_is_not_refused() -> None:
    class Store:
        async def get_dsr(self, ctx, dsr_id):
            return SimpleNamespace(status=DsrStatus.COMPLETED)

        async def update_dsr(self, ctx, dsr_id, status, *, outcome=""):
            raise AssertionError("nothing is written")

    async def scenario() -> None:
        service = DataSubjectService.__new__(DataSubjectService)
        service._store = Store()
        ctx = SimpleNamespace(require=lambda permission: None)
        with pytest.raises(RefusedBeforeEffect):
            await service.refuse(ctx, uuid4(), reason="made up")

    run(scenario())
