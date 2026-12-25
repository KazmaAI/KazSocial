"""Staff accounts: roles, members and invitations. Real Postgres, both database roles.

Every name and address here is made up.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.kernel.paging import PageRequest
from kazsocial.modules.tenancy.ports import (
    InvitationKind,
    InvitationRequest,
    InvitationStatus,
    MemberKind,
    MemberStatus,
    Scope,
    ScopeKind,
)
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_setup_calls import _actions, _as, _grant, _member, _organisation, _stores, _system
from test_start import run


async def _proved(s, address: str):
    """The invited account, with its address proved as a reset link would."""
    user = await s.users.find_by_email(address)
    return await s.users.update_user(user.id, {"email_verified": True})


def _email() -> str:
    return f"i-{uuid4().hex[:12]}@example.test"


async def _invite(s, admin, **more):
    address = more.pop("email", None) or _email()
    request = InvitationRequest(
        kind=more.pop("kind", InvitationKind.EMAIL),
        role_keys=more.pop("role_keys", ("viewer",)), email=address, **more,
    )
    invitation, token = await s.members.create_invitation(admin, request, admin.actor.id)
    return address, invitation, token


def test_a_custom_role_is_changed_and_deleted_only_when_nobody_holds_it(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        role = await s.roles.create_role(
            owner, "greeter", Bilingual("Greeter", "المرحّب"), frozenset({"draft.view"}))
        changed = await s.roles.update_role(
            owner, role.id, title=Bilingual("Host", "المضيف"),
            permissions=frozenset({"draft.view", "post.view"}))
        assert changed.title.en == "Host"
        assert changed.permissions == {"draft.view", "post.view"}
        member = await _member(s, owner)
        grant = await _grant(s, owner, member.id, role.id)
        assert [g.id for g in await s.roles.grants_on(ctx, Scope(ScopeKind.TENANT))
                if g.role_id == role.id] == [grant.id]
        with pytest.raises(PolicyRefused):
            await s.roles.delete_role(owner, role.id)
        await s.roles.revoke(owner, grant.id)
        await s.roles.delete_role(owner, role.id)
        assert await s.roles.role_by_key(ctx, "greeter") is None
        assert {"role.updated", "role.deleted"} <= set(await _actions(ready, ctx))

    run(scenario())


def test_built_in_roles_are_fixed_and_nobody_adds_a_right_they_lack(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        viewer = await s.roles.role_by_key(ctx, "viewer")
        with pytest.raises(PolicyRefused):
            await s.roles.update_role(owner, viewer.id, permissions=frozenset({"draft.view"}))
        with pytest.raises(PolicyRefused):
            await s.roles.delete_role(owner, viewer.id)
        keeper = await s.roles.create_role(
            owner, "keeper", Bilingual("Keeper", "الحافظ"),
            frozenset({"role.manage", "draft.view"}))
        plain = await _member(s, owner, "keeper")
        with pytest.raises(NotPermitted):
            await s.roles.update_role(
                _as(ctx, plain.id), keeper.id,
                permissions=frozenset({"role.manage", "draft.view", "member.remove"}))
        with pytest.raises(NotPermitted):
            await s.roles.update_role(ctx, keeper.id, permissions=frozenset({"draft.view"}))

    run(scenario())


def test_a_member_is_changed_only_by_one_who_may(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        member = await _member(s, owner)
        changed = await s.members.update_member(
            owner, member.id, {"display_name": "Noor", "kind": MemberKind.GUEST})
        assert (changed.display_name, changed.kind) == ("Noor", MemberKind.GUEST)
        with pytest.raises(ConfigError):
            await s.members.update_member(owner, member.id, {"status": "active"})
        with pytest.raises(NotPermitted):
            await s.members.update_member(_as(ctx, member.id), member.id, {"display_name": "x"})

    run(scenario())


def test_an_invitation_token_is_found_once_redeemed_once_and_kept_as_a_digest(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        tenant, ctx, owner = await _organisation(s)
        address, invitation, token = await _invite(s, owner)
        assert token.startswith(tenant.id.hex + ".")
        held = await ready.migrator.fetch_text(
            f"select encode(token_hash, 'hex') from invitations where id = '{invitation.id}'")
        assert len(held) == 64 and token.split(".", 1)[1] not in held
        found_tenant, found = await s.members.find_invitation(token)
        assert (found_tenant, found.id) == (tenant.id, invitation.id)
        assert await s.members.find_invitation(token + "x") is None
        assert await s.members.find_invitation("not a token") is None
        user = await _proved(s, address)
        member = await s.members.redeem_invitation(ctx, invitation.id, user.id)
        assert member.status is MemberStatus.ACTIVE
        with pytest.raises(PolicyRefused):
            await s.members.redeem_invitation(ctx, invitation.id, user.id)
        assert await s.members.find_invitation(token) is None
        listed = (await s.members.list_invitations(owner, PageRequest())).items
        assert listed[0].status is InvitationStatus.ACCEPTED

    run(scenario())


def test_an_invitation_is_for_its_address_and_stops_when_revoked(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        address, invitation, token = await _invite(s, owner)
        other = await s.users.create_user(_email(), "sam", Locale.EN)
        await s.users.update_user(other.id, {"email_verified": True})
        with pytest.raises(PolicyRefused):
            await s.members.redeem_invitation(ctx, invitation.id, other.id)
        await s.members.set_invitation_status(owner, invitation.id, InvitationStatus.REVOKED)
        assert await s.members.find_invitation(token) is None
        user = await _proved(s, address)
        with pytest.raises(PolicyRefused):
            await s.members.redeem_invitation(ctx, invitation.id, user.id)

    run(scenario())


def test_nobody_invites_to_a_right_they_lack_and_the_inviter_is_checked_again(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        plain = await _member(s, owner)
        with pytest.raises(NotPermitted):
            await _invite(s, _as(ctx, plain.id))
        admin = await _member(s, owner, "admin")
        with pytest.raises(NotPermitted):
            await _invite(s, _as(ctx, admin.id), role_keys=("owner",))
        address, invitation, _ = await _invite(s, _as(ctx, admin.id), role_keys=("viewer",))
        await s.members.set_member_status(owner, admin.id, MemberStatus.REMOVED, "left")
        user = await _proved(s, address)
        with pytest.raises(NotPermitted):
            await s.members.redeem_invitation(ctx, invitation.id, user.id)

    run(scenario())


def test_an_invitation_names_an_ending_a_use_limit_and_no_other_organisation(ready) -> None:
    async def scenario() -> None:
        s = _stores(ready)
        _, ctx, owner = await _organisation(s)
        _, other_ctx, _ = await _organisation(s)
        with pytest.raises(ConfigError):
            await _invite(s, owner, valid_for=timedelta(days=31))
        with pytest.raises(ConfigError):
            await _invite(s, owner, max_uses=2)
        address, invitation, _ = await _invite(s, owner)
        assert invitation.expires_at <= datetime.now(timezone.utc) + timedelta(days=4)
        user = await _proved(s, address)
        with pytest.raises(PolicyRefused):
            await s.members.redeem_invitation(other_ctx, invitation.id, user.id)
        with pytest.raises(NotPermitted):
            await s.members.redeem_invitation(owner, invitation.id, user.id)

    run(scenario())
