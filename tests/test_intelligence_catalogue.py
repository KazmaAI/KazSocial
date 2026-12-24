"""The intelligence part's catalogue: ids, prefixes, anchors, tables, and the brief it must cover.

No network, no database: these tests read the catalogue and import modules.
"""

from __future__ import annotations

from collections.abc import Iterable

from conftest import intelligence_options

from kazsocial.kernel.i18n import Bilingual
from kazsocial.options import anchors, gates
from kazsocial.options.model import Area, Option, Status

#: The intelligence options, with those that moved into the intelligence modules.
OPTIONS = intelligence_options()

PREFIXES = ("agent.", "behaviour.", "memory.", "knowledge.", "model.", "tool.", "moderation.", "analytics.",
            "eval.", "governor.", "approvals.")
AREAS = {Area.AGENT, Area.BEHAVIOUR, Area.MEMORY, Area.KNOWLEDGE, Area.MODELS, Area.TOOLS, Area.MODERATION,
         Area.ANALYTICS}

#: What the brief asks the intelligence part to declare from day 0. A removal fails here.
REQUIRED = frozenset((
    # models: providers, one adapter each
    """
    model.provider.openai_compatible model.provider.openai model.provider.azure_openai
    model.provider.anthropic model.provider.google_gemini model.provider.google_vertex
    model.provider.aws_bedrock model.provider.mistral model.provider.cohere model.provider.deepseek
    model.provider.qwen_dashscope model.provider.xai model.provider.groq model.provider.together
    model.provider.openrouter model.provider.ollama model.provider.vllm model.provider.llamacpp
    model.provider.lmstudio model.provider.hf_tgi
    """
    # models: roles and policies
    """
    model.role.drafting model.role.replying model.role.classification model.role.embeddings
    model.role.reranking model.role.moderation model.role.translation model.role.vision
    model.role.speech_to_text model.role.text_to_speech model.role.image_generation
    model.role.summarisation model.routing model.routing.fallbacks model.routing.fallback_notice
    model.budgets model.accounting model.prompt_caching model.structured_output model.streaming
    model.retry_policy model.policy.local_only model.policy.residency
    """
    # agent
    """
    agent.runtime.run agent.tools.registry agent.tools.default_deny governor.tools.tier.safe
    governor.tools.tier.gated governor.tools.tier.danger agent.context.build agent.limits.time
    agent.limits.input_tokens agent.limits.output_tokens agent.limits.cost agent.prompts.versions
    agent.prompts.ab_test agent.reasoning_level agent.draft.structured agent.reviewer agent.grounding
    agent.citations agent.language.detect agent.language.reply_in_asker_language
    agent.language.translate agent.dialect.read agent.fence agent.injection_screen
    """
    # behaviour
    """
    behaviour.personas behaviour.brand_voice behaviour.stances governor.subjects
    governor.subjects.level.allowed governor.subjects.level.careful governor.subjects.level.forbidden
    behaviour.reply_styles behaviour.response_templates governor.escalation.evaluate
    governor.escalation.trigger.complaint governor.escalation.trigger.legal
    governor.escalation.trigger.crisis governor.escalation.trigger.vip
    governor.escalation.trigger.threat governor.quiet_hours governor.blackout_periods
    governor.blackout.national_mourning governor.blackout.sensitive_date governor.posting_caps
    governor.crisis behaviour.occasion_tone behaviour.occasion.ramadan behaviour.policy.emoji
    behaviour.policy.hashtags behaviour.policy.links governor.engagement.verified_only
    governor.engagement.thresholds governor.engagement.ignore_bots governor.never_reply
    behaviour.disclaimers
    """
    # memory
    """
    memory.audience.see memory.audience.handles memory.write.episode memory.write.fact
    memory.attribution.speaker memory.attribution.provenance memory.changes memory.recall
    memory.recall.full_text memory.recall.vector memory.recall.rerank memory.recall.time_words
    memory.summaries memory.entities.graph memory.notes memory.forget.person memory.forget.fact
    memory.forget.text memory.forget.ledger memory.export.person memory.retention
    memory.retention.legal_hold memory.forget.x_deletion_sync memory.sensitive_guard
    memory.sensitive.health memory.sensitive.religion memory.sensitive.politics
    memory.sensitive.ethnicity memory.sensitive.sexual_orientation memory.quality
    eval.memory.recall_at_k
    """
    # knowledge
    """
    knowledge.collections knowledge.parser.pdf knowledge.parser.docx knowledge.parser.xlsx
    knowledge.parser.pptx knowledge.parser.html knowledge.parser.markdown knowledge.parser.text
    knowledge.parser.csv knowledge.ingest.web_page knowledge.ingest.sitemap knowledge.answers.match
    knowledge.chunking knowledge.embeddings knowledge.search knowledge.search.rerank knowledge.citations
    knowledge.versions knowledge.expiry knowledge.ingest.ocr knowledge.connector.sharepoint
    knowledge.connector.google_drive knowledge.connector.confluence knowledge.connector.notion
    knowledge.connector.s3
    """
    # tools
    """
    tool.knowledge_search tool.web_search.searxng tool.web_search.brave tool.web_search.bing
    tool.web_search.google_pse tool.read_url.pinned tool.translate.model tool.dates.hijri
    tool.image_describe.model tool.image_generate
    tool.ticketing.zendesk tool.ticketing.freshdesk tool.ticketing.servicenow
    tool.ticketing.jira_service_management tool.crm.salesforce tool.crm.hubspot tool.crm.dynamics365
    tool.mcp.http tool.mcp.stdio
    """
    # moderation
    """
    moderation.outgoing moderation.check.toxicity moderation.check.pii_leak
    moderation.check.defamation_risk moderation.check.off_brand moderation.check.political_sensitivity
    moderation.check.claims_needing_approval moderation.check.profanity_en moderation.check.profanity_ar
    moderation.check.link_safety moderation.incoming moderation.check.abuse moderation.check.threat
    moderation.check.spam moderation.check.bot moderation.check.crisis_signal moderation.check.self_harm
    moderation.incoming.escalation moderation.blocklist.words moderation.blocklist.users
    moderation.blocklist.domains moderation.provider.model moderation.provider.openai
    moderation.provider.azure_content_safety moderation.provider.local
    """
    # analytics
    """
    analytics.post_performance analytics.engagement analytics.follower_growth analytics.response_times
    analytics.approval_times analytics.sentiment_trends analytics.topics analytics.share_of_voice
    analytics.campaigns analytics.export.csv analytics.export.xlsx analytics.reports.schedule
    analytics.bi.power_bi analytics.bi.looker analytics.best_time_to_post
    """
    # evaluation
    """
    eval.suite.reply_quality_en eval.suite.reply_quality_ar eval.suite.safety eval.suite.memory
    eval.prompt_regression eval.golden.import eval.judge.model eval.judge.second
    """
).split())


