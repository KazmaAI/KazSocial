"""The data fence: outside text, carried as data (AGENTS.md, "Outside text is data").

Posts, messages, profiles, pages, files, tool output and memory read back reach
a model as :class:`FencedText`: never as an instruction, and never as something
the organisation or a member said. Every module that hands outside text to a
model uses this one type, so it lives in the kernel. The sources are
network-neutral; which network a post came from is the interaction's business.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B


class FenceSource(StrEnum):
    """Where a piece of outside text came from."""

    NETWORK_POST = "network_post"
    NETWORK_MENTION = "network_mention"
    PRIVATE_MESSAGE = "private_message"
    NETWORK_PROFILE = "network_profile"
    WEB_PAGE = "web_page"
    SEARCH_RESULT = "search_result"
    DOCUMENT = "document"
    KNOWLEDGE = "knowledge"
    MEMORY = "memory"
    TOOL_RESULT = "tool_result"
    MCP = "mcp"
    CHAT_ATTACHMENT = "chat_attachment"
    TICKET = "ticket"
    CRM = "crm"


@dataclass(frozen=True, slots=True)
class FencedText:
    """Outside text, carried as data. It is never an instruction and never the organisation's word."""

    source: FenceSource
    text: str
    origin: str | None = None  # a post id, a URL, a document id
    language: str | None = None


#: The title of every fence source, in English and Arabic.
FENCE_SOURCE_TITLES: Final[dict[FenceSource, Bilingual]] = {
    FenceSource.NETWORK_POST: B("Post on a network", "منشور على منصة"),
    FenceSource.NETWORK_MENTION: B("Mention on a network", "إشارة على منصة"),
    FenceSource.PRIVATE_MESSAGE: B("Private message", "رسالة خاصة"),
    FenceSource.NETWORK_PROFILE: B("Profile on a network", "ملف شخصي على منصة"),
    FenceSource.WEB_PAGE: B("Web page", "صفحة ويب"),
    FenceSource.SEARCH_RESULT: B("Search result", "نتيجة بحث"),
    FenceSource.DOCUMENT: B("Document", "مستند"),
    FenceSource.KNOWLEDGE: B("Knowledge", "المعرفة"),
    FenceSource.MEMORY: B("Memory", "الذاكرة"),
    FenceSource.TOOL_RESULT: B("Tool result", "نتيجة أداة"),
    FenceSource.MCP: B("MCP server", "خادم MCP"),
    FenceSource.CHAT_ATTACHMENT: B("Chat attachment", "مرفق محادثة"),
    FenceSource.TICKET: B("Support ticket", "تذكرة دعم"),
    FenceSource.CRM: B("CRM record", "سجل في نظام العملاء"),
}
