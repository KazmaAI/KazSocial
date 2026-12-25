"""Versioned prompt templates, and A/B tests between versions.

A conversation keeps the version it was given. A version's text is never
rewritten; a rollback activates an older row. The agent tables do not record
whether a person approved the draft, so those counts stay at zero.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.agent.ports import (
    AgentRecordPort,
    ExperimentOutcome,
    PromptRegistryPort,
    PromptState,
    PromptVersion,
    PromptVersionId,
    RenderedPrompt,
    RunQuery,
)
from kazsocial.modules.models.ports import ChatMessage, ContentPart, MessageRole, PartKind

_PLACE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_NO_VERSION = "No live prompt version is stored. لا نسخة تعليمات مفعّلة محفوظة."


def _fill(template: str, required: tuple[str, ...], variables: Mapping[str, str]) -> str:
    missing = [name for name in required if name not in variables]
    if missing:
        raise PolicyRefused(
            "A prompt variable was not given. متغير في التعليمات غير معطى.",
            policy_id="agent.prompts.render",
        )

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            return match.group(0)
        return variables[name].replace("<<<", "< < <")

    return _PLACE.sub(replace, template)


class PromptService:
    """Renders prompts, picks a version for each conversation, and measures versions."""

    def __init__(self, registry: PromptRegistryPort, records: AgentRecordPort) -> None:
        self._registry = registry
        self._records = records

    async def render(
        self, ctx: Context, key: str, locale: Locale, variables: Mapping[str, str], conversation: str,
    ) -> RenderedPrompt:
        """The messages of the version chosen for *conversation*, with *variables* filled."""
        version = await self.choose_version(ctx, key, locale, conversation)
        system = _fill(version.system, version.variables, variables)
        user = _fill(version.user, version.variables, variables)
        messages = [ChatMessage(
            role=MessageRole.SYSTEM, parts=(ContentPart(kind=PartKind.TEXT, text=system),),
        )]
        if user.strip():
            messages.append(ChatMessage(
                role=MessageRole.USER, parts=(ContentPart(kind=PartKind.TEXT, text=user),),
            ))
        return RenderedPrompt(version_id=version.id, messages=tuple(messages))

    async def choose_version(
        self, ctx: Context, key: str, locale: Locale, conversation: str,
    ) -> PromptVersion:
        """The active version, or an experiment's, stable for one conversation."""
        versions = await self._registry.live_versions(ctx, key, locale)
        if not versions:
            raise PolicyRefused(_NO_VERSION, policy_id="agent.prompts.ab_test")
        active = [item for item in versions if item.state is PromptState.ACTIVE]
        experiments = sorted(
            (item for item in versions if item.state is PromptState.EXPERIMENT),
            key=lambda item: item.version,
        )
        bucket = int.from_bytes(
            hashlib.sha256(conversation.encode("utf-8")).digest()[:2], "big",
        ) % 100
        cursor = 0
        for item in experiments:
            cursor += max(0, item.traffic_percent)
            if bucket < cursor:
                return item
        if active:
            return max(active, key=lambda item: item.version)
        if experiments:
            return experiments[0]
        return versions[0]

    async def publish(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        """Add a new version; an older one is never changed."""
        return await self._registry.save_prompt_version(ctx, version)

    async def start_experiment(
        self, ctx: Context, version_id: PromptVersionId, traffic_percent: int,
    ) -> None:
        """Give a version a share of the traffic against the active one."""
        if traffic_percent < 1 or traffic_percent > 99:
            raise PolicyRefused(
                "An experiment's share is between 1 and 99. حصة التجربة بين 1 و 99.",
                policy_id="agent.prompts.experiments",
            )
        await self._registry.set_prompt_state(
            ctx, version_id, PromptState.EXPERIMENT, traffic_percent,
        )

    async def outcomes(self, ctx: Context, key: str) -> tuple[ExperimentOutcome, ...]:
        """How each version fared. Approval is not stored on the agent tables."""
        versions = await self._registry.prompt_versions(ctx, key)
        runs = await self._records.find_runs(ctx, RunQuery(limit=50))
        found: list[ExperimentOutcome] = []
        for version in versions:
            count = sum(1 for run in runs if run.prompt_version_id == version.id)
            found.append(ExperimentOutcome(version.id, count, 0, 0, 0, None))
        return tuple(found)

    async def roll_back(self, ctx: Context, key: str, version_id: PromptVersionId) -> None:
        """Make an older version active again."""
        versions = await self._registry.prompt_versions(ctx, key)
        chosen = next((item for item in versions if item.id == version_id), None)
        if chosen is None:
            raise PolicyRefused(_NO_VERSION, policy_id="agent.prompts.rollback")
        await self._registry.set_prompt_state(ctx, version_id, PromptState.ACTIVE, 100)
        for item in versions:
            if item.id == version_id:
                continue
            if item.state in {PromptState.ACTIVE, PromptState.EXPERIMENT}:
                await self._registry.set_prompt_state(ctx, item.id, PromptState.RETIRED, 0)
