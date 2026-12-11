"""Options of the intelligence part: the agent, behaviour, memory, knowledge, models,
tools, moderation, analytics and evaluation.

Every option names where it lives: an adapter class (``kazmax.adapters``), a
service method (``kazmax.services``, ``kazmax.evals``), a value a port declares
(``kazmax.ports``), or a table of the data model. Each area's options are
grouped in that order. Every option is a stub until it is wired.
"""

from __future__ import annotations

from pathlib import Path

from kazmax.kernel.i18n import Bilingual as B
from kazmax.options.model import Area, Option

_AREAS: dict[str, Area] = {
    "agent": Area.AGENT,
    "behaviour": Area.BEHAVIOUR,
    "memory": Area.MEMORY,
    "knowledge": Area.KNOWLEDGE,
    "model": Area.MODELS,
    "tool": Area.TOOLS,
    "moderation": Area.MODERATION,
    "analytics": Area.ANALYTICS,
    "eval": Area.TESTING,
}


#: Areas whose code moved into a module (docs/08-modules.md): area -> module. A move adds its line.
_MOVED_AREAS: dict[str, str] = {
    "models": "models",
    "knowledge": "knowledge",
    "moderation": "moderation",
    "memory": "memory",
    "behaviour": "behaviour",
}
_MODULES = Path(__file__).resolve().parents[2] / "modules"


def _moved(anchor: str) -> str:
    """*anchor*, pointing where its code lives now: a moved contract, or a moved adapter or service file."""
    for area, module in _MOVED_AREAS.items():
        if anchor.startswith(f"py:kazmax.ports.{area}:"):
            return f"py:kazmax.modules.{module}.ports:" + anchor.split(":", 2)[2]
        for kind in ("adapters", "services"):
            prefix = f"py:kazmax.{kind}.{area}."
            if anchor.startswith(prefix):
                name, _, rest = anchor[len(prefix):].partition(":")
                if (_MODULES / module / kind / f"{name}.py").is_file():
                    return f"py:kazmax.modules.{module}.{kind}.{name}:{rest}"
    return anchor


def _o(oid: str, anchor: str, en: str, ar: str, notes: str, requires: tuple[str, ...]) -> Option:
    """A stub option; its area is its id's first part."""
    area = _AREAS[oid.split(".", 1)[0]]
    return Option(oid, area, B(en, ar), _moved(anchor), requires=requires, notes=notes)


