"""Prompt registries.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.agent.ports import (
    PromptRegistryPort,
    PromptState,
    PromptTemplate,
    PromptVersion,
    PromptVersionId,
)
from kazsocial.kernel.base import Adapter


class PostgresPromptRegistry(Adapter, PromptRegistryPort):
    """Prompt versions in Postgres. Stub: every method raises NotWired.

    prompts and prompt_versions, through the platform's DatabasePort; versions are never changed in
    place.
    """

    option_id = "agent.prompts.postgres"

    async def prompts(self, ctx: Context) -> tuple[PromptTemplate, ...]:
        self._not_wired()

    async def prompt_versions(self, ctx: Context, key: str) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def live_versions(self, ctx: Context, key: str, locale: Locale) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def save_prompt_version(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        self._not_wired()

    async def set_prompt_state(
        self, ctx: Context, version_id: PromptVersionId, state: PromptState, traffic_percent: int
    ) -> None:
        self._not_wired()


class FilePromptRegistry(Adapter, PromptRegistryPort):
    """Prompt files in a folder. Stub: every method raises NotWired.

    Read-only YAML files in a folder under version control, for organisations that review prompts as
    code.
    """

    option_id = "agent.prompts.files"

    async def prompts(self, ctx: Context) -> tuple[PromptTemplate, ...]:
        self._not_wired()

    async def prompt_versions(self, ctx: Context, key: str) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def live_versions(self, ctx: Context, key: str, locale: Locale) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def save_prompt_version(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        self._not_wired()

    async def set_prompt_state(
        self, ctx: Context, version_id: PromptVersionId, state: PromptState, traffic_percent: int
    ) -> None:
        self._not_wired()


class LangfusePromptRegistry(Adapter, PromptRegistryPort):
    """Langfuse prompt management. Stub: every method raises NotWired.

    Langfuse's prompt management API (self-hosted or cloud), with labels for A/B tests.
    """

    option_id = "agent.prompts.langfuse"

    async def prompts(self, ctx: Context) -> tuple[PromptTemplate, ...]:
        self._not_wired()

    async def prompt_versions(self, ctx: Context, key: str) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def live_versions(self, ctx: Context, key: str, locale: Locale) -> tuple[PromptVersion, ...]:
        self._not_wired()

    async def save_prompt_version(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        self._not_wired()

    async def set_prompt_state(
        self, ctx: Context, version_id: PromptVersionId, state: PromptState, traffic_percent: int
    ) -> None:
        self._not_wired()
