"""Prompt registries.

Postgres stores versions and never rewrites their text. A file folder and Langfuse stay unwired:
each of their methods raises ``NotWired``.
"""

from __future__ import annotations

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Bilingual, Locale
from kazsocial.modules.agent.ports import (
    PromptId,
    PromptRegistryPort,
    PromptState,
    PromptTemplate,
    PromptVersion,
    PromptVersionId,
)
from kazsocial.modules.models.ports import ModelRole

_STORED = "The prompt version was not stored. لم تُحفظ نسخة التعليمات."
_MISSING = "The prompt is not stored. التعليمات غير محفوظة."
_COLUMNS = (
    "v.id, v.prompt_id, v.version, v.language, v.system_text, v.user_text, v.state, "
    "v.traffic_percent, v.variables, v.author_id, v.notes, v.created_at"
)


def _database(adapter: object):
    found = getattr(adapter, "config", {}).get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


def _title(en: object, ar: object) -> Bilingual:
    english = str(en or "").strip() or "Prompt"
    arabic = str(ar or "").strip()
    if not any("\u0600" <= ch <= "\u06ff" for ch in arabic):
        arabic = "تعليمات"
    return Bilingual(english, arabic)


def _version(row: dict) -> PromptVersion:
    language = row.get("language")
    variables = row.get("variables") or ()
    return PromptVersion(
        id=PromptVersionId(row["id"]),
        prompt_id=PromptId(row["prompt_id"]),
        version=int(row["version"]),
        system=str(row.get("system_text") or ""),
        user=str(row.get("user_text") or ""),
        state=PromptState(str(row["state"])),
        locale=Locale(str(language)) if language else None,
        variables=tuple(variables),
        traffic_percent=int(row.get("traffic_percent") or 0),
        created_at=row.get("created_at"),
        created_by=row.get("author_id"),
        note=str(row.get("notes") or ""),
    )


def _template(row: dict) -> PromptTemplate:
    return PromptTemplate(
        id=PromptId(row["id"]),
        key=str(row["key"]),
        title=_title(row.get("title_en"), row.get("title_ar")),
        role=ModelRole(str(row.get("role") or row.get("purpose") or "drafting")),
        description=str(row.get("description") or ""),
    )


class PostgresPromptRegistry(Adapter, PromptRegistryPort):
    """Prompt versions in Postgres.

    ``prompts`` and ``prompt_versions``. A version's text is inserted once and is not updated.
    """

    option_id = "agent.prompts.postgres"

    async def prompts(self, ctx: Context) -> tuple[PromptTemplate, ...]:
        database = _database(self)

        async def work(session):
            return await session.fetch_all(
                "select id, key, purpose, description, title_en, title_ar, role "
                "from prompts where tenant_id = %s order by key",
                (ctx.tenant_id,),
            )

        return tuple(_template(row) for row in await _read(database, ctx, work))

    async def prompt_versions(self, ctx: Context, key: str) -> tuple[PromptVersion, ...]:
        database = _database(self)

        async def work(session):
            return await session.fetch_all(
                f"select {_COLUMNS} from prompt_versions v "
                "join prompts p on p.tenant_id = v.tenant_id and p.id = v.prompt_id "
                "where v.tenant_id = %s and p.key = %s order by v.version desc",
                (ctx.tenant_id, key),
            )

        return tuple(_version(row) for row in await _read(database, ctx, work))

    async def live_versions(self, ctx: Context, key: str, locale: Locale) -> tuple[PromptVersion, ...]:
        database = _database(self)

        async def work(session):
            return await session.fetch_all(
                f"select {_COLUMNS} from prompt_versions v "
                "join prompts p on p.tenant_id = v.tenant_id and p.id = v.prompt_id "
                "where v.tenant_id = %s and p.key = %s "
                "and v.state in ('active', 'experiment') "
                "and (v.language is null or v.language = %s) order by v.version desc",
                (ctx.tenant_id, key, locale.value),
            )

        return tuple(_version(row) for row in await _read(database, ctx, work))

    async def save_prompt_version(self, ctx: Context, version: PromptVersion) -> PromptVersionId:
        database = _database(self)

        async def work(session) -> None:
            found = await session.fetch_one(
                "select id from prompts where tenant_id = %s and id = %s",
                (ctx.tenant_id, version.prompt_id),
            )
            if found is None:
                raise ConfigError(_MISSING)
            await session.execute(
                "insert into prompt_versions (id, tenant_id, prompt_id, version, language, "
                "system_text, user_text, state, traffic_percent, variables, author_id, notes) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    version.id, ctx.tenant_id, version.prompt_id, version.version,
                    version.locale.value if version.locale else None,
                    version.system, version.user, version.state.value, version.traffic_percent,
                    list(version.variables), version.created_by, version.note,
                ),
            )
            await session.execute(
                "update prompts set current_version = %s where tenant_id = %s and id = %s",
                (version.version, ctx.tenant_id, version.prompt_id),
            )

        await _write(database, ctx, work)
        return version.id

    async def set_prompt_state(
        self, ctx: Context, version_id: PromptVersionId, state: PromptState, traffic_percent: int,
    ) -> None:
        database = _database(self)
        if traffic_percent < 0 or traffic_percent > 100:
            raise ConfigError("The traffic share is not between 0 and 100. نسبة الحركة ليست بين 0 و 100.")

        async def work(session) -> None:
            await session.execute(
                "update prompt_versions set state = %s, traffic_percent = %s "
                "where tenant_id = %s and id = %s",
                (state.value, traffic_percent, ctx.tenant_id, version_id),
            )

        await _write(database, ctx, work)


async def _read(database, ctx, work):
    try:
        return await database.transaction(ctx, work)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(_MISSING) from exc


async def _write(database, ctx, work) -> None:
    try:
        await database.transaction(ctx, work)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(_STORED) from exc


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
