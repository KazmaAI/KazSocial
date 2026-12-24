"""Sensitive-trait guards.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.memory.ports import SensitiveFinding, SensitiveTraitPort


class LexiconSensitiveGuard(Adapter, SensitiveTraitPort):
    """Sensitive-trait word lists. Stub: every method raises NotWired.

    Word lists in English and Arabic (Gulf included) per trait, compared on folded text.
    """

    option_id = "memory.sensitive_guard.lexicon"

    async def find_sensitive(
        self, ctx: Context, text: str, language: str | None
    ) -> tuple[SensitiveFinding, ...]:
        self._not_wired()


class ModelSensitiveGuard(Adapter, SensitiveTraitPort):
    """Sensitive traits by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring), with structured output.
    """

    option_id = "memory.sensitive_guard.model"

    async def find_sensitive(
        self, ctx: Context, text: str, language: str | None
    ) -> tuple[SensitiveFinding, ...]:
        self._not_wired()
