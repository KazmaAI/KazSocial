"""Staff sign-in: passwords, tokens, second factors, sessions, keys and the services over them.

The pure tests need nothing. The rest need Postgres, both database roles. Every
name, address and secret here is made up.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from kazsocial.kernel.errors import NotPermitted, PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.identity.adapters.machine_postgres import PostgresMachineAccess
from kazsocial.modules.identity.adapters.password_pbkdf2 import ITERATIONS, Pbkdf2Passwords
from kazsocial.modules.identity.adapters.recovery_codes import BuiltinRecoveryCodes
from kazsocial.modules.identity.adapters.sessions_postgres import PostgresSessionStore
from kazsocial.modules.identity.adapters.tokens import BuiltinOneTimeTokens
from kazsocial.modules.identity.adapters.totp import code_at, matching_step
from kazsocial.modules.identity.ports import (
    ApiKeyKind,
    DeviceInfo,
    SignInMethod,
    SignInOutcome,
    TokenPurpose,
)
from kazsocial.modules.identity.services.sign_in import SignInService
from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
from kazsocial.modules.security.ports import RateRule
from kazsocial.modules.tenancy.ports import MemberStatus
from test_company_path import ready  # noqa: F401  (the module fixture)
from test_setup_calls import _member, _organisation, _stores
from test_start import run

DEVICE = DeviceInfo(ip="192.0.2.7", user_agent="test")


def test_totp_matches_the_published_vector_and_one_step_either_way() -> None:
    seed = b"12345678901234567890"  # RFC 6238, appendix B
    assert code_at(seed, 59 // 30) == "287082"
    assert matching_step(seed, "287082", 59) == 1
    assert matching_step(seed, "287082", 59 + 30) == 1
    assert matching_step(seed, "287082", 59 + 90) is None
    assert matching_step(seed, "28708x", 59) is None


def test_the_work_factor_is_owasps() -> None:
    assert ITERATIONS == 600_000


def test_the_rate_limit_refuses_past_its_limit_and_resets() -> None:
    async def scenario() -> None:
        limiter = InProcessRateLimiter({})
        rule = RateRule("made-up", 2, 60)
        assert (await limiter.hit_anonymous(rule, "a")).allowed
        assert (await limiter.hit_anonymous(rule, "a")).allowed
        refused = await limiter.hit_anonymous(rule, "a")
        assert not refused.allowed and refused.retry_after_s > 0
        assert (await limiter.hit_anonymous(rule, "b")).allowed
        await limiter.reset_anonymous(rule, "a")
        assert (await limiter.hit_anonymous(rule, "a")).allowed

    run(scenario())


def _identity(ready):
    config = {"database": ready.app}

    class Identity:
        passwords = Pbkdf2Passwords(config)
        sessions = PostgresSessionStore(config)
        tokens = BuiltinOneTimeTokens(config)
        recovery = BuiltinRecoveryCodes(config)
        machine = PostgresMachineAccess(config)

    return Identity


async def _person(s, i, password: str = "made-up password 1"):
    email = f"p-{uuid4().hex[:12]}@example.test"
    user = await s.users.create_user(email, "lee", Locale.EN)
    await i.passwords.set_password(user.id, password)
    return email, user


def test_a_password_is_kept_as_a_hash_and_a_change_ends_sessions(ready) -> None:
    async def scenario() -> None:
        s, i = _stores(ready), _identity(ready)
        _, user = await _person(s, i)
        held = await ready.migrator.fetch_text(
            f"select verifier from user_credentials where user_id = '{user.id}' "
            "and kind = 'password'")
        assert held.startswith("pbkdf2-sha256$600000$") and "made-up" not in held
        assert await i.passwords.verify_password(user.id, "made-up password 1")
        assert not await i.passwords.verify_password(user.id, "made-up password 2")
        grant = await i.sessions.create(user.id, SignInMethod.PASSWORD, DEVICE, None, False)
        assert (await i.sessions.resolve(grant.token)).user_id == user.id
        await i.passwords.set_password(user.id, "made-up password 2")
        assert await i.sessions.resolve(grant.token) is None
        assert await i.passwords.used_before(user.id, "made-up password 1", 5)

    run(scenario())


def test_a_token_a_code_and_a_recovery_code_each_work_once(ready) -> None:
    async def scenario() -> None:
        s, i = _stores(ready), _identity(ready)
        _, user = await _person(s, i)
        purpose = TokenPurpose.PASSWORD_RESET
        token = await i.tokens.issue_token(user.id, purpose, timedelta(minutes=5))
        assert await i.tokens.redeem_token(TokenPurpose.MAGIC_LINK, token) is None
        assert await i.tokens.redeem_token(purpose, token) == user.id
        assert await i.tokens.redeem_token(purpose, token) is None
        challenge, code = await i.tokens.issue_code(
            user.id, TokenPurpose.SIGN_IN_CODE, timedelta(minutes=5))
        assert await i.tokens.redeem_code(challenge, code) == user.id
        assert await i.tokens.redeem_code(challenge, code) is None
        codes = await i.recovery.generate(user.id, 3)
        assert await i.recovery.redeem(user.id, codes[0].upper())
        assert not await i.recovery.redeem(user.id, codes[0])
        assert await i.recovery.remaining(user.id) == 2

    run(scenario())


def test_suspension_and_new_rights_end_a_members_sessions(ready) -> None:
    async def scenario() -> None:
        s, i = _stores(ready), _identity(ready)
        tenant, ctx, owner = await _organisation(s)
        member = await _member(s, owner)
        create = i.sessions.create
        first = await create(member.user_id, SignInMethod.PASSWORD, DEVICE, tenant.id, False)
        role = await s.roles.role_by_key(ctx, "viewer")
        from test_setup_calls import _grant

        await _grant(s, owner, member.id, role.id)
        assert await i.sessions.resolve(first.token) is None
        second = await create(member.user_id, SignInMethod.PASSWORD, DEVICE, tenant.id, False)
        await s.members.set_member_status(owner, member.id, MemberStatus.SUSPENDED, "made up")
        assert await i.sessions.resolve(second.token) is None
        with pytest.raises(NotPermitted):
            await create(member.user_id, SignInMethod.PASSWORD, DEVICE, tenant.id, False)

    run(scenario())


def test_a_key_holds_no_right_its_maker_lacks_and_stops_when_revoked(ready) -> None:
    async def scenario() -> None:
        s, i = _stores(ready), _identity(ready)
        _, _, owner = await _organisation(s)
        with pytest.raises(NotPermitted):
            await i.machine.create_api_key(
                owner, "bad", ApiKeyKind.PERSONAL, frozenset({"tenant.delete.made_up"}),
                member_id=owner.actor.id)
        record, key = await i.machine.create_api_key(
            owner, "mine", ApiKeyKind.PERSONAL, frozenset({"draft.view"}),
            member_id=owner.actor.id)
        found = await i.machine.authenticate_api_key(key)
        assert (found.key_id, found.scopes) == (record.id, {"draft.view"})
        assert await i.machine.authenticate_api_key(key + "x") is None
        await i.machine.revoke_api_key(owner, record.id)
        assert await i.machine.authenticate_api_key(key) is None

    run(scenario())


def test_sign_in_answers_alike_for_a_wrong_password_and_nobody_and_then_locks(ready) -> None:
    async def scenario() -> None:
        s, i = _stores(ready), _identity(ready)
        email, _ = await _person(s, i)

        class NoSecondFactor:
            async def enrolled(self, user_id):
                return False

        service = SignInService(
            s.users, i.passwords, None, i.tokens, NoSecondFactor(), None, i.recovery, {}, {},
            i.sessions, None, None, s.members, InProcessRateLimiter({}), None)
        right = await service.sign_in_password(email, "made-up password 1", DEVICE)
        assert right.outcome is SignInOutcome.SUCCEEDED and right.session is not None
        assert await service.sign_out(right.session.token) is None
        assert await i.sessions.resolve(right.session.token) is None
        for address in (email, "nobody-made-up@example.test"):
            outcomes = [
                (await service.sign_in_password(address, "wrong password", DEVICE)).outcome
                for _ in range(11)
            ]
            assert outcomes == [SignInOutcome.FAILED] * 10 + [SignInOutcome.LOCKED]
        with pytest.raises(PolicyRefused):
            await service.reset_password("made-up-token", "short")

    run(scenario())
