"""Bot detectors.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import AccountSignals, BotDetectorPort, BotScore


class HeuristicBotDetector(Adapter, BotDetectorPort):
    """Bot signals. Stub: every method raises NotWired.

    Account age, default picture, follow ratio and posting rate from X's user fields; no model.
    """

    option_id = "moderation.bots.heuristic"

    async def score_account(self, ctx: Context, signals: AccountSignals) -> BotScore:
        self._not_wired()


class ModelBotDetector(Adapter, BotDetectorPort):
    """Bot check by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring).
    """

    option_id = "moderation.bots.model"

    async def score_account(self, ctx: Context, signals: AccountSignals) -> BotScore:
        self._not_wired()
