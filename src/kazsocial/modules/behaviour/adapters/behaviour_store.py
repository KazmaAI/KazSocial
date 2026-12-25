"""Behaviour rules in Postgres.

A context bound to a workspace reads that workspace and what is
organisation-wide, and changes its own workspace only. Only a member with the
right changes anything; the database keeps each change as a version with the
member's id (0002), and the audit log says which record, never its words.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.kernel.text import fold
from kazsocial.modules.behaviour import defaults, rules
from kazsocial.modules.behaviour.ports import (
    BehaviourProfile,
    BehaviourStorePort,
    BrandVoice,
    BrandVoiceId,
    DialectReplyPolicy,
    EmojiPolicy,
    Formality,
    HashtagPolicy,
    LinkPolicy,
    Occasion,
    OccasionKind,
    Persona,
    PersonaId,
    RecordVersion,
    ReplyLanguagePolicy,
    ReplyLength,
    ReplyStyle,
    ReplyStyleId,
    ResponseTemplate,
    ResponseTemplateId,
    Stance,
    StanceDisclosure,
    StanceId,
    TemplateKind,
)
from kazsocial.modules.conversations.ports import ConnectedAccountId

#: Each record kind: its columns, and the right that changes it.
_KINDS = {
    "personas": ((
        "name", "description_en", "description_ar", "account_ids", "brand_voice_id", "default_language",
        "reply_language", "dialect_reply", "formality", "automation_disclosure_en",
        "automation_disclosure_ar", "archived"), "behaviour.manage"),
    "brand_voices": ((
        "name", "guidelines_en", "guidelines_ar", "preferred_words", "avoided_words", "examples", "emoji",
        "hashtags", "approved_hashtags", "links", "link_allowlist", "signature", "occasion", "archived"),
        "behaviour.manage"),
    "stances": ((
        "subject", "subject_folded", "terms", "view_en", "view_ar", "disclosure", "declared_by",
        "valid_from", "valid_to", "archived"), "stance.manage"),
    "reply_styles": ((
        "name", "length", "formality", "max_length", "address_by_name", "sign_off", "archived"),
        "behaviour.manage"),
    "response_templates": ((
        "name", "kind", "text_en", "text_ar", "variables", "occasion", "archived"), "template.manage"),
    "behaviour_occasions": ((
        "kind", "name_en", "name_ar", "starts_on", "ends_on", "country", "tone_note_en", "tone_note_ar",
        "archived"), "behaviour.manage"),
}
#: Columns stored as JSON.
_JSON = frozenset({"examples"})


def _missing() -> RefusedBeforeEffect:
    return RefusedBeforeEffect("There is no such record. لا يوجد سجل كهذا.", reason="not_found")


def _kind(kind: str) -> tuple[tuple[str, ...], str]:
    """The columns and the right of a record kind. Only these words reach a statement."""
    found = _KINDS.get(kind)
    if found is None:
        raise _missing()
    return found


def _both(row: Mapping, name: str, fallback: Bilingual | None = None) -> Bilingual | None:
    en, ar = row[f"{name}_en"], row[f"{name}_ar"]
    return Bilingual(en, ar) if en and ar else fallback


def _pair(value: Bilingual | None) -> tuple[str | None, str | None]:
    return (None, None) if value is None else (value.en, value.ar)


def _state(row: Mapping) -> str:
    """The record's version: when it was last written."""
    at = row.get("updated_at")
    return "" if at is None else at.isoformat()


def _persona(row: Mapping) -> Persona:
    voice = row["brand_voice_id"]
    return Persona(
        PersonaId(row["id"]), row["name"], _both(row, "description", defaults.persona().description),
        account_ids=tuple(ConnectedAccountId(a) for a in row["account_ids"]),
        brand_voice_id=None if voice is None else BrandVoiceId(voice),
        default_language=row["default_language"] or "ar",
        reply_language=ReplyLanguagePolicy(row["reply_language"]),
        dialect_reply=DialectReplyPolicy(row["dialect_reply"]), formality=Formality(row["formality"]),
        automation_disclosure=_both(row, "automation_disclosure"),
        workspace_id=None if row["workspace_id"] is None else WorkspaceId(row["workspace_id"]),
        archived=row["archived"], version=_state(row))


