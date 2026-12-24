"""Versioned prompt templates, and A/B tests between versions."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.agent.ports import (
    AgentRecordPort,
    ExperimentOutcome,
    PromptRegistryPort,
    PromptVersion,
    PromptVersionId,
    RenderedPrompt,
)


class PromptService:
    """Renders prompts, picks a version for each conversation, and measures versions."""

    def __init__(self, registry: PromptRegistryPort, records: AgentRecordPort) -> None:
        self._registry = registry
        self._records = records

    async def render(
        self, ctx: Context, key: str, locale: Locale, variables: Mapping[str, str], conversation: str
    ) -> RenderedPrompt:
        """The messages of the version chosen for *conversation*, with *variables* filled."""
        not_wired("agent.prompts.render")

    async def choose_version(
        self, ctx: Context, key: str, locale: Locale, conversation: str
    ) -> PromptVersion:
        """The active version, or an experiment's, stable for one conversation."""
        not_wired("agent.prompts.ab_test")

    async def publish(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        """Add a new version; an older one is never changed."""
        not_wired("agent.prompts.versions")

    async def start_experiment(self, ctx: Context, version_id: PromptVersionId, traffic_percent: int) -> None:
        """Give a version a share of the traffic against the active one."""
        not_wired("agent.prompts.experiments")

    async def outcomes(self, ctx: Context, key: str) -> tuple[ExperimentOutcome, ...]:
        """How each live version fared: approved, edited, rejected, scored."""
        not_wired("agent.prompts.outcomes")

    async def roll_back(self, ctx: Context, key: str, version_id: PromptVersionId) -> None:
        """Make an older version active again."""
        not_wired("agent.prompts.rollback")
