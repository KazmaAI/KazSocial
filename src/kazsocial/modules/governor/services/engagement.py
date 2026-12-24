"""Who an account engages with: verified only, follower thresholds, no bots, never-reply list."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.governor.ports import EngagementRules, PolicyStorePort
from kazsocial.modules.moderation.ports import AccountSignals, BotDetectorPort, ModerationStorePort


@dataclass(frozen=True, slots=True)
class EngagementDecision:
    engage: bool
    reason: str = ""  # never_reply, unverified, few_followers, new_account, bot, language, rate


class EngagementService:
    """Decides whether an account answers a person at all."""

    def __init__(
        self, store: PolicyStorePort, bots: BotDetectorPort, blocklists: ModerationStorePort
    ) -> None:
        self._store = store
        self._bots = bots
        self._blocklists = blocklists

    async def should_engage(
        self, ctx: Context, account_id: ConnectedAccountId, signals: AccountSignals, language: str | None
    ) -> EngagementDecision:
        """The combined decision. The only function that decides it."""
        not_wired("governor.engagement")

    async def on_never_reply_list(
        self, ctx: Context, account_id: ConnectedAccountId, person_id: NetworkPersonId
    ) -> bool:
        """Whether the person is on a never-reply list (by X user id)."""
        not_wired("governor.never_reply")

    async def passes_verification(
        self, ctx: Context, rules: EngagementRules, signals: AccountSignals
    ) -> bool:
        """The verified-only rule."""
        not_wired("governor.engagement.verified_only")

    async def passes_thresholds(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The follower and account-age thresholds."""
        not_wired("governor.engagement.thresholds")

    async def passes_bot_check(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The ignore-bots rule."""
        not_wired("governor.engagement.ignore_bots")

    async def within_reply_rate(
        self, ctx: Context, rules: EngagementRules, person_id: NetworkPersonId
    ) -> bool:
        """The most replies to one person in a day."""
        not_wired("governor.engagement.reply_rate")
