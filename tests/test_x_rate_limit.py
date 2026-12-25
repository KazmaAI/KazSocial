"""X's rate limiter from its headers, in one process. No network, no database."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.networks.x.adapters import rate_limit
from kazsocial.modules.networks.x.ports import XRateLimitKey, XRateLimitPolicy

_APP = uuid4()
_ADA = uuid4()
_BEN = uuid4()


class _Clock:
    def __init__(self) -> None:
        self.at = datetime(2030, 1, 1, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.at

    def pass_(self, **delta) -> None:
        self.at += timedelta(**delta)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    made = _Clock()
    monkeypatch.setattr(rate_limit, "_now", made)
    return made


def _ctx(tenant=None) -> Context:
    return Context(tenant_id=TenantId(tenant or uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
                   trace_id="rate")


def _key(account=_ADA, operation="createPosts") -> XRateLimitKey:
    return XRateLimitKey(app_id=_APP, operation_id=operation, account_id=account)


def _headers(clock, remaining: int, *, limit: int = 10, seconds: int = 600,
             prefix: str = "x-rate-limit") -> dict[str, str]:
    return {
        f"{prefix}-limit": str(limit), f"{prefix}-remaining": str(remaining),
        f"{prefix}-reset": str(int(clock.at.timestamp()) + seconds),
    }


class _Limiter:
    def __init__(self, clock) -> None:
        self.adapter = rate_limit.HeaderRateLimiter()
        self.ctx = _ctx()
        self.clock = clock

    def before(self, key=None, ctx=None):
        return asyncio.run(self.adapter.before_call(ctx or self.ctx, key or _key()))

    def observe(self, headers, key=None, status=200):
        return asyncio.run(self.adapter.observe(self.ctx, key or _key(), status, headers))

    def backoff(self, status, attempt, key=None):
        return asyncio.run(self.adapter.backoff(self.ctx, key or _key(), status=status, attempt=attempt))

    def policy(self, **values):
        asyncio.run(self.adapter.set_rate_limit_policy(self.ctx, _APP, XRateLimitPolicy(**values)))


@pytest.fixture
def limiter(clock) -> _Limiter:
    return _Limiter(clock)


def test_nothing_known_means_ask_and_learn(limiter) -> None:
    assert limiter.before().wait_seconds == 0
    assert limiter.before().refuse is False
    assert asyncio.run(limiter.adapter.rate_limit_state(limiter.ctx, _key())) is None
    assert asyncio.run(limiter.adapter.rate_limit_states(limiter.ctx, _ADA)) == ()


def test_the_answer_is_learned(limiter, clock) -> None:
    state = limiter.observe({k.upper(): v for k, v in _headers(clock, 7).items()})
    assert (state.operation_id, state.limit, state.remaining) == ("createPosts", 10, 7)
    assert state.reset_at == clock.at + timedelta(seconds=600)
    assert state.observed_at == clock.at
    assert asyncio.run(limiter.adapter.rate_limit_state(limiter.ctx, _key())) == state
    assert asyncio.run(limiter.adapter.rate_limit_states(limiter.ctx, _ADA)) == (state,)
    limiter.observe({})  # an answer without the headers forgets nothing
    assert asyncio.run(limiter.adapter.rate_limit_state(limiter.ctx, _key())) == state


def test_it_waits_for_the_reset_with_the_headroom_kept(limiter, clock) -> None:
    limiter.observe(_headers(clock, 2))
    assert limiter.before().wait_seconds == 0  # takes one, leaves the headroom
    held = limiter.before()
    assert held.wait_seconds == pytest.approx(601) and held.refuse is False
    assert "X" in held.reason
    clock.pass_(seconds=602)
    assert limiter.before().wait_seconds == 0


def test_a_limit_of_one_is_still_usable(limiter, clock) -> None:
    limiter.observe(_headers(clock, 1, limit=1))
    assert limiter.before().wait_seconds == 0
    assert limiter.before().wait_seconds > 0


def test_calls_in_flight_are_not_given_twice(limiter, clock) -> None:
    limiter.policy(headroom=0)
    limiter.observe(_headers(clock, 3))
    assert [limiter.before().wait_seconds == 0 for _ in range(4)] == [True, True, True, False]
    limiter.observe(_headers(clock, 2))  # the first answer: two more are still on the way
    assert limiter.before().wait_seconds > 0


def test_a_new_window_does_not_let_more_than_the_limit_go(limiter, clock) -> None:
    limiter.policy(headroom=0)
    limiter.observe(_headers(clock, 0, limit=2))
    clock.pass_(seconds=602)
    assert [limiter.before().wait_seconds == 0 for _ in range(3)] == [True, True, False]
    clock.pass_(minutes=16)  # no answer came: ask again, do not stay blocked
    assert limiter.before().wait_seconds == 0


def test_an_answer_from_a_window_that_is_over_frees_nothing(limiter, clock) -> None:
    limiter.policy(headroom=0)
    old = _headers(clock, 9, limit=1, seconds=60)
    limiter.observe(_headers(clock, 0, limit=1, seconds=60))
    clock.pass_(seconds=62)
    assert limiter.before().wait_seconds == 0
    limiter.observe(old)
    assert limiter.before().wait_seconds > 0


def test_a_late_answer_of_an_old_window_changes_nothing(limiter, clock) -> None:
    limiter.observe(_headers(clock, 0, seconds=900))
    limiter.observe(_headers(clock, 9, seconds=60))
    assert limiter.before().wait_seconds > 0


def test_each_user_app_and_operation_has_its_own_limit(limiter, clock) -> None:
    limiter.observe(_headers(clock, 0))
    assert limiter.before().wait_seconds > 0
    assert limiter.before(_key(_BEN)).wait_seconds == 0
    assert limiter.before(_key(None)).wait_seconds == 0
    assert limiter.before(_key(operation="getUsersMe")).wait_seconds == 0
    assert limiter.before(ctx=_ctx()).wait_seconds == 0  # another organisation


def test_the_24_hour_limits_of_the_user_and_of_the_app(limiter, clock) -> None:
    limiter.observe(_headers(clock, 0, seconds=50000, prefix="x-user-limit-24hour"))
    held = limiter.before()
    assert held.wait_seconds == pytest.approx(50001) and held.refuse is True
    assert limiter.before(_key(_BEN)).wait_seconds == 0
    state = limiter.observe(
        _headers(clock, 0, seconds=40000, prefix="x-app-limit-24hour"), key=_key(_BEN))
    assert (state.app_24h_limit, state.app_24h_remaining) == (10, 0)
    assert limiter.before(_key(_BEN)).wait_seconds == pytest.approx(40001)
    assert limiter.before(_key(None)).wait_seconds == pytest.approx(40001)


@pytest.mark.parametrize("headers", [{}, {"x-rate-limit-remaining": "soon"}])
def test_a_429_without_a_reset_waits_one_window(limiter, headers) -> None:
    limiter.observe(headers, status=429)
    held = limiter.before()
    assert held.wait_seconds == pytest.approx(901) and held.refuse is True


def test_a_429_is_believed_over_its_remaining(limiter, clock) -> None:
    limiter.observe(_headers(clock, 5), status=429)
    assert limiter.before().wait_seconds == pytest.approx(601)


def test_backoff_doubles_and_honours_the_reset(limiter, clock) -> None:
    limiter.policy(jitter=0.0)
    assert [limiter.backoff(503, n).wait_seconds for n in (1, 2, 3)] == [2, 4, 8]
    assert limiter.backoff(503, 1000).wait_seconds == 900
    limiter.observe(_headers(clock, 0, seconds=600), status=429)
    assert limiter.backoff(429, 1).wait_seconds == pytest.approx(601)
    limiter.observe(_headers(clock, 0, seconds=5000, prefix="x-user-limit-24hour"), status=429)
    held = limiter.backoff(429, 1)
    assert held.wait_seconds == pytest.approx(5001) and held.refuse is True


def test_jitter_only_adds(limiter) -> None:
    limiter.policy(jitter=0.5)
    for _ in range(50):
        assert 2 <= limiter.backoff(503, 1).wait_seconds <= 3


@pytest.mark.parametrize("values", [
    {"headroom": -1}, {"jitter": 1.5}, {"base_backoff": timedelta(0)},
    {"max_wait": timedelta(seconds=-1)},
])
def test_a_policy_outside_its_bounds_is_refused(limiter, values) -> None:
    with pytest.raises(ConfigError):
        limiter.policy(**values)
