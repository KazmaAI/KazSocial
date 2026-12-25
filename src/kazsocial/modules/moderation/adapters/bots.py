"""Bot detectors.

A class that is a stub raises ``NotWired`` with its option id.
"""

from __future__ import annotations

from typing import Final

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import AccountSignals, BotDetectorPort, BotScore

#: From how many in a day each count says "a person should look".
EQUAL_MESSAGES: Final = 4
FAST_ANSWERS: Final = 3
#: The most answers to one sender in a day before a person is asked.
TURNS: Final = 10


class HeuristicBotDetector(Adapter, BotDetectorPort):
    """What the platform told us, counted: no model and no profile of anyone.

    A label saying automated, one of our own accounts, the same message again
    and again, answers within a second, or too many turns with one sender. The
    counts arrive in ``signals.extra``; without them there is no answer.
    """

    option_id = "moderation.bots.heuristic"

    async def score_account(self, ctx: Context, signals: AccountSignals) -> BotScore:
        try:
            counts = {name: int(signals.extra[name]) for name in (
                "labelled", "own_account", "equal_messages", "fast_answers", "turns")}
        except (KeyError, ValueError) as exc:
            raise ConfigError(
                "The counts for the bot check were not given. "
                "لم تُعطَ أعداد فحص الحسابات الآلية.") from exc
        reached = {
            "labelled": counts["labelled"] > 0,
            "own_account": counts["own_account"] > 0,
            "equal_messages": counts["equal_messages"] >= EQUAL_MESSAGES,
            "fast_answers": counts["fast_answers"] >= FAST_ANSWERS,
            "turn_limit": counts["turns"] >= TURNS,
        }
        reasons = tuple(name for name, found in reached.items() if found)
        return BotScore(signals.external_user_id, 1.0 if reasons else 0.0, reasons)


class ModelBotDetector(Adapter, BotDetectorPort):
    """Bot check by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring).
    """

    option_id = "moderation.bots.model"

    async def score_account(self, ctx: Context, signals: AccountSignals) -> BotScore:
        self._not_wired()
