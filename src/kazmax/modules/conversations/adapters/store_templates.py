"""The templates a platform approved, in ``conv_message_templates``."""

from __future__ import annotations

from datetime import datetime, timezone

from kazmax.kernel.context import Context
from kazmax.kernel.errors import ConfigError
from kazmax.modules.conversations.adapters import store_sql
from kazmax.modules.conversations.ports import (
    ConnectedAccountId,
    MessageTemplateId,
    MessageTemplateRecord,
    NetworkId,
    TemplateName,
    TemplateStatus,
)


def _record(row: dict) -> MessageTemplateRecord:
    return MessageTemplateRecord(
        id=MessageTemplateId(row["id"]), account_id=ConnectedAccountId(row["account_id"]),
        network=NetworkId(str(row["network"])), external_id=str(row["external_id"]),
        name=str(row["name"]), language=str(row["language"]),
        status=TemplateStatus(str(row["status"])), approved_at=row["approved_at"],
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
        row = await session.fetch_one(
            "insert into conv_message_templates (id, tenant_id, account_id, network, "
            "external_id, name, language, status, approved_at, body) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (tenant_id, account_id, external_id) do update set "
            "name = excluded.name, language = excluded.language, status = excluded.status, "
            "approved_at = excluded.approved_at, body = excluded.body returning id",
            (
                record.id, ctx.tenant_id, record.account_id, str(record.network),
                record.external_id, record.name, record.language, record.status.value,
                approved_at, record.body,
            ),
        )
        return MessageTemplateId(row["id"])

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
            "where tenant_id = %s and account_id = %s and id = %s and status = 'approved'",
            (ctx.tenant_id, account_id, template_id),
        )
        return None if row is None else TemplateName(str(row["name"]), str(row["language"]))

    return await store_sql._db(adapter).transaction(ctx, work)