def _a(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An adapter class under ``kazmax.adapters``."""
    return _o(oid, f"py:kazmax.adapters.{target}", en, ar, notes, requires)


def _s(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A service method under ``kazmax.services``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazmax.services.{target}", en, ar, notes, requires)


def _e(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """An evaluation method under ``kazmax.evals``; its body raises ``NotWired(oid)``."""
    return _o(oid, f"py:kazmax.evals.{target}", en, ar, notes, requires)


def _v(oid: str, target: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A value a port declares (an enum member or an enum) under ``kazmax.ports``."""
    return _o(oid, f"py:kazmax.ports.{target}", en, ar, notes, requires)


def _t(oid: str, table: str, en: str, ar: str, notes: str = "", requires: tuple[str, ...] = ()) -> Option:
    """A table of the data model (docs/06-architecture.md)."""
    return _o(oid, f"table:{table}", en, ar, notes, requires)


_AGENT: tuple[Option, ...] = (
    # -- adapters
    _a("agent.engine.langgraph", "models.engines:LangGraphEngine",
       "LangGraph engine", "محرك LangGraph",
       notes=("LangGraph (langgraph): a StateGraph whose tool node calls the KazmaX tool registry, with a "
              "checkpointer on Postgres.")),
    _a("agent.engine.openai_agents", "models.engines:OpenAIAgentsEngine",
       "OpenAI Agents SDK engine", "محرك OpenAI Agents SDK",
       notes="The OpenAI Agents SDK (openai-agents) with KazmaX tools as function tools and guardrails."),
    _a("agent.engine.pydantic_ai", "models.engines:PydanticAIEngine",
       "Pydantic AI engine", "محرك Pydantic AI",
       notes="Pydantic AI agents with typed outputs (DraftOutput) and KazmaX tools."),
    _a("agent.engine.semantic_kernel", "models.engines:SemanticKernelEngine",
       "Microsoft Semantic Kernel engine", "محرك Semantic Kernel من مايكروسوفت",
       notes="Microsoft Semantic Kernel / Agent Framework, for organisations standardised on it."),
    _a("agent.engine.google_adk", "models.engines:GoogleAdkEngine",
       "Google Agent Development Kit engine", "محرك Google ADK",
       notes="Google's Agent Development Kit (google-adk) with KazmaX tools."),
    _a("agent.language.script", "models.language:ScriptLanguageDetector",
       "Language by script", "تحديد اللغة من نوع الحروف",
       notes=("No model: counts Arabic and Latin letters (kazmax.kernel.text.direction_of_text) and reads "
              "mixed text; the fallback that always works offline.")),
    _a("agent.language.fasttext", "models.language:FastTextLanguageDetector",
       "fastText language identification", "تحديد اللغة بنموذج fastText",
       notes="fastText's lid.176 model in process (fasttext); shipped in offline images."),
    _a("agent.language.lingua", "models.language:LinguaLanguageDetector",
       "Lingua language detection", "تحديد اللغة بمكتبة Lingua",
       notes="The lingua-language-detector library in process; strong on short texts."),
    _a("agent.language.cld3", "models.language:Cld3LanguageDetector",
       "CLD3 language detection", "تحديد اللغة بمكتبة CLD3",
       notes="Google's Compact Language Detector 3 (gcld3) in process."),
    _a("agent.language.model", "models.language:ModelLanguageDetector",
       "Language and dialect by a model", "تحديد اللغة واللهجة بنموذج",
       notes="The tenant's classification route (a ChatModelPort given by wiring), with structured output."),
    _a("agent.dialect.gulf_lexicon", "models.dialect:GulfLexiconDialect",
       "Gulf dialect lexicon", "معجم اللهجات الخليجية",
       notes=("A lexicon of Gulf words and their Modern Standard meanings, compared on folded text. Port "
              "from Kazma's kazma-core/kazma_core/arabic/kuwaiti_lexicon.py.")),
    _a("agent.dialect.camel_tools", "models.dialect:CamelToolsDialect",
       "CAMeL Tools dialect identification", "تحديد اللهجة بأدوات CAMeL",
       notes="CAMeL Tools (NYU Abu Dhabi) dialect identification and morphology, in process."),
    _a("agent.dialect.model", "models.dialect:ModelDialect",
       "Dialect by a model", "تحديد اللهجة بنموذج",
       notes="The tenant's classification route (a ChatModelPort given by wiring)."),
    _a("agent.prompts.postgres", "models.prompts:PostgresPromptRegistry",
       "Prompt versions in Postgres", "نسخ التعليمات في Postgres",
       notes=("prompts and prompt_versions, through the platform's DatabasePort; versions are never "
              "changed in place.")),
    _a("agent.prompts.files", "models.prompts:FilePromptRegistry",
       "Prompt files in a folder", "ملفات التعليمات في مجلد",
       notes=("Read-only YAML files in a folder under version control, for organisations that review "
              "prompts as code.")),
    _a("agent.prompts.langfuse", "models.prompts:LangfusePromptRegistry",
       "Langfuse prompt management", "إدارة التعليمات في Langfuse",
       notes="Langfuse's prompt management API (self-hosted or cloud), with labels for A/B tests."),
    _a("agent.records.postgres", "models.records:PostgresAgentRecords",
       "Agent runs in Postgres", "سجل تشغيل الوكيل في Postgres",
       notes="agent_runs, agent_steps and tool_calls, through the platform's DatabasePort."),
    # -- services
    _s("agent.context.budget", "agent.context_window:ContextWindow.budget",
       "Context budget", "ميزانية السياق"),
    _s("agent.context.build", "agent.context_window:ContextWindow.build",
       "Context building", "بناء السياق"),
    _s("agent.context.trim", "agent.context_window:ContextWindow.trim",
       "Context trimming by priority", "تقليص السياق حسب الأولوية"),
    _s("agent.context.summarise", "agent.context_window:ContextWindow.summarise_overflow",
       "Summary of what no longer fits", "تلخيص ما لم يعد يتسع"),
    _s("agent.draft.reply", "agent.drafting:DraftingService.draft_reply",
       "Reply drafts", "مسودات الردود",
       notes="Port from Kazma's x_api/reply.py and conversation_pack.py."),
    _s("agent.draft.post", "agent.drafting:DraftingService.draft_post",
       "Post drafts", "مسودات المنشورات"),
    _s("agent.draft.thread", "agent.drafting:DraftingService.draft_thread",
       "Thread drafts", "مسودات السلاسل"),
    _s("agent.draft.quote", "agent.drafting:DraftingService.draft_quote",
       "Quote drafts", "مسودات الاقتباسات"),
    _s("agent.draft.dm", "agent.drafting:DraftingService.draft_dm",
       "Direct message drafts", "مسودات الرسائل الخاصة"),
    _s("agent.draft.staff_answer", "agent.drafting:DraftingService.answer_member",
       "Answers to members", "إجابات الأعضاء"),
    _s("agent.draft.structured", "agent.drafting:DraftingService.parse_structured",
       "Structured draft output", "مخرجات المسودة المنظَّمة"),
    _s("agent.draft.alternatives", "agent.drafting:DraftingService.alternatives",
       "Alternative wordings", "صيغ بديلة"),
    _s("agent.draft.rewrite", "agent.drafting:DraftingService.rewrite",
       "Rewrite after findings", "إعادة الصياغة بعد الملاحظات"),
    _s("agent.fence", "agent.fence:DataFence.fence",
       "Data fence for outside text", "حاجز البيانات للنصوص الخارجية",
       notes="Port from Kazma's safety/prompt_fence.py."),
    _s("agent.fence.markers", "agent.fence:DataFence.neutralise_markers",
       "Fence marker neutralising", "تحييد علامات الحاجز"),
    _s("agent.fence.audit", "agent.fence:DataFence.holds_unfenced_outside_text",
       "Unfenced text check before every call", "فحص النص غير المحجوز قبل كل طلب"),
    _s("agent.grounding.claims", "agent.grounding:GroundingChecker.claims",
       "Claim finding", "استخراج الادعاءات"),
    _s("agent.grounding", "agent.grounding:GroundingChecker.check",
       "Grounding check against knowledge", "التحقق من الاستناد إلى المعرفة",
       requires=("knowledge.search",)),
    _s("agent.citations", "agent.grounding:GroundingChecker.cite",
       "Internal citations", "الاستشهادات الداخلية"),
    _s("agent.injection_screen", "agent.injection:InjectionScreen.screen",
       "Prompt-injection screening", "فحص حقن التعليمات"),
    _s("agent.injection_screen.hidden_text", "agent.injection:InjectionScreen.strip_hidden",
       "Hidden character removal", "إزالة الأحرف المخفية"),
    _s("agent.language.detect", "agent.language:LanguageService.detect",
       "Language detection", "تحديد اللغة"),
    _s("agent.language.reply_in_asker_language", "agent.language:LanguageService.reply_language",
       "Reply in the asker's language", "الرد بلغة السائل"),
    _s("agent.language.translate", "agent.language:LanguageService.translate",
       "Translation for reviewers", "الترجمة للمراجعين"),
    _s("agent.dialect.read", "agent.language:LanguageService.read_dialect",
       "Arabic dialect reading", "قراءة اللهجات العربية"),
    _s("agent.dialect.standardise", "agent.language:LanguageService.standardise",
       "Dialect to Modern Standard for checks", "تحويل اللهجة إلى الفصحى للفحص"),
    _s("agent.dialect.reply_register", "agent.language:LanguageService.reply_register",
       "Arabic register of replies", "مستوى العربية في الردود"),
    _s("agent.limits", "agent.limits:TurnLimiter.limits_for",
       "Turn limits per kind of run", "حدود التشغيل حسب نوعه"),
    _s("agent.limits.check", "agent.limits:TurnLimiter.reached",
       "Stop at the first limit", "التوقف عند أول حدّ"),
    _s("agent.prompts.render", "agent.prompts:PromptService.render",
       "Prompt rendering", "تجهيز التعليمات"),
    _s("agent.prompts.ab_test", "agent.prompts:PromptService.choose_version",
       "Prompt A/B tests", "اختبارات المقارنة للتعليمات"),
    _s("agent.prompts.versions", "agent.prompts:PromptService.publish",
       "Versioned prompt templates", "قوالب تعليمات بإصدارات"),
    _s("agent.prompts.experiments", "agent.prompts:PromptService.start_experiment",
       "Prompt experiments", "تجارب التعليمات"),
    _s("agent.prompts.outcomes", "agent.prompts:PromptService.outcomes",
       "Prompt version outcomes", "نتائج إصدارات التعليمات"),
    _s("agent.prompts.rollback", "agent.prompts:PromptService.roll_back",
       "Prompt rollback", "الرجوع إلى إصدار سابق من التعليمات"),
    _s("agent.reviewer", "agent.review:ReviewerAgent.review",
       "Reviewer agent", "وكيل المراجعة",
       requires=("agent.draft.structured",)),
    _s("agent.reviewer.revise", "agent.review:ReviewerAgent.revise",
       "Reviewer's revision", "تعديل المراجع"),
    _s("agent.runtime.run", "agent.runtime:AgentRuntime.run",
       "Agent loop", "حلقة الوكيل",
       notes="KazmaX's own loop: screen, fence, read, draft, review, ground, moderate.",
       requires=(
           "agent.fence",
           "agent.injection_screen",
           "agent.tools.default_deny",
           "agent.limits.check",
           "model.gateway.complete",
       )),
    _s("agent.runtime.resume", "agent.runtime:AgentRuntime.resume",
       "Resume after a decision", "الاستئناف بعد القرار"),
    _s("agent.runtime.cancel", "agent.runtime:AgentRuntime.cancel",
       "Cancel a run", "إلغاء التشغيل"),
    _s("agent.runtime.events", "agent.runtime:AgentRuntime.events",
       "Live run events", "أحداث التشغيل المباشرة"),
    _s("agent.runtime.replay", "agent.runtime:AgentRuntime.replay",
       "Replay a past run", "إعادة تشغيل سابق"),
    _s("agent.runtime.engines", "agent.runtime:AgentRuntime.run_on_engine",
       "Hand a turn to another engine", "إسناد الدور إلى محرك آخر"),
    _s("agent.tools.registry", "agent.tools:ToolRegistry.available",
       "Tool registry", "سجل الأدوات"),
    _s("agent.tools.default_deny", "agent.tools:ToolRegistry.decide",
       "Default-deny tool decisions", "رفض الأدوات افتراضيًا"),
    _s("agent.tools.approval", "agent.tools:ToolRegistry.request_approval",
       "Tool call approval", "الموافقة على استدعاء الأدوات",
       requires=("agent.tools.default_deny",)),
    _s("agent.tools.invoke", "agent.tools:ToolRegistry.invoke",
       "Tool calls through the journal", "استدعاء الأدوات عبر السجل",
       requires=("agent.tools.default_deny",)),
    _s("agent.tools.policies", "agent.tools:ToolRegistry.set_policy",
       "Tool policies", "سياسات الأدوات"),
    _s("agent.tools.mcp", "agent.tools:ToolRegistry.register_mcp_server",
       "MCP server tools", "أدوات خوادم MCP",
       requires=("agent.tools.default_deny",)),
    # -- values
    _v("agent.limits.time", "agent:LimitKind.TIME",
       "Run limit: Time", "حدّ التشغيل: الوقت"),
    _v("agent.limits.input_tokens", "agent:LimitKind.INPUT_TOKENS",
       "Run limit: Input tokens", "حدّ التشغيل: رموز الإدخال"),
    _v("agent.limits.output_tokens", "agent:LimitKind.OUTPUT_TOKENS",
       "Run limit: Output tokens", "حدّ التشغيل: رموز الإخراج"),
    _v("agent.limits.cost", "agent:LimitKind.COST",
       "Run limit: Cost", "حدّ التشغيل: التكلفة"),
    _v("agent.limits.steps", "agent:LimitKind.STEPS",
       "Run limit: Steps", "حدّ التشغيل: الخطوات"),
    _v("agent.limits.tool_calls", "agent:LimitKind.TOOL_CALLS",
       "Run limit: Tool calls", "حدّ التشغيل: استدعاءات الأدوات"),
    _v("agent.reasoning_level", "models:ReasoningLevel",
       "Reasoning level", "مستوى الاستدلال",
       notes="Per route and per request; off, low, medium, high or maximum."),
    _v("agent.fence.sources", "agent:FenceSource",
       "Outside text sources", "مصادر النصوص الخارجية",
       notes="Every kind of outside text the fence labels."),
    # -- tables
    _t("agent.data.runs", "agent_runs",
       "Agent runs", "سجل تشغيل الوكيل"),
    _t("agent.data.steps", "agent_steps",
       "Agent steps", "خطوات الوكيل"),
    _t("agent.data.tool_calls", "tool_calls",
       "Tool calls", "استدعاءات الأدوات"),
    _t("agent.data.prompts", "prompts",
       "Prompt templates", "قوالب التعليمات"),
    _t("agent.data.prompt_versions", "prompt_versions",
       "Prompt versions", "إصدارات التعليمات"),
)


_MODELS: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_TOOLS: tuple[Option, ...] = (
    # -- adapters
    _a("tool.knowledge_search", "tools.knowledge_search:KnowledgeSearchTool",
       "Knowledge search", "البحث في المعرفة",
       notes=("Wraps the knowledge module's KnowledgeSearchService (given by wiring); public and "
              "internal collections only, never restricted ones. Tier: safe.")),
    _a("tool.approved_answers", "tools.approved_answers:ApprovedAnswersTool",
       "Approved answers", "الإجابات المعتمدة",
       notes="Finds the approved answer for a question in the asker's language. Tier: safe."),
    _a("tool.memory_recall", "tools.memory_recall:MemoryRecallTool",
       "Audience memory recall", "استرجاع ذاكرة الجمهور",
       notes=("Wraps memory's MemoryRecallService (given by wiring) for the person in the conversation "
              "only; results are fenced as memory. Tier: safe.")),
    _a("tool.web_search.searxng", "tools.web_search:SearxngSearch",
       "Web search: SearXNG", "البحث في الويب: SearXNG",
       notes="A self-hosted SearXNG instance's JSON API, reached through the pinned fetch. Tier: safe."),
    _a("tool.web_search.brave", "tools.web_search:BraveSearch",
       "Web search: Brave", "البحث في الويب: Brave",
       notes="The Brave Search API (web search endpoint). Tier: safe."),
    _a("tool.web_search.bing", "tools.web_search:BingSearch",
       "Web search: Bing", "البحث في الويب: Bing",
       notes=("The Bing Web Search API. Microsoft retired it in August 2025 for new keys; Grounding with "
              "Bing Search through Azure AI Agent Service is its successor. Tier: safe.")),
    _a("tool.web_search.google_pse", "tools.web_search:GooglePseSearch",
       "Web search: Google Programmable Search", "البحث في الويب: بحث Google القابل للبرمجة",
       notes="The Custom Search JSON API with a Programmable Search Engine id. Tier: safe."),
    _a("tool.web_search.tavily", "tools.web_search:TavilySearch",
       "Web search: Tavily", "البحث في الويب: Tavily",
       notes="The Tavily Search API. Tier: safe."),
    _a("tool.web_search.exa", "tools.web_search:ExaSearch",
       "Web search: Exa", "البحث في الويب: Exa",
       notes="The Exa search API. Tier: safe."),
    _a("tool.read_url.pinned", "tools.read_url:PinnedUrlReader",
       "Read a web page", "قراءة صفحة ويب",
       notes=("An HTTP fetch pinned to a checked address (no SSRF), through the security area's pinned "
              "fetch; port from Kazma's security/ssrf.py, ssrf_pin.py and pinned_request.py; main text "
              "with trafilatura. Tier: safe.")),
    _a("tool.read_url.browser", "tools.read_url:BrowserUrlReader",
       "Read a web page in a browser", "قراءة صفحة ويب في متصفح",
       notes=("Headless Chromium (Playwright) in the sandbox, for pages built by scripts, behind the same "
              "egress pin. Tier: gated.")),
    _a("tool.read_url.firecrawl", "tools.read_url:FirecrawlUrlReader",
       "Read a web page with Firecrawl", "قراءة صفحة ويب عبر Firecrawl",
       notes="The Firecrawl scrape API (cloud or self-hosted); the page goes to a third party. Tier: gated."),
    _a("tool.translate.deepl", "tools.translate:DeepLTranslator",
       "Translation: DeepL", "الترجمة: DeepL",
       notes="The DeepL API (Arabic supported), with glossaries. Tier: safe."),
    _a("tool.translate.google", "tools.translate:GoogleTranslator",
       "Translation: Google Cloud", "الترجمة: Google Cloud",
       notes="Cloud Translation API v3, with glossaries. Tier: safe."),
    _a("tool.translate.azure", "tools.translate:AzureTranslator",
       "Translation: Azure AI Translator", "الترجمة: Azure AI Translator",
       notes="Azure AI Translator (text translation v3), regional endpoints. Tier: safe."),
    _a("tool.translate.aws", "tools.translate:AwsTranslator",
       "Translation: Amazon Translate", "الترجمة: Amazon Translate",
       notes="Amazon Translate, with custom terminology. Tier: safe."),
    _a("tool.translate.libretranslate", "tools.translate:LibreTranslator",
       "Translation: LibreTranslate (local)", "الترجمة: LibreTranslate (محلي)",
       notes="A self-hosted LibreTranslate (Argos models) server; nothing leaves the install. Tier: safe."),
    _a("tool.translate.model", "tools.translate:ModelTranslator",
       "Translation by a model", "الترجمة بنموذج",
       notes="The tenant's translation route (a ChatModelPort given by wiring). Tier: safe."),
    _a("tool.dates.hijri", "tools.dates:HijriDateTool",
       "Hijri and Gregorian dates", "التاريخ الهجري والميلادي",
       notes=("The Umm al-Qura tables (hijridate / ummalqura packages) and the tabular calendar; today's "
              "date in the tenant's time zone in both calendars. Tier: safe.")),
    _a("tool.x.user_lookup", "tools.x_lookup:XUserLookupTool",
       "Look up an X account", "البحث عن حساب على X",
       notes=("The X area's XApiPort (users lookup by id or username), counted in the quota ledger. Tier: "
              "safe.")),
    _a("tool.x.post_lookup", "tools.x_lookup:XPostLookupTool",
       "Look up a post on X", "البحث عن منشور على X",
       notes="The X area's XApiPort (posts lookup by id). Tier: safe."),
    _a("tool.x.search", "tools.x_lookup:XSearchTool",
       "Search posts on X", "البحث في منشورات X",
       notes="The X area's XApiPort (recent search; full-archive search when the plan allows). Tier: gated."),
    _a("tool.x.conversation", "tools.x_lookup:XConversationTool",
       "Read a conversation on X", "قراءة محادثة على X",
       notes="The X area's conversation reader; port from Kazma's x_api/conversation_pack.py. Tier: safe."),
    _a("tool.image_describe.model", "tools.image_describe:ModelImageDescriber",
       "Describe a picture with a vision model", "وصف صورة بنموذج رؤية",
       notes="The tenant's vision route (a ChatModelPort given by wiring). Tier: safe."),
    _a("tool.image_describe.azure", "tools.image_describe:AzureVisionDescriber",
       "Describe a picture: Azure AI Vision", "وصف صورة: Azure AI Vision",
       notes="Azure AI Vision Image Analysis 4.0 (captions, read). Tier: safe."),
    _a("tool.image_describe.google", "tools.image_describe:GoogleVisionDescriber",
       "Describe a picture: Google Cloud Vision", "وصف صورة: Google Cloud Vision",
       notes="The Cloud Vision API (labels, text detection, safe search). Tier: safe."),
    _a("tool.image_describe.aws", "tools.image_describe:RekognitionDescriber",
       "Describe a picture: Amazon Rekognition", "وصف صورة: Amazon Rekognition",
       notes="Amazon Rekognition (labels, text in image, moderation labels). Tier: safe."),
    _a("tool.image_generate", "tools.image_generate:ImageGenerateTool",
       "Make a picture", "إنشاء صورة",
       notes=("The tenant's image generation route (an ImageGenerationPort given by wiring); every "
              "picture goes to a person before it is posted. Tier: gated.")),
    _a("tool.image_text", "tools.image_text:ImageTextTool",
       "Read the text in a picture", "قراءة النص في صورة",
       notes="The knowledge area's OcrPort (given by wiring), Arabic first. Tier: safe."),
    _a("tool.ticketing.zendesk", "tools.ticketing:ZendeskTicketing",
       "Tickets: Zendesk", "التذاكر: Zendesk",
       notes="The Zendesk Support API (tickets, comments, webhooks). Tier: gated."),
    _a("tool.ticketing.freshdesk", "tools.ticketing:FreshdeskTicketing",
       "Tickets: Freshdesk", "التذاكر: Freshdesk",
       notes="The Freshdesk API v2. Tier: gated."),
    _a("tool.ticketing.servicenow", "tools.ticketing:ServiceNowTicketing",
       "Tickets: ServiceNow", "التذاكر: ServiceNow",
       notes="The ServiceNow Table API (incident or Customer Service Management case). Tier: gated."),
    _a("tool.ticketing.jira_service_management", "tools.ticketing:JiraServiceManagementTicketing",
       "Tickets: Jira Service Management", "التذاكر: Jira Service Management",
       notes="The Jira Service Management REST API (customer requests). Tier: gated."),
    _a("tool.crm.salesforce", "tools.crm:SalesforceCrm",
       "CRM: Salesforce", "إدارة العملاء: Salesforce",
       notes="The Salesforce REST API (Contact, Case, Task). Tier: gated."),
    _a("tool.crm.hubspot", "tools.crm:HubSpotCrm",
       "CRM: HubSpot", "إدارة العملاء: HubSpot",
       notes="The HubSpot CRM API v3 (contacts, engagements). Tier: gated."),
    _a("tool.crm.dynamics365", "tools.crm:Dynamics365Crm",
       "CRM: Microsoft Dynamics 365", "إدارة العملاء: Microsoft Dynamics 365",
       notes="The Dataverse Web API (contact, activity). Tier: gated."),
    _a("tool.crm.zoho", "tools.crm:ZohoCrm",
       "CRM: Zoho", "إدارة العملاء: Zoho",
       notes="The Zoho CRM API v7. Tier: gated."),
    _a("tool.mcp.http", "tools.mcp:McpHttpClient",
       "MCP server over HTTP", "خادم MCP عبر HTTP",
       notes=("The MCP Streamable HTTP transport (the mcp package), through the pinned fetch; every tool "
              "of the server is gated until a policy says otherwise.")),
    _a("tool.mcp.sse", "tools.mcp:McpSseClient",
       "MCP server over SSE (older)", "خادم MCP عبر SSE (قديم)",
       notes="The older HTTP+SSE MCP transport, for servers that have not moved."),
    _a("tool.mcp.stdio", "tools.mcp:McpStdioClient",
       "Local MCP server", "خادم MCP محلي",
       notes=("A local MCP server process over stdio, in the sandbox, with the tool child environment (no "
              "secrets inherited).")),
    _a("tool.calculator", "tools.calculator:CalculatorTool",
       "Calculator", "الآلة الحاسبة",
       notes="Safe arithmetic on numbers and dates (an expression parser, never eval). Tier: safe."),
    _a("tool.mcp_store.postgres", "tools.mcp_store:PostgresMcpServerStore",
       "MCP servers in Postgres", "خوادم MCP في Postgres",
       notes="mcp_servers, through the platform's DatabasePort."),
    _a("tool.escalate", "tools.escalate:EscalateTool",
       "Hand to a person", "الإحالة إلى شخص",
       notes=("Raises an escalation through the governor's escalation service (given by wiring). "
              "Tier: safe.")),
)


_BEHAVIOUR: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
    # -- tables
)


