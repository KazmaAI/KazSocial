"""Who an account engages with: verified only, follower thresholds, no bots, never-reply list."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, not_wired
from kazsocial.modules.conversations.ports import ConnectedAccountId, NetworkPersonId
from kazsocial.modules.governor.ports import EngagementRules, PolicyStorePort
from kazsocial.modules.moderation.ports import (
    AccountSignals,
    BotDetectorPort,
    ModerationAction,
    ModerationStorePort,
)


@dataclass(frozen=True, slots=True)
class EngagementDecision:
    engage: bool
    reason: str = ""  # never_reply, unverified, few_followers, new_account, bot, language, rate


def engagement_refusal(rules: EngagementRules | None, person: object) -> tuple[str, str] | None:
    """Why these rules answer this person nothing. None: they may be answered.

    What is not known about the person does not pass a rule that needs it.
    """
    if rules is None:
        return None
    if rules.ignore_suspected_bots and getattr(person, "suspected_bot", False):
        return "This account looks automated.", "يبدو هذا الحساب آليا."
    if rules.verified_only and not getattr(person, "verified", False):
        return "Only verified accounts are answered.", "لا يُرد إلا على الحسابات الموثّقة."
    followers = getattr(person, "followers", None)
    if rules.min_followers > 0 and (followers is None or followers < rules.min_followers):
        return "This account has too few followers.", "متابعو هذا الحساب أقل من المطلوب."
    return None


class EngagementService:
    """Decides whether an account answers a person at all."""

    def __init__(
        self, store: PolicyStorePort, bots: BotDetectorPort, blocklists: ModerationStorePort,
        people: object | None = None,
    ) -> None:
        self._people = people
        self._store = store
        self._bots = bots
        self._blocklists = blocklists

    async def rules(self, ctx: Context, account_id: ConnectedAccountId) -> EngagementRules | None:
        """Who the account answers, as set."""
        ctx.require("settings.view")
        return await self._store.engagement_rules(ctx, account_id)

    async def save_rules(self, ctx: Context, rules: EngagementRules) -> None:
        """Set who the account answers. A rule the governor does not read is not saved."""
        ctx.require("settings.manage")
        if rules.languages or rules.min_account_age_days or not rules.answer_replies_to_replies:
            raise ConfigError(
                "Languages, account age and replies to replies are not checked yet, so they "
                "are not saved. اللغة وعمر الحساب والرد على الردود لا تُفحص بعد فلا تُحفظ.")
        most = rules.max_replies_per_person_per_day
        if rules.min_followers < 0 or (most is not None and most < 1):
            raise ConfigError("A limit per person is at least 1. الحد لكل شخص 1 على الأقل.")
        await self._store.save_engagement_rules(ctx, rules)

    async def should_engage(
        self, ctx: Context, account_id: ConnectedAccountId, signals: AccountSignals, language: str | None
    ) -> EngagementDecision:
        """The combined decision. The only function that decides it."""
        not_wired("governor.engagement")

    async def on_never_reply_list(
        self, ctx: Context, account_id: ConnectedAccountId, person_id: NetworkPersonId
    ) -> bool:
        """Whether a users list that ignores or blocks names them. Any account of the organisation."""
        ctx.require("moderation.view")
        person = await self._people.get_person(ctx, person_id)  # type: ignore[union-attr]
        hits = await self._blocklists.match_blocklists(ctx, "", person.external_user_id, ())
        if not hits:
            return False
        lists = {item.id: item.action for item in await self._blocklists.blocklists(ctx)}
        refusing = (ModerationAction.BLOCK, ModerationAction.IGNORE)
        return any(lists.get(hit.list_id, ModerationAction.BLOCK) in refusing for hit in hits)

    async def passes_verification(
        self, ctx: Context, rules: EngagementRules, signals: AccountSignals
    ) -> bool:
        """The verified-only rule."""
        return signals.verified or not rules.verified_only

    async def passes_thresholds(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The follower and account-age thresholds. An unknown age does not pass one."""
        if signals.followers < rules.min_followers:
            return False
        if not rules.min_account_age_days:
            return True
        born = signals.created_at
        return born is not None and (
            datetime.now(timezone.utc) - born >= timedelta(days=rules.min_account_age_days))

    async def passes_bot_check(self, ctx: Context, rules: EngagementRules, signals: AccountSignals) -> bool:
        """The ignore-bots rule."""
        not_wired("governor.engagement.ignore_bots")

    async def within_reply_rate(
        self, ctx: Context, rules: EngagementRules, person_id: NetworkPersonId
    ) -> bool:
        """The most replies to one person in a day."""
        not_wired("governor.engagement.reply_rate")
