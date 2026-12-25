"""The server's edges: one caller behind many IPv6 addresses is one caller."""

from __future__ import annotations

from kazsocial.modules.security.adapters.rate_limit import InProcessRateLimiter
from kazsocial.modules.security.ports import RateRule
from test_start import run


def test_an_ipv6_64_shares_one_limit_and_ipv4_does_not() -> None:
    async def scenario() -> None:
        limiter = InProcessRateLimiter({})
        rule = RateRule("made.up", 1, 60)
        assert (await limiter.hit_anonymous(rule, "2001:db8::1")).allowed
        assert not (await limiter.hit_anonymous(rule, "2001:db8::2")).allowed
        assert (await limiter.hit_anonymous(rule, "2001:db8:0:1::1")).allowed
        assert (await limiter.hit_anonymous(rule, "192.0.2.1")).allowed
        assert (await limiter.hit_anonymous(rule, "192.0.2.2")).allowed

    run(scenario())
