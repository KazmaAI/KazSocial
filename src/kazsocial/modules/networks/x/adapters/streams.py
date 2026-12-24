"""X's streams: filtered stream and rules, samples, firehoses, likes and activity."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.networks.x.ports import (
    XAccountId, XFieldSet, XStreamConnection, XStreamConnectionRef, XStreamEvent, XStreamPort, XStreamRule,
    XStreamRuleChange, XStreamRuleRef, XWebhookRef,
)


class OfficialXStreams(Adapter, XStreamPort):
    """X API v2 streaming endpoints. Stub: every method raises NotWired.

    /2/tweets/search/stream and its rules, /2/tweets/sample, /2/tweets/firehose,
    /2/likes, /2/activity/stream and /2/connections: long-lived HTTP connections
    with keep-alives, reconnection with backoff, and backfill after a drop.
    """

    option_id = "x.api.streams.v2"

    # -- XStreamPort -------------------------------------------------------

    async def stream_rules(self, ctx: Context, account_id: XAccountId) -> tuple[XStreamRule, ...]:
        self._not_wired()

    async def add_stream_rules(
        self, ctx: Context, account_id: XAccountId, rules: Sequence[XStreamRule], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        self._not_wired()

    async def delete_stream_rules(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XStreamRuleRef], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        self._not_wired()

    async def stream_rule_counts(self, ctx: Context, account_id: XAccountId) -> Mapping[str, int]:
        self._not_wired()

    async def connect_filtered(
        self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None,
        backfill_minutes: int = 0, partition: int | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_sample(
        self, ctx: Context, account_id: XAccountId, *, ten_percent: bool = False,
        fields: XFieldSet | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_firehose(
        self, ctx: Context, account_id: XAccountId, *, language: str | None = None,
        partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_likes(
        self, ctx: Context, account_id: XAccountId, *, firehose: bool = False, partition: int = 1,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def connect_activity(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        self._not_wired()

    async def stream_connections(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XStreamConnection, ...]:
        self._not_wired()

    async def terminate_connections(
        self, ctx: Context, account_id: XAccountId, *, refs: Sequence[XStreamConnectionRef] = (),
        endpoint: str | None = None,
    ) -> int:
        self._not_wired()

    async def stream_webhook_links(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookRef, ...]:
        self._not_wired()

    async def link_stream_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        self._not_wired()

    async def unlink_stream_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> None:
        self._not_wired()