def _voice(row: Mapping) -> BrandVoice:
    return BrandVoice(
        BrandVoiceId(row["id"]), row["name"], _both(row, "guidelines", defaults.voice().guidelines),
        preferred_words=tuple(row["preferred_words"]), avoided_words=tuple(row["avoided_words"]),
        examples=tuple(row["examples"]), emoji=EmojiPolicy(row["emoji"]),
        hashtags=HashtagPolicy(row["hashtags"]), approved_hashtags=tuple(row["approved_hashtags"]),
        links=LinkPolicy(row["links"]), link_allowlist=tuple(row["link_allowlist"]),
        signature=row["signature"],
        occasion=None if row["occasion"] is None else OccasionKind(row["occasion"]),
        archived=row["archived"], version=_state(row))


def _stance(row: Mapping) -> Stance | None:
    view = _both(row, "view")
    if view is None or row["disclosure"] is None:
        return None  # Half a stance is no stance.
    return Stance(
        StanceId(row["id"]), row["subject"], tuple(row["terms"]), view,
        StanceDisclosure(row["disclosure"]),
        declared_by=None if row["declared_by"] is None else MemberId(row["declared_by"]),
        valid_from=row["valid_from"], valid_to=row["valid_to"], archived=row["archived"], version=_state(row))


def _style(row: Mapping) -> ReplyStyle:
    return ReplyStyle(
        ReplyStyleId(row["id"]), row["name"], ReplyLength(row["length"]), Formality(row["formality"]),
        max_chars=row["max_length"], address_by_name=row["address_by_name"],
        sign_off=row["sign_off"] or "", archived=row["archived"], version=_state(row))


def _template(row: Mapping) -> ResponseTemplate:
    return ResponseTemplate(
        ResponseTemplateId(row["id"]), TemplateKind(row["kind"] or "reply"), row["name"],
        Bilingual(row["text_en"], row["text_ar"]), variables=tuple(row["variables"]),
        occasion=None if row["occasion"] is None else OccasionKind(row["occasion"]),
        archived=row["archived"], version=_state(row))


def _occasion(row: Mapping) -> Occasion:
    return Occasion(
        OccasionKind(row["kind"]), Bilingual(row["name_en"], row["name_ar"]), row["starts_on"],
        row["ends_on"], country=row["country"], tone_note=_both(row, "tone_note"), id=row["id"],
        version=_state(row))