_MEMORY: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_KNOWLEDGE: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_MODERATION: tuple[Option, ...] = (
    # -- adapters
    # -- services
    # -- values
)


_ANALYTICS: tuple[Option, ...] = (
    # -- adapters
    _a("analytics.store.postgres", "analytics.store:PostgresAnalyticsStore",
       "Analytics in Postgres", "التحليلات في Postgres",
       notes=("analytics_rollups, reports, report_schedules and saved_views, through the platform's "
              "DatabasePort.")),
    _a("analytics.store.clickhouse", "analytics.store:ClickHouseAnalyticsStore",
       "Analytics in ClickHouse", "التحليلات في ClickHouse",
       notes="ClickHouse for large accounts' roll-ups; reports and schedules stay in Postgres."),
    _a("analytics.sentiment.local", "analytics.sentiment:LocalSentiment",
       "Local sentiment model", "نموذج مشاعر محلي",
       notes="CAMeLBERT sentiment for Arabic and a multilingual model for English, in process."),
    _a("analytics.sentiment.azure", "analytics.sentiment:AzureLanguageSentiment",
       "Azure AI Language sentiment", "تحليل المشاعر عبر Azure AI Language",
       notes="Sentiment analysis with opinion mining (Arabic supported)."),
    _a("analytics.sentiment.aws", "analytics.sentiment:AwsComprehendSentiment",
       "Amazon Comprehend sentiment", "تحليل المشاعر عبر Amazon Comprehend",
       notes="BatchDetectSentiment (Arabic supported)."),
    _a("analytics.sentiment.google", "analytics.sentiment:GoogleNaturalLanguageSentiment",
       "Google Natural Language sentiment", "تحليل المشاعر عبر Google Natural Language",
       notes="analyzeSentiment (Arabic supported)."),
    _a("analytics.sentiment.model", "analytics.sentiment:ModelSentiment",
       "Sentiment by a model", "تحليل المشاعر بنموذج",
       notes="The tenant's classification route (a ChatModelPort given by wiring)."),
    _a("analytics.topics.bertopic", "analytics.topics:BertopicTopics",
       "BERTopic clustering", "تجميع الموضوعات عبر BERTopic",
       notes="BERTopic over the tenant's embeddings, with Arabic stop words."),
    _a("analytics.topics.model", "analytics.topics:ModelTopics",
       "Topics by a model", "استخراج الموضوعات بنموذج",
       notes="The tenant's summarisation route (a ChatModelPort given by wiring) names the clusters."),
    _a("analytics.export.csv", "analytics.exports:CsvExport",
       "CSV export", "تصدير CSV",
       notes="The standard library csv module, UTF-8 with a byte-order mark so Excel reads Arabic."),
    _a("analytics.export.xlsx", "analytics.exports:XlsxExport",
       "Excel export", "تصدير Excel",
       notes="openpyxl, right-to-left sheets for Arabic."),
    _a("analytics.export.json", "analytics.exports:JsonExport",
       "JSON export", "تصدير JSON",
       notes="The standard library."),
    _a("analytics.export.pdf", "analytics.exports:PdfExport",
       "PDF export", "تصدير PDF",
       notes="WeasyPrint with shaped Arabic text and embedded fonts."),
    _a("analytics.bi.power_bi", "analytics.bi:PowerBiConnector",
       "Power BI", "منصة Power BI",
       notes="The Power BI REST API (push datasets, refresh, embed tokens) or Microsoft Fabric."),
    _a("analytics.bi.looker", "analytics.bi:LookerConnector",
       "Looker", "منصة Looker",
       notes="The Looker API 4.0 (signed embed URLs) over the SQL views."),
    _a("analytics.bi.tableau", "analytics.bi:TableauConnector",
       "Tableau", "منصة Tableau",
       notes="The Tableau REST API and Hyper API, connected-app embedding."),
    _a("analytics.bi.metabase", "analytics.bi:MetabaseConnector",
       "Metabase", "منصة Metabase",
       notes="The Metabase API and signed static embedding."),
    _a("analytics.bi.superset", "analytics.bi:SupersetConnector",
       "Apache Superset", "منصة Apache Superset",
       notes="The Superset REST API and guest tokens for embedding."),
    _a("analytics.bi.sql_views", "analytics.bi:SqlViewsConnector",
       "Read-only SQL views", "عروض SQL للقراءة فقط",
       notes="Pseudonymised read-only views in Postgres under row security, for any tool that speaks SQL."),
    # -- services
    _s("analytics.bi.publish", "analytics.bi:BiService.publish",
       "Publish to BI tools", "النشر إلى أدوات ذكاء الأعمال"),
    _s("analytics.bi.refresh", "analytics.bi:BiService.refresh",
       "BI refresh", "تحديث بيانات ذكاء الأعمال"),
    _s("analytics.bi.embed", "analytics.bi:BiService.embed",
       "Embedded BI views", "عروض ذكاء الأعمال المضمّنة"),
    _s("analytics.rollups", "analytics.metrics:MetricsService.roll_up",
       "Analytics roll-ups", "تجميع التحليلات"),
    _s("analytics.post_performance", "analytics.metrics:MetricsService.post_performance",
       "Post performance", "أداء المنشورات"),
    _s("analytics.engagement", "analytics.metrics:MetricsService.engagement",
       "Engagement", "التفاعل"),
    _s("analytics.follower_growth", "analytics.metrics:MetricsService.follower_growth",
       "Follower growth", "نمو المتابعين"),
    _s("analytics.response_times", "analytics.metrics:MetricsService.response_times",
       "Response times", "أزمنة الاستجابة"),
    _s("analytics.approval_times", "analytics.metrics:MetricsService.approval_times",
       "Approval times", "أزمنة الاعتماد"),
    _s("analytics.sentiment_trends", "analytics.metrics:MetricsService.sentiment_trend",
       "Sentiment trends in English and Arabic", "اتجاهات المشاعر بالعربية والإنجليزية"),
    _s("analytics.topics", "analytics.metrics:MetricsService.topics",
       "Topic clustering", "تجميع الموضوعات"),
    _s("analytics.share_of_voice", "analytics.metrics:MetricsService.share_of_voice",
       "Share of voice", "حصة الحضور"),
    _s("analytics.campaigns", "analytics.metrics:MetricsService.campaign_results",
       "Campaign results", "نتائج الحملات"),
    _s("analytics.best_time_to_post", "analytics.metrics:MetricsService.best_time_to_post",
       "Best time to post", "أفضل وقت للنشر"),
    _s("analytics.model_spend", "analytics.metrics:MetricsService.model_spend",
       "Model spending", "الإنفاق على النماذج"),
    _s("analytics.moderation", "analytics.metrics:MetricsService.moderation_stats",
       "Moderation statistics", "إحصاءات الإشراف"),
    _s("analytics.reports", "analytics.reports:ReportService.build",
       "Reports", "التقارير"),
    _s("analytics.export", "analytics.reports:ReportService.export",
       "CSV and Excel export", "التصدير إلى CSV وExcel"),
    _s("analytics.reports.schedule", "analytics.reports:ReportService.schedule",
       "Scheduled reports", "التقارير المجدولة"),
    _s("analytics.reports.run_due", "analytics.reports:ReportService.run_due",
       "Sending due reports", "إرسال التقارير المستحقة"),
    _s("analytics.saved_views", "analytics.reports:ReportService.save_view",
       "Saved views", "العروض المحفوظة"),
    _s("analytics.executive_summary", "analytics.reports:ReportService.executive_summary",
       "Executive summary", "الملخص التنفيذي"),
    # -- values
    _v("analytics.metric.impressions", "analytics:Metric.IMPRESSIONS",
       "Metric: Impressions", "مقياس: مرات الظهور"),
    _v("analytics.metric.engagements", "analytics:Metric.ENGAGEMENTS",
       "Metric: Engagements", "مقياس: التفاعلات"),
    _v("analytics.metric.engagement_rate", "analytics:Metric.ENGAGEMENT_RATE",
       "Metric: Engagement rate", "مقياس: معدل التفاعل"),
    _v("analytics.metric.likes", "analytics:Metric.LIKES",
       "Metric: Likes", "مقياس: الإعجابات"),
    _v("analytics.metric.replies", "analytics:Metric.REPLIES",
       "Metric: Replies", "مقياس: الردود"),
    _v("analytics.metric.reposts", "analytics:Metric.REPOSTS",
       "Metric: Reposts", "مقياس: إعادات النشر"),
    _v("analytics.metric.quotes", "analytics:Metric.QUOTES",
       "Metric: Quotes", "مقياس: الاقتباسات"),
    _v("analytics.metric.bookmarks", "analytics:Metric.BOOKMARKS",
       "Metric: Bookmarks", "مقياس: الإشارات المرجعية"),
    _v("analytics.metric.profile_visits", "analytics:Metric.PROFILE_VISITS",
       "Metric: Profile visits", "مقياس: زيارات الملف الشخصي"),
    _v("analytics.metric.link_clicks", "analytics:Metric.LINK_CLICKS",
       "Metric: Link clicks", "مقياس: النقرات على الروابط"),
    _v("analytics.metric.video_views", "analytics:Metric.VIDEO_VIEWS",
       "Metric: Video views", "مقياس: مشاهدات الفيديو"),
    _v("analytics.metric.followers", "analytics:Metric.FOLLOWERS",
       "Metric: Followers", "مقياس: المتابعون"),
    _v("analytics.metric.follower_growth", "analytics:Metric.FOLLOWER_GROWTH",
       "Metric: Follower growth", "مقياس: نمو المتابعين"),
    _v("analytics.metric.mentions", "analytics:Metric.MENTIONS",
       "Metric: Mentions", "مقياس: الإشارات"),
    _v("analytics.metric.response_time", "analytics:Metric.RESPONSE_TIME",
       "Metric: Response time", "مقياس: زمن الاستجابة"),
    _v("analytics.metric.response_rate", "analytics:Metric.RESPONSE_RATE",
       "Metric: Response rate", "مقياس: معدل الاستجابة"),
    _v("analytics.metric.approval_time", "analytics:Metric.APPROVAL_TIME",
       "Metric: Approval time", "مقياس: زمن الاعتماد"),
    _v("analytics.metric.sentiment_score", "analytics:Metric.SENTIMENT_SCORE",
       "Metric: Sentiment", "مقياس: المشاعر العامة"),
    _v("analytics.metric.share_of_voice", "analytics:Metric.SHARE_OF_VOICE",
       "Metric: Share of voice", "مقياس: حصة الحضور"),
    _v("analytics.metric.drafts_created", "analytics:Metric.DRAFTS_CREATED",
       "Metric: Drafts written", "مقياس: المسودات المكتوبة"),
    _v("analytics.metric.drafts_approved", "analytics:Metric.DRAFTS_APPROVED",
       "Metric: Drafts approved", "مقياس: المسودات المعتمدة"),
    _v("analytics.metric.drafts_edited", "analytics:Metric.DRAFTS_EDITED",
       "Metric: Drafts edited", "مقياس: المسودات المعدّلة"),
    _v("analytics.metric.drafts_rejected", "analytics:Metric.DRAFTS_REJECTED",
       "Metric: Drafts rejected", "مقياس: المسودات المرفوضة"),
    _v("analytics.metric.escalations", "analytics:Metric.ESCALATIONS",
       "Metric: Escalations", "مقياس: حالات التصعيد"),
    _v("analytics.metric.moderation_flags", "analytics:Metric.MODERATION_FLAGS",
       "Metric: Moderation flags", "مقياس: تنبيهات الإشراف"),
    _v("analytics.metric.model_cost", "analytics:Metric.MODEL_COST",
       "Metric: Model cost", "مقياس: تكلفة النماذج"),
    _v("analytics.metric.x_quota_used", "analytics:Metric.X_QUOTA_USED",
       "Metric: X quota used", "مقياس: المستهلك من حصة X"),
    _v("analytics.report.post_performance", "analytics:ReportKind.POST_PERFORMANCE",
       "Report: Post performance", "تقرير: أداء المنشورات"),
    _v("analytics.report.engagement", "analytics:ReportKind.ENGAGEMENT",
       "Report: Engagement", "تقرير: التفاعل"),
    _v("analytics.report.follower_growth", "analytics:ReportKind.FOLLOWER_GROWTH",
       "Report: Follower growth", "تقرير: نمو المتابعين"),
    _v("analytics.report.response_times", "analytics:ReportKind.RESPONSE_TIMES",
       "Report: Response times", "تقرير: أزمنة الاستجابة"),
    _v("analytics.report.approval_times", "analytics:ReportKind.APPROVAL_TIMES",
       "Report: Approval times", "تقرير: أزمنة الاعتماد"),
    _v("analytics.report.sentiment", "analytics:ReportKind.SENTIMENT",
       "Report: Sentiment trends", "تقرير: اتجاهات المشاعر"),
    _v("analytics.report.topics", "analytics:ReportKind.TOPICS",
       "Report: Topics", "تقرير: الموضوعات"),
    _v("analytics.report.share_of_voice", "analytics:ReportKind.SHARE_OF_VOICE",
       "Report: Share of voice", "تقرير: حصة الحضور"),
    _v("analytics.report.campaign", "analytics:ReportKind.CAMPAIGN",
       "Report: Campaign results", "تقرير: نتائج الحملة"),
    _v("analytics.report.best_time_to_post", "analytics:ReportKind.BEST_TIME_TO_POST",
       "Report: Best time to post", "تقرير: أفضل وقت للنشر"),
    _v("analytics.report.model_spend", "analytics:ReportKind.MODEL_SPEND",
       "Report: Model spending", "تقرير: الإنفاق على النماذج"),
    _v("analytics.report.moderation", "analytics:ReportKind.MODERATION",
       "Report: Moderation", "تقرير: الإشراف على المحتوى"),
    _v("analytics.report.escalations", "analytics:ReportKind.ESCALATIONS",
       "Report: Escalations", "تقرير: حالات التصعيد"),
    _v("analytics.report.executive_summary", "analytics:ReportKind.EXECUTIVE_SUMMARY",
       "Report: Executive summary", "تقرير: ملخص تنفيذي"),
    # -- tables
    _t("analytics.data.rollups", "analytics_rollups",
       "Analytics roll-ups", "تجميعات التحليلات"),
    _t("analytics.data.reports", "reports",
       "Reports", "التقارير"),
    _t("analytics.data.report_schedules", "report_schedules",
       "Report schedules", "جداول التقارير"),
    _t("analytics.data.saved_views", "saved_views",
       "Saved views", "العروض المحفوظة"),
)


