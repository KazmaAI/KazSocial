"""The templates a platform approved, in ``conv_message_templates``."""

from __future__ import annotations

from datetime import datetime, timezone

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.conversations.adapters import store_sql
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId,
    MessageTemplateId,
    MessageTemplateRecord,
    NetworkId,
    TemplateName,
    TemplateStatus,
)


def _record(row: dict) -> MessageTemplateRecord:
    # A superseded revision is approved for nothing, whatever it once was.
    status = TemplateStatus.REJECTED if row["retired_at"] else TemplateStatus(str(row["status"]))
    return MessageTemplateRecord(
        id=MessageTemplateId(row["id"]), account_id=ConnectedAccountId(row["account_id"]),
        network=NetworkId(str(row["network"])), external_id=str(row["external_id"]),
        name=str(row["name"]), language=str(row["language"]),
        status=status, approved_at=row["approved_at"],
        body=str(row["body"]),
    )


def _checked(record: MessageTemplateRecord) -> MessageTemplateRecord:
    given = (record.external_id, record.name, record.language)
    if any(not value.strip() or value != store_sql._clean(value) for value in given):
        raise ConfigError(
            "A template needs its id, name and language. القالب يحتاج معرفه واسمه ولغته.",
        )
    if record.body != store_sql._clean(record.body) or (
        record.status is TemplateStatus.APPROVED and not record.body.strip()
    ):
        raise ConfigError(
            "An approved template needs its exact wording. القالب المعتمد يحتاج نصه الدقيق.",
        )
    return record


async def record_template(
    adapter, ctx: Context, record: MessageTemplateRecord,
) -> MessageTemplateId:
    record = _checked(record)
    approved_at = None
    if record.status is TemplateStatus.APPROVED:
        approved_at = record.approved_at or datetime.now(timezone.utc)

    async def work(session):
        # One writer at a time for one platform template.
        await session.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"template:{ctx.tenant_id}:{record.account_id}:{record.external_id}",),
        )
        live = await session.fetch_one(
            "select id, name, language, body from conv_message_templates "
            "where tenant_id = %s and account_id = %s and external_id = %s "
            "and retired_at is null for update",
            (ctx.tenant_id, record.account_id, record.external_id),
        )
        said = (record.name, record.language, record.body)
        if live is not None and live["body"] and (
            (live["name"], live["language"], live["body"]) != said
        ):
            # Other words, name or language: the recorded revision stays as
            # it was, approved no more, and this is a new one.
            await session.execute(
                "update conv_message_templates set retired_at = now() where id = %s",
                (live["id"],),
            )
            live = None
        if live is not None:
            await session.execute(
                "update conv_message_templates set name = %s, language = %s, status = %s, "
                "approved_at = %s, body = %s where id = %s",
                (*said[:2], record.status.value, approved_at, record.body, live["id"]),
            )
            return MessageTemplateId(live["id"])
        template_id = record.id
        if await session.fetch_value(
            "select exists (select 1 from conv_message_templates where id = %s)", (record.id,),
        ):
            template_id = new_id()
        await session.execute(
            "insert into conv_message_templates (id, tenant_id, account_id, network, "
            "external_id, name, language, status, approved_at, body) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                template_id, ctx.tenant_id, record.account_id, str(record.network),
                record.external_id, record.name, record.language, record.status.value,
                approved_at, record.body,
            ),
        )
        return MessageTemplateId(template_id)

    return await store_sql._db(adapter).transaction(ctx, work)


async def get_template(
    adapter, ctx: Context, template_id: MessageTemplateId,
) -> MessageTemplateRecord:
    async def work(session):
        row = await session.fetch_one(
            "select * from conv_message_templates where tenant_id = %s and id = %s",
            (ctx.tenant_id, template_id),
        )
        if row is None:
            raise store_sql._missing("template")
        return _record(row)

    return await store_sql._db(adapter).transaction(ctx, work)


async def template_name(
    adapter, ctx: Context, account_id: ConnectedAccountId, template_id: MessageTemplateId,
) -> TemplateName | None:
    async def work(session):
        row = await session.fetch_one(
            "select name, language from conv_message_templates "
            "where tenant_id = %s and account_id = %s and id = %s and status = 'approved' "
            "and retired_at is null",
            (ctx.tenant_id, account_id, template_id),
        )
        return None if row is None else TemplateName(str(row["name"]), str(row["language"]))

    return await store_sql._db(adapter).transaction(ctx, work)