class PostgresBehaviourStore(Adapter, BehaviourStorePort):
    """Behaviour rules in Postgres.

    personas, brand_voices, stances, reply_styles, response_templates,
    behaviour_occasions and behaviour_versions, through the platform's DatabasePort.
    """

    option_id = "behaviour.store.postgres"

    async def _run(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The behaviour store needs a database. متجر السلوك يحتاج قاعدة بيانات.")
        return await database.transaction(ctx, work)

    # -- reading -------------------------------------------------------------

    async def _may_see(self, session, ctx: Context) -> None:
        """A member needs the right to see; the platform's own work is let in."""
        if ctx.actor.kind is ActorKind.SYSTEM:
            return
        if ctx.actor.kind is not ActorKind.MEMBER or not await session.fetch_value(
            "select kazsocial_member_may(%s, %s, %s, %s)",
            (ctx.tenant_id, ctx.actor.id, "behaviour.view", ctx.workspace_id),
        ):
            raise NotPermitted("behaviour.view")

    async def _rows(self, session, ctx: Context, table: str) -> list:
        # The workspace's own come before the organisation's.
        return await session.fetch_all(
            f"select * from {table} where tenant_id = %s and not archived "
            "and (workspace_id is null or workspace_id = %s) "
            "order by workspace_id nulls last, created_at, id limit 1000",
            (ctx.tenant_id, ctx.workspace_id))

    async def _list(self, ctx: Context, table: str, read) -> tuple:
        async def work(session):
            await self._may_see(session, ctx)
            return tuple(item for item in map(read, await self._rows(session, ctx, table)) if item)

        return await self._run(ctx, work)

    async def personas(self, ctx: Context) -> tuple[Persona, ...]:
        return await self._list(ctx, "personas", _persona)

    async def brand_voices(self, ctx: Context) -> tuple[BrandVoice, ...]:
        return await self._list(ctx, "brand_voices", _voice)

    async def stances(self, ctx: Context) -> tuple[Stance, ...]:
        return await self._list(ctx, "stances", _stance)

    async def reply_styles(self, ctx: Context) -> tuple[ReplyStyle, ...]:
        return await self._list(ctx, "reply_styles", _style)

    async def response_templates(
        self, ctx: Context, kind: TemplateKind | None
    ) -> tuple[ResponseTemplate, ...]:
        found = await self._list(ctx, "response_templates", _template)
        return tuple(item for item in found if kind is None or item.kind is kind)

    async def profile(self, ctx: Context, account_id: ConnectedAccountId, at: datetime) -> BehaviourProfile:
        """What the account speaks with; the drafting work reads it, whoever asked for a draft."""

        async def work(session):
            return [await self._rows(session, ctx, table) for table in (
                "personas", "brand_voices", "stances", "reply_styles", "response_templates")]

        people, voice_rows, stance_rows, style_rows, template_rows = await self._run(ctx, work)
        personas = [_persona(row) for row in people]
        persona = next((p for p in personas if account_id in p.account_ids), None) or next(
            (p for p in personas if not p.account_ids), None) or defaults.persona()
        voices = [v for v in map(_voice, voice_rows) if v.occasion is None]
        voice = next((v for v in voices if v.id == persona.brand_voice_id), None) or (
            voices[0] if voices else defaults.voice())
        stances = tuple(
            s for s in map(_stance, stance_rows)
            if s and (s.valid_from is None or s.valid_from <= at)
            and (s.valid_to is None or at < s.valid_to))
        return BehaviourProfile(
            account_id, at, persona, voice, stances,
            tuple(map(_style, style_rows)) + defaults.styles(),
            tuple(map(_template, template_rows)) + defaults.templates())

    async def confirmed_occasions(
        self, ctx: Context, start: date, end: date, country: str | None
    ) -> tuple[Occasion, ...]:
        async def work(session):
            rows = await session.fetch_all(
                "select * from behaviour_occasions where tenant_id = %s and not archived "
                "and (workspace_id is null or workspace_id = %s) and starts_on <= %s and ends_on >= %s "
                "and (country is null or %s::text is null or country = %s) order by starts_on, id",
                (ctx.tenant_id, ctx.workspace_id, end, start, country, country))
            return tuple(map(_occasion, rows))

        return await self._run(ctx, work)

    async def versions(self, ctx: Context, kind: str, record_id: UUID) -> tuple[RecordVersion, ...]:
        _kind(kind)

        async def work(session):
            await self._may_see(session, ctx)
            rows = await session.fetch_all(
                "select v.version, v.changed_by, v.created_at from behaviour_versions v "
                f"join {kind} r on r.tenant_id = v.tenant_id and r.id = v.record_id "
                "where v.tenant_id = %s and v.record_kind = %s and v.record_id = %s "
                "and (r.workspace_id is null or r.workspace_id = %s) order by v.version desc",
                (ctx.tenant_id, kind, record_id, ctx.workspace_id))
            return tuple(
                RecordVersion(
                    kind, record_id, row["version"], MemberId(row["changed_by"]), row["created_at"])
                for row in rows)

        return await self._run(ctx, work)

    # -- changing ------------------------------------------------------------

    async def _change(
        self, ctx: Context, table: str, record_id: UUID, write, version: str | None = None
    ) -> None:
        """With *version*, refuse a record that is no longer in that state ("" is a new one).

        Check the right, name the member for the version, write and audit, in one transaction."""
        _, permission = _kind(table)
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted(permission)

        async def work(session):
            row = await session.fetch_one(
                f"select workspace_id, updated_at from {table} "
                "where tenant_id = %s and id = %s for update",
                (ctx.tenant_id, record_id))
            workspace = ctx.workspace_id if row is None else row["workspace_id"]
            if ctx.workspace_id is not None and workspace != ctx.workspace_id:
                raise NotPermitted(permission)
            if not await session.fetch_value(
                "select kazsocial_member_may(%s, %s, %s, %s)",
                (ctx.tenant_id, ctx.actor.id, permission, workspace),
            ):
                raise NotPermitted(permission)
            if version is not None and version != ("" if row is None else _state(row)):
                raise RefusedBeforeEffect(
                    "It changed since you read it. تغيّر بعد أن قرأته.", reason="version")
            await session.execute(
                "select set_config('kazsocial.behaviour_member', %s, true)", (str(ctx.actor.id),))
            await write(session, row is not None, workspace)
            await session.fetch_value(
                "select kazsocial_audit_append(%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
                (ctx.tenant_id, "member", ctx.actor.id, workspace, "behaviour.changed", table,
                 str(record_id), "{}", ctx.trace_id))

        try:
            await self._run(ctx, work)
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise PolicyRefused(
                    "That name is taken. هذا الاسم مستخدم.", policy_id="behaviour.name") from None
            raise

    async def _save(
        self, ctx: Context, table: str, record_id: UUID, values: tuple, version: str
    ) -> None:
        columns, _ = _kind(table)
        marks = ["%s::jsonb" if c in _JSON else "%s" for c in columns]
        held = [json.dumps(v, ensure_ascii=False) if c in _JSON else v for c, v in zip(columns, values)]

        async def write(session, exists: bool, workspace) -> None:
            if exists:
                await session.execute(
                    f"update {table} set " + ", ".join(f"{c} = {m}" for c, m in zip(columns, marks))
                    + " where tenant_id = %s and id = %s", (*held, ctx.tenant_id, record_id))
            else:
                await session.execute(
                    f"insert into {table} (id, tenant_id, workspace_id, {', '.join(columns)}) "
                    f"values (%s, %s, %s, {', '.join(marks)})",
                    (record_id, ctx.tenant_id, workspace, *held))

        await self._change(ctx, table, record_id, write, version)

    async def save_persona(self, ctx: Context, persona: Persona) -> PersonaId:
        rules.check(persona)
        await self._save(ctx, "personas", persona.id, (
            persona.name, *_pair(persona.description), list(persona.account_ids), persona.brand_voice_id,
            persona.default_language, persona.reply_language.value, persona.dialect_reply.value,
            persona.formality.value, *_pair(persona.automation_disclosure), persona.archived),
            persona.version)
        return persona.id

    async def save_brand_voice(self, ctx: Context, voice: BrandVoice) -> BrandVoiceId:
        rules.check(voice)
        await self._save(ctx, "brand_voices", voice.id, (
            voice.name, *_pair(voice.guidelines), list(voice.preferred_words), list(voice.avoided_words),
            list(voice.examples), voice.emoji.value, voice.hashtags.value, list(voice.approved_hashtags),
            voice.links.value, list(voice.link_allowlist), voice.signature,
            None if voice.occasion is None else voice.occasion.value, voice.archived), voice.version)
        return voice.id

    async def save_stance(self, ctx: Context, stance: Stance) -> StanceId:
        rules.check(stance)
        terms = list(dict.fromkeys(t for t in map(fold, stance.terms) if t))
        await self._save(ctx, "stances", stance.id, (
            stance.subject, fold(stance.subject), terms, *_pair(stance.view), stance.disclosure.value,
            ctx.actor.id, stance.valid_from, stance.valid_to, stance.archived), stance.version)
        return stance.id

    async def save_reply_style(self, ctx: Context, style: ReplyStyle) -> ReplyStyleId:
        rules.check(style)
        await self._save(ctx, "reply_styles", style.id, (
            style.name, style.length.value, style.formality.value, style.max_chars, style.address_by_name,
            style.sign_off, style.archived), style.version)
        return style.id

    async def save_response_template(self, ctx: Context, template: ResponseTemplate) -> ResponseTemplateId:
        rules.check(template)
        await self._save(ctx, "response_templates", template.id, (
            template.name, template.kind.value, *_pair(template.text), list(template.variables),
            None if template.occasion is None else template.occasion.value,
            template.archived), template.version)
        return template.id

    async def save_occasion(self, ctx: Context, occasion_id: UUID, occasion: Occasion) -> UUID:
        rules.check(occasion)
        if occasion.end < occasion.start:
            raise RefusedBeforeEffect("The end is before the start. النهاية قبل البداية.", reason="bad_dates")
        await self._save(ctx, "behaviour_occasions", occasion_id, (
            occasion.kind.value, *_pair(occasion.name), occasion.start, occasion.end, occasion.country,
            *_pair(occasion.tone_note), False), occasion.version)
        return occasion_id

    async def _existing(
        self, ctx: Context, table: str, record_id: UUID, sql: str, params: tuple,
        version: str | None = None,
    ) -> None:
        async def write(session, exists: bool, workspace) -> None:
            if not exists or not await session.execute(sql, params):
                raise _missing()

        await self._change(ctx, table, record_id, write, version)

    async def archive(
        self, ctx: Context, kind: str, record_id: UUID, *, version: str | None = None
    ) -> None:
        _kind(kind)
        await self._existing(
            ctx, kind, record_id, f"update {kind} set archived = true where tenant_id = %s and id = %s",
            (ctx.tenant_id, record_id), version)

    async def restore(self, ctx: Context, kind: str, record_id: UUID, version: int) -> None:
        columns = ", ".join(_kind(kind)[0])
        await self._existing(
            ctx, kind, record_id,
            f"update {kind} set ({columns}) = (select {columns} from jsonb_populate_record("
            f"null::{kind}, v.snapshot)) from behaviour_versions v where {kind}.tenant_id = %s "
            f"and {kind}.id = %s and v.tenant_id = {kind}.tenant_id and v.record_kind = %s "
            f"and v.record_id = {kind}.id and v.version = %s",
            (ctx.tenant_id, record_id, kind, version))
