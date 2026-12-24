"""Arabic dialect readers.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.modules.agent.ports import DialectPort, DialectReading
from kazsocial.kernel.base import Adapter


class GulfLexiconDialect(Adapter, DialectPort):
    """Gulf dialect lexicon. Stub: every method raises NotWired.

    A lexicon of Gulf words and their Modern Standard meanings, compared on folded text. Port from
    Kazma's kazma-core/kazma_core/arabic/kuwaiti_lexicon.py.
    """

    option_id = "agent.dialect.gulf_lexicon"

    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        self._not_wired()

    async def to_standard(self, ctx: Context, text: str) -> str:
        self._not_wired()


class CamelToolsDialect(Adapter, DialectPort):
    """CAMeL Tools dialect identification. Stub: every method raises NotWired.

    CAMeL Tools (NYU Abu Dhabi) dialect identification and morphology, in process.
    """

    option_id = "agent.dialect.camel_tools"

    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        self._not_wired()

    async def to_standard(self, ctx: Context, text: str) -> str:
        self._not_wired()


class ModelDialect(Adapter, DialectPort):
    """Dialect by a model. Stub: every method raises NotWired.

    The tenant's classification route (a ChatModelPort given by wiring).
    """

    option_id = "agent.dialect.model"

    async def read_dialect(self, ctx: Context, text: str) -> DialectReading:
        self._not_wired()

    async def to_standard(self, ctx: Context, text: str) -> str:
        self._not_wired()
