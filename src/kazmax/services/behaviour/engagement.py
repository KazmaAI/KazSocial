"""Who an account engages with: verified only, follower thresholds, no bots, never-reply list."""

from __future__ import annotations

from dataclasses import dataclass

from kazmax.kernel.context import Context
from kazmax.kernel.errors import not_wired
from kazmax.ports.behaviour import BehaviourStorePort, EngagementRules
from kazmax.modules.moderation.ports import AccountSignals, BotDetectorPort, ModerationStorePort
from kazmax.ports.x import XAccountId


@dataclass(frozen=True, slots=True)
class EngagementDecision:
    engage: bool
    reason: str = ""  # never_reply, unverified, few_followers, new_account, bot, language, rate


class EngagementService:
    """Decides whether an account answers a person at all."""

    def __init__(
        self, store: BehaviourStorePort, bots: BotDetectorPort, blocklists: ModerationStorePort
    ) -> None:
        self._store = store
        self._bots = bots
        self._blocklists = blocklists

    async def should_engage(
        self, ctx: Context, x_account_id: XAccountId, signals: AccountSignals, language: str | None
    ) -> EngagementDecision:
        """The combined decision. The only function that decides it."""
        not_wired("behaviour.engagement")

    async def on_never_reply_list(self, ctx: Context, x_account_id: XAccountId, x_user_id: str) -> bool:
        """Whether the person is on a never-reply list (by X user id)."""
        not_wired("behaviour.never_reply")

    async def passes_verification(
        self, ctx: Context, rules: EngagementRules, signals: AccountSignals
    ) -> bool:
        """The verified-only rule."""
        not_wired("behaviour.engagement.verified_only")

    async def passes_thresholds(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The follower and account-age thresholds."""
        not_wired("behaviour.engagement.thresholds")

    async def passes_bot_check(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The ignore-bots rule."""
        not_wired("behaviour.engagement.ignore_bots")

    async def within_reply_rate(self, ctx: Context, rules: EngagementRules, x_user_id: str) -> bool:
        """The most replies to one person in a day."""
        not_wired("behaviour.engagement.reply_rate")