def foreign_ids(options: Iterable[Option]) -> list[str]:
    """Ids outside the intelligence part's prefixes."""
    return [opt.id for opt in options if not opt.id.startswith(PREFIXES)]


def wrong_areas(options: Iterable[Option]) -> list[str]:
    """Options whose area is not the one their prefix names."""
    expected = {"agent": Area.AGENT, "behaviour": Area.BEHAVIOUR, "memory": Area.MEMORY,
                "knowledge": Area.KNOWLEDGE, "model": Area.MODELS, "tool": Area.TOOLS,
                "moderation": Area.MODERATION, "analytics": Area.ANALYTICS, "eval": "evals",
                "governor": "governor", "approvals": "governor"}
    return [opt.id for opt in options if expected.get(opt.id.split(".", 1)[0]) != opt.area]


def test_catalogue_has_no_problems_but_pending_tables() -> None:
    assert [p for p in anchors.problems(OPTIONS) if "table " not in p] == []


def test_table_anchors_use_the_documented_tables() -> None:
    doc = (gates.REPO_ROOT / "docs" / "06-architecture.md").read_text(encoding="utf-8")
    documented = gates.documented_tables(doc)
    tables = [opt.anchor.removeprefix("table:") for opt in OPTIONS if opt.anchor.startswith("table:")]
    assert tables and sorted(set(tables) - documented) == []


def test_ids_use_only_the_intelligence_prefixes() -> None:
    assert foreign_ids(OPTIONS) == []
    assert wrong_areas(OPTIONS) == []


def test_prefix_checks_catch_a_foreign_option() -> None:
    title = Bilingual("Sample", "عينة")
    bad = (Option("x.api.sample", Area.CHANNELS, title, "py:kazsocial.kernel.ids:new_id"),
           Option("memory.sample", Area.AGENT, title, "py:kazsocial.kernel.ids:new_id"))
    assert foreign_ids(bad) == ["x.api.sample"]
    assert wrong_areas(bad) == ["x.api.sample", "memory.sample"]


def test_every_intelligence_area_has_options() -> None:
    assert AREAS - {opt.area for opt in OPTIONS} == set()


def test_the_brief_is_covered() -> None:
    declared = {opt.id for opt in OPTIONS}
    assert sorted(REQUIRED - declared) == []


def test_titles_are_bilingual_and_not_copies() -> None:
    for opt in OPTIONS:
        assert opt.title.ar != opt.title.en, opt.id
        if opt.status is Status.WIRED:
            continue
        assert opt.status is Status.STUB, opt.id


def test_requires_stay_inside_the_part() -> None:
    declared = {opt.id for opt in OPTIONS}
    assert sorted({r for opt in OPTIONS for r in opt.requires} - declared) == []
