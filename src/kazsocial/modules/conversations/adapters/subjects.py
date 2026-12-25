"""What conversations keeps about one person, for their requests, and the digest they are known by.

``config`` holds ``database`` (a DatabasePort) and ``cipher`` (a CipherPort).
An erasure takes the words, the names and what was made from them; the row with the network's id
and the opt-out stays, so an opt-out is still honoured and the person may write again.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Mapping
from datetime import datetime

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, KazSocialError, RefusedBeforeEffect
from kazsocial.modules.privacy.ports import (
    DataClass,
    DataSubject,
    ErasurePort,
    ErasureReport,
    SubjectKind,
)

logger = logging.getLogger(__name__)

_PEOPLE = (
    "select id from conv_people where tenant_id = %s and network = %s and external_user_id = %s")
_RECTIFIABLE = ("display_name", "handle", "language")


def _split(subject: DataSubject) -> tuple[str, str]:
    network, _, external = subject.key.partition(":")
    if not network or not external:
        raise RefusedBeforeEffect(
            "A person is named by their network and id. يُعرَّف الشخص بمنصته ومعرّفه.",
            reason="bad_subject")
    return network, external


class ConversationSubjects(Adapter, ErasurePort):
    """A person's messages and names in conversations: count, export, erase."""

    option_id = "conversations.erasure.subjects"

    async def _run(self, ctx: Context, work):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
        return await database.transaction(ctx, work)

    async def digest(self, ctx: Context, subject: DataSubject) -> bytes:
        """The keyed digest of *subject*; an audience person's rows are marked with it."""
        cipher = self.config.get("cipher")
        if cipher is None:
            raise ConfigError(
                "The key that identifies a person is not configured. مفتاح تعريف الشخص غير مهيأ.")
        found = await cipher.blind_index(
            ctx, "conv_people", "subject_key_hash", f"{subject.kind.value}:{subject.key}")
        if subject.kind is SubjectKind.AUDIENCE_PERSON:
            network, external = _split(subject)

            async def work(session):
                await session.execute(
                    "update conv_people set subject_key_hash = %s where tenant_id = %s "
                    "and network = %s and external_user_id = %s "
                    "and subject_key_hash is distinct from %s",
                    (found, ctx.tenant_id, network, external, found))

            try:
                await self._run(ctx, work)
            except KazSocialError as exc:  # a withdrawal is recorded also when this fails
                logger.warning("A person was not marked with their digest: %s.", type(exc).__name__)
        return found

    async def _people(self, session, ctx: Context, subject: DataSubject) -> list:
        if subject.kind is not SubjectKind.AUDIENCE_PERSON:
            return []
        rows = await session.fetch_all(_PEOPLE, (ctx.tenant_id, *_split(subject)))
        return [row["id"] for row in rows]

    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        async def work(session):
            people = await self._people(session, ctx, subject)
            messages = await session.fetch_value(
                "select count(*) from conv_interactions where tenant_id = %s "
                "and person_id = any (%s)", (ctx.tenant_id, people))
            return [
                ErasureReport(DataClass.NETWORK_CONTENT, "conv_interactions", messages or 0),
                ErasureReport(DataClass.NETWORK_CONTENT, "conv_people", len(people)),
            ]

        return await self._run(ctx, work)

    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        async def work(session):
            people = await self._people(session, ctx, subject)
            params = (ctx.tenant_id, people)
            rows = [("person", row) for row in await session.fetch_all(
                "select network, external_user_id, handle, display_name, language, first_seen, "
                "last_seen, tags from conv_people where tenant_id = %s and id = any (%s)", params)]
            rows += [("handle", row) for row in await session.fetch_all(
                "select handle, seen_from, seen_to from conv_handles "
                "where tenant_id = %s and person_id = any (%s)", params)]
            rows += [("message", row) for row in await session.fetch_all(
                "select kind, visibility, occurred_at, text from conv_interactions "
                "where tenant_id = %s and person_id = any (%s) "
                "and (text_expires_at is null or text_expires_at > now()) "
                "order by occurred_at limit 10000", params)]
            return rows

        found = await self._run(ctx, work)

        async def stream() -> AsyncIterator[bytes]:
            for what, row in found:
                line = {"record": what, **dict(row)}
                yield json.dumps(line, ensure_ascii=False, default=str).encode() + b"\n"

        return stream()

    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        """The path of a network's deletion, with its own cause (migration 0055).

        *held* is not read: the database asks ``kazsocial_legal_hold_keeps`` for each message
        and each thing made from it, so a hold on one class keeps that class only.
        """
        if subject.kind is not SubjectKind.AUDIENCE_PERSON:
            return []
        # Also marks the person's rows, by which a hold on this one person is found.
        found = await self.digest(ctx, subject)

        async def work(session):
            people = await self._people(session, ctx, subject)
            done = kept = 0
            for person in people:
                # A row left unmarked would slip past a hold on this person.
                await session.execute(
                    "update conv_people set subject_key_hash = %s where tenant_id = %s "
                    "and id = %s and subject_key_hash is distinct from %s",
                    (found, ctx.tenant_id, person, found))
                row = await session.fetch_one(
                    "select done, kept from kazsocial_erase_on_request(%s, %s)",
                    (ctx.tenant_id, person))
                done += row["done"]
                kept += row["kept"]
            return [
                ErasureReport(DataClass.NETWORK_CONTENT, "conv_interactions", done, kept),
                ErasureReport(DataClass.NETWORK_CONTENT, "conv_people", len(people)),
            ]

        return await self._run(ctx, work)

    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        wanted = {key: str(value)[:200] for key, value in changes.items() if key in _RECTIFIABLE}
        if not wanted:
            return 0
        columns = ", ".join(f"{name} = %s" for name in wanted)

        async def work(session):
            people = await self._people(session, ctx, subject)
            return await session.execute(
                f"update conv_people set {columns} where tenant_id = %s and id = any (%s)",
                (*wanted.values(), ctx.tenant_id, people))

        return await self._run(ctx, work)

    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        async def work(session):
            people = await self._people(session, ctx, subject)
            return await session.execute(
                "update conv_people set restricted = %s where tenant_id = %s and id = any (%s)",
                (restricted, ctx.tenant_id, people))

        return await self._run(ctx, work)

    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        """Nothing here: conversations ages its own words by its own limits."""
        return ErasureReport(data_class, "conv_interactions", 0)

    async def covered_tables(self, ctx: Context) -> list[str]:
        return ["conv_people", "conv_handles", "conv_interactions"]
