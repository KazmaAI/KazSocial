"""The knowledge search tool.

It searches the organisation's knowledge and changes nothing. Restricted words
are never returned. Internal words are marked, so they inform the answer and
are not quoted.
"""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.modules.governor.ports import ToolTier
from kazsocial.modules.knowledge.ports import KnowledgeAudience, SearchMode
from kazsocial.modules.tools.ports import ToolCall, ToolEffect, ToolPort, ToolResult, ToolSpec

_MOST_HITS = 5
_HIT_CHARS = 600
_QUESTION_CHARS = 500
_NOT_HERE = "Knowledge search is not available. البحث في المعرفة غير متاح."
_NO_QUESTION = "Say what to search for. اذكر ما تبحث عنه."


class KnowledgeSearchTool(Adapter, ToolPort):
    """Knowledge search, over the KnowledgeSearchService given as ``search``. Tier: safe."""

    option_id = "tool.knowledge_search"

    async def describe(self, ctx: Context) -> ToolSpec:
        return ToolSpec(
            name="search_knowledge",
            title=B("Knowledge search", "البحث في المعرفة"),
            description="Search what the organisation knows. A result marked do not quote informs "
                        "the answer and is never quoted.",
            parameters={
                "type": "object", "properties": {"query": {"type": "string"}},
                "required": ["query"], "additionalProperties": False,
            },
            tier=ToolTier.SAFE, effect=ToolEffect.READ_ONLY, option_id=self.option_id,
        )

    async def invoke(self, ctx: Context, call: ToolCall) -> ToolResult:
        search = self.config.get("search")
        question = str(call.arguments.get("query") or "").strip()[:_QUESTION_CHARS]
        if search is None or not question:
            reason = _NOT_HERE if search is None else _NO_QUESTION
            return ToolResult(call_id=call.id, ok=False, refused=True, refusal_reason=reason)
        hits = await search.search(ctx, question, (), SearchMode.HYBRID, None, _MOST_HITS)
        lines: list[str] = []
        internal: list[str] = []
        for hit in hits[:_MOST_HITS]:
            if hit.audience is KnowledgeAudience.RESTRICTED:
                continue
            label = "public"
            if hit.audience is not KnowledgeAudience.PUBLIC:
                label = "internal, do not quote / داخلي، لا يُقتبس"
                internal.append(hit.text)
            lines.append(f"[{label}] {hit.text[:_HIT_CHARS]}")
        return ToolResult(
            call_id=call.id, ok=True, content="\n".join(lines) or "Nothing found. لا نتائج.",
            data={"internal": tuple(internal)},
        )
