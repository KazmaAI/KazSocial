"""Keeping an installation healthy and its cost known: costs, logs, health, alerts and numbers.

Every name, word and key here is made up. No network and no database.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, QuotaExceeded
from kazsocial.modules.analytics.ports import DayCount, Metric, MetricQuery
from kazsocial.modules.analytics.services.metrics import MetricsService
from kazsocial.modules.models.ports import ModelTarget, ProviderKind, TokenUsage
from kazsocial.modules.models.services.model_gateway import ModelGateway
from kazsocial.modules.observability.adapters.logs import JsonLogging, TextLogging
from kazsocial.modules.observability.masking import mask_text, mask_value
from kazsocial.modules.observability.ports import AlertFiring, HealthState
from kazsocial.modules.observability.services.alerts import AlertWatch
from kazsocial.modules.observability.services.health import HealthService
from kazsocial.modules.runtime.services.host import keeps_work

NOW = datetime(2026, 3, 18, tzinfo=timezone.utc)
BOT = "123456789:AAExampleMadeUpTokenValue0000000000000"


def run(coro):
    return asyncio.run(coro)


def _ctx(kind=ActorKind.SYSTEM, *permissions) -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(kind, uuid4()), trace_id="t",
                   permissions=frozenset(permissions))


# -- costs ----------------------------------------------------------------------------------------


class _ModelStore:
    def __init__(self) -> None:
        self.used: list = []
        self.spent: list = []

    async def providers(self, ctx):
        class Config:
            id = "p1"
            extra: dict = {}
            kind = ProviderKind.SELF_HOSTED
        return [Config()]

    async def settle_spend(self, ctx, reservation, micros):
        self.spent.append(micros)

    async def record_usage(self, ctx, record):
        self.used.append(record)


def test_a_call_without_a_price_is_recorded_as_unknown_not_free() -> None:
    store = _ModelStore()
    gateway = ModelGateway(store, {})
    target = ModelTarget("p1", "made-up-model")
    run(gateway.settle(_ctx(), uuid4(), target, TokenUsage(10, 5), None))
    assert store.used[0].cost_micros is None


def test_a_used_up_limit_keeps_the_waiting_message() -> None:
    assert keeps_work(QuotaExceeded("Used up.", quota="model_budget.stop"))
    assert not keeps_work(ValueError("x"))


# -- logs -----------------------------------------------------------------------------------------


def test_tokens_handles_and_addresses_are_masked_by_value() -> None:
    said = mask_text(f"calling https://api.test/bot{BOT}/send for @made_up_person, x@example.test "
                     "with Authorization: Bearer abcdefghijklmnop123456")
    for secret in (BOT, "made_up_person", "x@example.test", "abcdefghijklmnop123456"):
        assert secret not in said


def test_secrets_words_and_names_are_masked_by_key() -> None:
    found = mask_value({"access_token": "a", "text": "hello there", "display_name": "Sam",
                        "count": 3, "account_id": "0b0e9f3e-1111-2222-3333-444455556666"})
    assert found["access_token"] == found["text"] == found["display_name"] == "***"
    assert found["count"] == 3 and found["account_id"].startswith("0b0e9f3e")


def _logged(adapter, emit) -> str:
    stream = io.StringIO()
    adapter.config["stream"] = stream

    async def go():
        await adapter.install(level="INFO")
        try:
            emit()
            await adapter.flush()
        finally:
            adapter.close()

    run(go())
    return stream.getvalue()


@pytest.mark.parametrize("cls", [JsonLogging, TextLogging])
def test_one_line_per_record_and_no_words_from_exceptions_or_libraries(cls) -> None:
    def emit():
        logging.getLogger("somelib").warning("sending %s to %s", "private words here", "Sam Person")
        try:
            raise ValueError("Failing row contains (private words here)")
        except ValueError:
            logging.getLogger("kazsocial.test").exception("It failed for %s", "@made_up_person")

    said = _logged(cls({}), emit)
    assert len(said.strip().splitlines()) == 2
    for word in ("private words", "Sam Person", "made_up_person"):
        assert word not in said
    assert "ValueError" in said


def test_a_closed_pipe_does_not_stop_the_work() -> None:
    class Closed(io.StringIO):
        def write(self, _):
            raise BrokenPipeError

    adapter = JsonLogging({"stream": Closed()})

    async def go():
        await adapter.install()
        try:
            logging.getLogger("kazsocial.test").warning("still running")
            await adapter.flush()
        finally:
            adapter.close()

    run(go())


def test_a_json_line_carries_the_organisation() -> None:
    adapter = JsonLogging({})
    stream = io.StringIO()
    adapter.config["stream"] = stream

    async def go():
        await adapter.install()
        try:
            fields = await adapter.bind(_ctx())
            logging.getLogger("kazsocial.test").warning("ready")
            await adapter.flush()
            return fields
        finally:
            adapter.close()

    fields = run(go())
    line = json.loads(stream.getvalue())
    assert line["tenant_id"] == fields["tenant_id"] and line["message"] == "ready"


# -- health and alerts ----------------------------------------------------------------------------


def test_the_open_health_answer_says_only_whether_it_works() -> None:
    async def broken() -> HealthState:
        raise RuntimeError("password=made-up host=10.0.0.1")

    service = HealthService({"database": broken})
    assert run(service.open_answer()) == {"status": "failing"}
    with pytest.raises(NotPermitted):
        run(service.details(_ctx(ActorKind.MEMBER)))
    (name, state, words), = run(service.details(_ctx(ActorKind.MEMBER, "health.view")))
    assert (name, state) == ("database", HealthState.FAILING) and words.en and words.ar
    assert "10.0.0.1" not in words.en + words.ar


class _Alerts:
    def __init__(self) -> None:
        self.open: dict = {}

    async def fire(self, ctx, alert_id, *, fingerprint="", details=None):
        return self.open.setdefault((alert_id, fingerprint), AlertFiring(alert_id, fingerprint, NOW))

    async def resolve(self, ctx, alert_id, *, fingerprint=""):
        self.open.pop((alert_id, fingerprint), None)

    async def firing(self, ctx):
        return list(self.open.values())


def test_an_alert_is_told_resolved_and_said_to_be_over() -> None:
    alerts, told, found = _Alerts(), [], [("network.token_failed", "a1")]

    async def check(ctx):
        return found

    async def tell(ctx, definition, firing, over):
        told.append((definition.id, over))

    watch = AlertWatch(alerts, [(("network.token_failed",), check)], tell)
    run(watch.round(_ctx()))
    found = []
    run(watch.round(_ctx()))
    assert told == [("network.token_failed", False), ("network.token_failed", True)]
    assert alerts.open == {}


def test_a_failed_check_and_a_broken_chain_are_never_resolved() -> None:
    alerts = _Alerts()
    run(alerts.fire(_ctx(), "audit.chain_broken"))
    run(alerts.fire(_ctx(), "network.token_failed", fingerprint="a1"))

    async def broken(ctx):
        raise RuntimeError

    async def clean(ctx):
        return []

    run(AlertWatch(alerts, [(("network.token_failed",), broken),
                            (("audit.chain_broken",), clean)], None).round(_ctx()))
    assert len(alerts.open) == 2


# -- numbers --------------------------------------------------------------------------------------


class _Counts:
    async def counts(self, ctx, start, end, time_zone):
        day = date(2026, 3, 17)
        return (DayCount(None, day, "received", 4), DayCount(None, day, "answered", 2),
                DayCount(None, day, "answer_seconds", 120), DayCount(None, day, "cost_micros", 7, "USD"),
                DayCount(None, day, "cost_unknown_calls", 1, "USD"))


def test_numbers_need_the_right_and_say_what_is_unknown() -> None:
    service = MetricsService(None, None, None, None, _Counts())
    query = MetricQuery((Metric.RESPONSE_TIME,), NOW, datetime(2026, 3, 19, tzinfo=timezone.utc))
    with pytest.raises(NotPermitted):
        run(service.home_numbers(_ctx(ActorKind.MEMBER), query))
    times = run(service.response_times(_ctx(), query))
    assert {s.metric for s in times} == {Metric.RESPONSE_TIME, Metric.RESPONSE_RATE}
    assert times[0].points[0].value == 60 and times[1].points[0].value == 0.5
    spend, = run(service.model_spend(_ctx(), query))
    assert spend.points[0].value == 7 and spend.points[0].dims["unknown_calls"] == "1"