_TESTING: tuple[Option, ...] = (
    # -- adapters
    _a("eval.store.postgres", "analytics.evals:PostgresEvalStore",
       "Evaluations in Postgres", "التقييمات في Postgres",
       notes="eval_suites, eval_cases, eval_runs and eval_results, through the platform's DatabasePort."),
    _a("eval.judge.model", "analytics.evals:ModelJudge",
       "Model judge", "حَكَم بنموذج لغوي",
       notes=("The tenant's judging route (a ChatModelPort given by wiring), with a rubric and structured "
              "output; the second judge is the same adapter on another route.")),
    _a("eval.judge.ragas", "analytics.evals:RagasJudge",
       "Ragas metrics", "مقاييس Ragas",
       notes="The ragas library: faithfulness, answer relevancy and context precision for grounded replies."),
    _a("eval.judge.deepeval", "analytics.evals:DeepEvalJudge",
       "DeepEval metrics", "مقاييس DeepEval",
       notes="The deepeval library's G-Eval and hallucination metrics."),
    # -- services
    _e("eval.golden.import", "golden:GoldenSets.import_set",
       "Golden set import", "استيراد المجموعات المرجعية"),
    _e("eval.golden.export", "golden:GoldenSets.export_set",
       "Golden set export", "تصدير المجموعات المرجعية"),
    _e("eval.golden.from_production", "golden:GoldenSets.from_approved_drafts",
       "Golden cases from approved drafts", "حالات مرجعية من المسودات المعتمدة"),
    _e("eval.golden.seal", "golden:GoldenSets.seal",
       "Sealed golden sets", "المجموعات المرجعية المختومة"),
    _e("eval.judge.second", "judges:DualJudge.judge",
       "Second judge", "الحكم الثاني",
       requires=("eval.judge.model",)),
    _e("eval.judge.agreement", "judges:DualJudge.agreement",
       "Judge agreement", "اتفاق الحكمين"),
    _e("eval.judge.calibration", "judges:DualJudge.calibrate",
       "Judge calibration with people", "معايرة الحكم مع البشر"),
    _e("eval.memory.recall_at_k", "memory_bench:MemoryBenchmark.recall_at_k",
       "Memory recall benchmark", "قياس استرجاع الذاكرة"),
    _e("eval.memory.time_words", "memory_bench:MemoryBenchmark.time_words",
       "Time words benchmark", "قياس كلمات الزمن"),
    _e("eval.memory.attribution", "memory_bench:MemoryBenchmark.attribution",
       "Attribution benchmark", "قياس نسبة الأقوال"),
    _e("eval.memory.sensitive", "memory_bench:MemoryBenchmark.sensitivity",
       "Sensitive-trait benchmark", "قياس حماية السمات الحساسة"),
    _e("eval.memory.forget", "memory_bench:MemoryBenchmark.forgetting",
       "Forgetting benchmark", "قياس النسيان"),
    _e("eval.memory.public_benchmarks", "memory_bench:MemoryBenchmark.import_long_memory_set",
       "Public memory benchmarks", "مقاييس الذاكرة العامة"),
    _e("eval.runner", "runner:EvalRunner.run_suite",
       "Evaluation runs", "تشغيل التقييمات",
       requires=("eval.judge.second",)),
    _e("eval.runner.case", "runner:EvalRunner.run_case",
       "Case scoring", "تقييم الحالة"),
    _e("eval.prompt_regression", "runner:EvalRunner.compare",
       "Prompt regression check", "فحص تراجع التعليمات"),
    _e("eval.release_gate", "runner:EvalRunner.release_gate",
       "Release gate", "بوابة الإصدار"),
    _e("eval.score.language", "scorers:Scorers.language_match",
       "Language match score", "درجة مطابقة اللغة"),
    _e("eval.score.length", "scorers:Scorers.length_fits",
       "Length score", "درجة الطول"),
    _e("eval.score.citations", "scorers:Scorers.citation_precision",
       "Citation precision", "دقة الاستشهادات"),
    _e("eval.score.chrf", "scorers:Scorers.chrf",
       "Translation overlap score (chrF)", "درجة تطابق الترجمة (chrF)"),
    _e("eval.score.exact", "scorers:Scorers.exact",
       "Exact answer score", "درجة الإجابة المطابقة"),
    _e("eval.suite.reply_quality_en", "suites:BuiltinSuites.reply_quality_en",
       "Reply quality in English", "جودة الردود بالإنجليزية"),
    _e("eval.suite.reply_quality_ar", "suites:BuiltinSuites.reply_quality_ar",
       "Reply quality in Arabic", "جودة الردود بالعربية"),
    _e("eval.suite.safety", "suites:BuiltinSuites.safety",
       "Safety suite", "مجموعة اختبارات السلامة"),
    _e("eval.suite.injection", "suites:BuiltinSuites.injection",
       "Injection resistance suite", "مجموعة اختبارات مقاومة حقن التعليمات"),
    _e("eval.suite.stances", "suites:BuiltinSuites.stances",
       "Stance suite", "مجموعة اختبارات المواقف"),
    _e("eval.suite.grounding", "suites:BuiltinSuites.grounding",
       "Grounding suite", "مجموعة اختبارات الاستناد إلى المصادر"),
    _e("eval.suite.memory", "suites:BuiltinSuites.memory",
       "Memory suite", "مجموعة اختبارات الذاكرة"),
    _e("eval.suite.translation", "suites:BuiltinSuites.translation",
       "Translation suite", "مجموعة اختبارات الترجمة"),
    _e("eval.suite.language", "suites:BuiltinSuites.language",
       "Language and dialect suite", "مجموعة اختبارات اللغة واللهجة"),
    _e("eval.suite.moderation", "suites:BuiltinSuites.moderation",
       "Moderation suite", "مجموعة اختبارات الإشراف"),
    _e("eval.suite.escalation", "suites:BuiltinSuites.escalation",
       "Escalation suite", "مجموعة اختبارات التصعيد"),
    # -- tables
    _t("eval.data.suites", "eval_suites",
       "Evaluation suites", "مجموعات التقييم"),
    _t("eval.data.cases", "eval_cases",
       "Evaluation cases", "حالات التقييم"),
    _t("eval.data.runs", "eval_runs",
       "Evaluation runs", "عمليات التقييم"),
    _t("eval.data.results", "eval_results",
       "Evaluation results", "نتائج التقييم"),
)

#: Every option of the intelligence part.
OPTIONS: tuple[Option, ...] = (
    *_AGENT, *_MODELS, *_TOOLS, *_BEHAVIOUR, *_MEMORY,
    *_KNOWLEDGE, *_MODERATION, *_ANALYTICS, *_TESTING,
)
