"""Options of the tools module.

Moved from ``kazmax/options/areas/intelligence.py`` (areas tools); the ids keep their prefixes.
"""

from __future__ import annotations

from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.options import Option

_M = "tools"

OPTIONS: tuple[Option, ...] = (
    Option(
        'tool.knowledge_search',
        _M,
        B('Knowledge search', 'البحث في المعرفة'),
        'py:kazmax.modules.tools.adapters.knowledge_search:KnowledgeSearchTool',
        notes=("Wraps the knowledge module's KnowledgeSearchService (given by wiring); public and "
               'internal collections only, never restricted ones. Tier: safe.'),
    ),
    Option(
        'tool.approved_answers',
        _M,
        B('Approved answers', 'الإجابات المعتمدة'),
        'py:kazmax.modules.tools.adapters.approved_answers:ApprovedAnswersTool',
        notes="Finds the approved answer for a question in the asker's language. Tier: safe.",
    ),
    Option(
        'tool.memory_recall',
        _M,
        B('Audience memory recall', 'استرجاع ذاكرة الجمهور'),
        'py:kazmax.modules.tools.adapters.memory_recall:MemoryRecallTool',
        notes=("Wraps memory's MemoryRecallService (given by wiring) for the person in the "
               'conversation only; results are fenced as memory. Tier: safe.'),
    ),
    Option(
        'tool.web_search.searxng',
        _M,
        B('Web search: SearXNG', 'البحث في الويب: SearXNG'),
        'py:kazmax.modules.tools.adapters.web_search:SearxngSearch',
        notes="A self-hosted SearXNG instance's JSON API, reached through the pinned fetch. Tier: safe.",
    ),
    Option(
        'tool.web_search.brave',
        _M,
        B('Web search: Brave', 'البحث في الويب: Brave'),
        'py:kazmax.modules.tools.adapters.web_search:BraveSearch',
        notes='The Brave Search API (web search endpoint). Tier: safe.',
    ),
    Option(
        'tool.web_search.bing',
        _M,
        B('Web search: Bing', 'البحث في الويب: Bing'),
        'py:kazmax.modules.tools.adapters.web_search:BingSearch',
        notes=('The Bing Web Search API. Microsoft retired it in August 2025 for new keys; Grounding '
               'with Bing Search through Azure AI Agent Service is its successor. Tier: safe.'),
    ),
    Option(
        'tool.web_search.google_pse',
        _M,
        B('Web search: Google Programmable Search', 'البحث في الويب: بحث Google القابل للبرمجة'),
        'py:kazmax.modules.tools.adapters.web_search:GooglePseSearch',
        notes='The Custom Search JSON API with a Programmable Search Engine id. Tier: safe.',
    ),
    Option(
        'tool.web_search.tavily',
        _M,
        B('Web search: Tavily', 'البحث في الويب: Tavily'),
        'py:kazmax.modules.tools.adapters.web_search:TavilySearch',
        notes='The Tavily Search API. Tier: safe.',
    ),
    Option(
        'tool.web_search.exa',
        _M,
        B('Web search: Exa', 'البحث في الويب: Exa'),
        'py:kazmax.modules.tools.adapters.web_search:ExaSearch',
        notes='The Exa search API. Tier: safe.',
    ),
    Option(
        'tool.read_url.pinned',
        _M,
        B('Read a web page', 'قراءة صفحة ويب'),
        'py:kazmax.modules.tools.adapters.read_url:PinnedUrlReader',
        notes=("An HTTP fetch pinned to a checked address (no SSRF), through the security area's "
               "pinned fetch; port from Kazma's security/ssrf.py, ssrf_pin.py and pinned_request.py; "
               'main text with trafilatura. Tier: safe.'),
    ),
    Option(
        'tool.read_url.browser',
        _M,
        B('Read a web page in a browser', 'قراءة صفحة ويب في متصفح'),
        'py:kazmax.modules.tools.adapters.read_url:BrowserUrlReader',
        notes=('Headless Chromium (Playwright) in the sandbox, for pages built by scripts, behind the '
               'same egress pin. Tier: gated.'),
    ),
    Option(
        'tool.read_url.firecrawl',
        _M,
        B('Read a web page with Firecrawl', 'قراءة صفحة ويب عبر Firecrawl'),
        'py:kazmax.modules.tools.adapters.read_url:FirecrawlUrlReader',
        notes='The Firecrawl scrape API (cloud or self-hosted); the page goes to a third party. Tier: gated.',
    ),
    Option(
        'tool.translate.deepl',
        _M,
        B('Translation: DeepL', 'الترجمة: DeepL'),
        'py:kazmax.modules.tools.adapters.translate:DeepLTranslator',
        notes='The DeepL API (Arabic supported), with glossaries. Tier: safe.',
    ),
    Option(
        'tool.translate.google',
        _M,
        B('Translation: Google Cloud', 'الترجمة: Google Cloud'),
        'py:kazmax.modules.tools.adapters.translate:GoogleTranslator',
        notes='Cloud Translation API v3, with glossaries. Tier: safe.',
    ),
    Option(
        'tool.translate.azure',
        _M,
        B('Translation: Azure AI Translator', 'الترجمة: Azure AI Translator'),
        'py:kazmax.modules.tools.adapters.translate:AzureTranslator',
        notes='Azure AI Translator (text translation v3), regional endpoints. Tier: safe.',
    ),
    Option(
        'tool.translate.aws',
        _M,
        B('Translation: Amazon Translate', 'الترجمة: Amazon Translate'),
        'py:kazmax.modules.tools.adapters.translate:AwsTranslator',
        notes='Amazon Translate, with custom terminology. Tier: safe.',
    ),
    Option(
        'tool.translate.libretranslate',
        _M,
        B('Translation: LibreTranslate (local)', 'الترجمة: LibreTranslate (محلي)'),
        'py:kazmax.modules.tools.adapters.translate:LibreTranslator',
        notes='A self-hosted LibreTranslate (Argos models) server; nothing leaves the install. Tier: safe.',
    ),
    Option(
        'tool.translate.model',
        _M,
        B('Translation by a model', 'الترجمة بنموذج'),
        'py:kazmax.modules.tools.adapters.translate:ModelTranslator',
        notes="The tenant's translation route (a ChatModelPort given by wiring). Tier: safe.",
    ),
    Option(
        'tool.dates.hijri',
        _M,
        B('Hijri and Gregorian dates', 'التاريخ الهجري والميلادي'),
        'py:kazmax.modules.tools.adapters.dates:HijriDateTool',
        notes=('The Umm al-Qura tables (hijridate / ummalqura packages) and the tabular calendar; '
               "today's date in the tenant's time zone in both calendars. Tier: safe."),
    ),
    Option(
        'tool.x.user_lookup',
        _M,
        B('Look up an X account', 'البحث عن حساب على X'),
        'py:kazmax.modules.tools.adapters.x_lookup:XUserLookupTool',
        notes=("The X area's XApiPort (users lookup by id or username), counted in the quota ledger. "
               'Tier: safe.'),
    ),
    Option(
        'tool.x.post_lookup',
        _M,
        B('Look up a post on X', 'البحث عن منشور على X'),
        'py:kazmax.modules.tools.adapters.x_lookup:XPostLookupTool',
        notes="The X area's XApiPort (posts lookup by id). Tier: safe.",
    ),
    Option(
        'tool.x.search',
        _M,
        B('Search posts on X', 'البحث في منشورات X'),
        'py:kazmax.modules.tools.adapters.x_lookup:XSearchTool',
        notes="The X area's XApiPort (recent search; full-archive search when the plan allows). Tier: gated.",
    ),
    Option(
        'tool.x.conversation',
        _M,
        B('Read a conversation on X', 'قراءة محادثة على X'),
        'py:kazmax.modules.tools.adapters.x_lookup:XConversationTool',
        notes="The X area's conversation reader; port from Kazma's x_api/conversation_pack.py. Tier: safe.",
    ),
    Option(
        'tool.image_describe.model',
        _M,
        B('Describe a picture with a vision model', 'وصف صورة بنموذج رؤية'),
        'py:kazmax.modules.tools.adapters.image_describe:ModelImageDescriber',
        notes="The tenant's vision route (a ChatModelPort given by wiring). Tier: safe.",
    ),
    Option(
        'tool.image_describe.azure',
        _M,
        B('Describe a picture: Azure AI Vision', 'وصف صورة: Azure AI Vision'),
        'py:kazmax.modules.tools.adapters.image_describe:AzureVisionDescriber',
        notes='Azure AI Vision Image Analysis 4.0 (captions, read). Tier: safe.',
    ),
    Option(
        'tool.image_describe.google',
        _M,
        B('Describe a picture: Google Cloud Vision', 'وصف صورة: Google Cloud Vision'),
        'py:kazmax.modules.tools.adapters.image_describe:GoogleVisionDescriber',
        notes='The Cloud Vision API (labels, text detection, safe search). Tier: safe.',
    ),
    Option(
        'tool.image_describe.aws',
        _M,
        B('Describe a picture: Amazon Rekognition', 'وصف صورة: Amazon Rekognition'),
        'py:kazmax.modules.tools.adapters.image_describe:RekognitionDescriber',
        notes='Amazon Rekognition (labels, text in image, moderation labels). Tier: safe.',
    ),
    Option(
        'tool.image_generate',
        _M,
        B('Make a picture', 'إنشاء صورة'),
        'py:kazmax.modules.tools.adapters.image_generate:ImageGenerateTool',
        notes=("The tenant's image generation route (an ImageGenerationPort given by wiring); every "
               'picture goes to a person before it is posted. Tier: gated.'),
    ),
    Option(
        'tool.image_text',
        _M,
        B('Read the text in a picture', 'قراءة النص في صورة'),
        'py:kazmax.modules.tools.adapters.image_text:ImageTextTool',
        notes="The knowledge area's OcrPort (given by wiring), Arabic first. Tier: safe.",
    ),
    Option(
        'tool.ticketing.zendesk',
        _M,
        B('Tickets: Zendesk', 'التذاكر: Zendesk'),
        'py:kazmax.modules.tools.adapters.ticketing:ZendeskTicketing',
        notes='The Zendesk Support API (tickets, comments, webhooks). Tier: gated.',
    ),
    Option(
        'tool.ticketing.freshdesk',
        _M,
        B('Tickets: Freshdesk', 'التذاكر: Freshdesk'),
        'py:kazmax.modules.tools.adapters.ticketing:FreshdeskTicketing',
        notes='The Freshdesk API v2. Tier: gated.',
    ),
    Option(
        'tool.ticketing.servicenow',
        _M,
        B('Tickets: ServiceNow', 'التذاكر: ServiceNow'),
        'py:kazmax.modules.tools.adapters.ticketing:ServiceNowTicketing',
        notes='The ServiceNow Table API (incident or Customer Service Management case). Tier: gated.',
    ),
    Option(
        'tool.ticketing.jira_service_management',
        _M,
        B('Tickets: Jira Service Management', 'التذاكر: Jira Service Management'),
        'py:kazmax.modules.tools.adapters.ticketing:JiraServiceManagementTicketing',
        notes='The Jira Service Management REST API (customer requests). Tier: gated.',
    ),
    Option(
        'tool.crm.salesforce',
        _M,
        B('CRM: Salesforce', 'إدارة العملاء: Salesforce'),
        'py:kazmax.modules.tools.adapters.crm:SalesforceCrm',
        notes='The Salesforce REST API (Contact, Case, Task). Tier: gated.',
    ),
    Option(
        'tool.crm.hubspot',
        _M,
        B('CRM: HubSpot', 'إدارة العملاء: HubSpot'),
        'py:kazmax.modules.tools.adapters.crm:HubSpotCrm',
        notes='The HubSpot CRM API v3 (contacts, engagements). Tier: gated.',
    ),
    Option(
        'tool.crm.dynamics365',
        _M,
        B('CRM: Microsoft Dynamics 365', 'إدارة العملاء: Microsoft Dynamics 365'),
        'py:kazmax.modules.tools.adapters.crm:Dynamics365Crm',
        notes='The Dataverse Web API (contact, activity). Tier: gated.',
    ),
    Option(
        'tool.crm.zoho',
        _M,
        B('CRM: Zoho', 'إدارة العملاء: Zoho'),
        'py:kazmax.modules.tools.adapters.crm:ZohoCrm',
        notes='The Zoho CRM API v7. Tier: gated.',
    ),
    Option(
        'tool.mcp.http',
        _M,
        B('MCP server over HTTP', 'خادم MCP عبر HTTP'),
        'py:kazmax.modules.tools.adapters.mcp:McpHttpClient',
        notes=('The MCP Streamable HTTP transport (the mcp package), through the pinned fetch; every '
               'tool of the server is gated until a policy says otherwise.'),
    ),
    Option(
        'tool.mcp.sse',
        _M,
        B('MCP server over SSE (older)', 'خادم MCP عبر SSE (قديم)'),
        'py:kazmax.modules.tools.adapters.mcp:McpSseClient',
        notes='The older HTTP+SSE MCP transport, for servers that have not moved.',
    ),
    Option(
        'tool.mcp.stdio',
        _M,
        B('Local MCP server', 'خادم MCP محلي'),
        'py:kazmax.modules.tools.adapters.mcp:McpStdioClient',
        notes=('A local MCP server process over stdio, in the sandbox, with the tool child '
               'environment (no secrets inherited).'),
    ),
    Option(
        'tool.calculator',
        _M,
        B('Calculator', 'الآلة الحاسبة'),
        'py:kazmax.modules.tools.adapters.calculator:CalculatorTool',
        notes='Safe arithmetic on numbers and dates (an expression parser, never eval). Tier: safe.',
    ),
    Option(
        'tool.mcp_store.postgres',
        _M,
        B('MCP servers in Postgres', 'خوادم MCP في Postgres'),
        'py:kazmax.modules.tools.adapters.mcp_store:PostgresMcpServerStore',
        notes="mcp_servers, through the platform's DatabasePort.",
    ),
    Option(
        'tool.escalate',
        _M,
        B('Hand to a person', 'الإحالة إلى شخص'),
        'py:kazmax.modules.tools.adapters.escalate:EscalateTool',
        notes="Raises an escalation through the governor's escalation service (given by wiring). Tier: safe.",
    ),
)
