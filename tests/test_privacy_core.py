"""Consent, requests of people about their data, retention and lifted deletions.

Every person and word here is made up. No network and no database: services run
against small fakes, and the store against a recording session.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired, RefusedBeforeEffect
from kazsocial.modules.channels.adapters.subjects import ChannelSubjects
from kazsocial.modules.conversations.adapters.subjects import ConversationSubjects
from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore
from kazsocial.modules.governor.adapters.subjects import GovernorSubjects
from kazsocial.modules.knowledge.adapters.postgres import PostgresKnowledgeStore
from kazsocial.modules.memory.adapters.postgres import PostgresMemoryStore
from kazsocial.modules.moderation.adapters.subjects import ModerationSubjects
from kazsocial.modules.privacy.adapters.privacy import PostgresPrivacyStore
from kazsocial.modules.privacy.ports import (
    ConsentRecord,
    DataClass,
    DataSubject,
    DsrKind,
    DsrRecord,
    DsrStatus,
    ErasureReport,
    SubjectKind,
)
from kazsocial.modules.privacy.services.consent import ConsentService
from kazsocial.modules.privacy.services.holds import LegalHoldService
from kazsocial.modules.privacy.services.retention import RetentionService
from kazsocial.modules.privacy.services.subjects import DataSubjectService
from kazsocial.modules.privacy.words import question, read_answer, read_request, read_withdrawal

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "src" / "kazsocial" / "modules"
NOW = datetime(2026, 3, 18, tzinfo=timezone.utc)
PERSON = DataSubject(SubjectKind.AUDIENCE_PERSON, "sample:1001")


def _ctx(kind=ActorKind.SYSTEM, *permissions) -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(kind, uuid4()), trace_id="t",
                   permissions=frozenset(permissions))


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("text", ["yes", "Yes!", "I agree.", "نعم", "نعم، موافق", "أوافق"])
def test_only_a_clear_yes_is_consent(text) -> None:
    assert read_answer(text) is True


@pytest.mark.parametrize("text", ["ok thanks", "👍", "thanks", "تمام", "yes but not now", "sure", ""])
def test_anything_else_is_not_consent(text) -> None:
    assert read_answer(text) is None


@pytest.mark.parametrize("text", [
    "Forget me", "please stop remembering me", "انسني", "لو سمحت لا تتذكروني"])
def test_words_that_withdraw(text) -> None:
    assert read_withdrawal(text)


def test_dont_forget_me_does_not_withdraw() -> None:
    assert not read_withdrawal("don't forget me")


def test_the_question_is_asked_in_both_languages() -> None:
    assert "private" in question().en and "انسني" in question().ar


def test_a_request_is_read_from_the_words() -> None:
    assert read_request("delete my data") is DsrKind.DELETE
    assert read_request("أرسلوا لي بياناتي") is DsrKind.ACCESS
    assert read_request("where is my parcel") is None


class Store:
    def __init__(self, fail_on: str = "") -> None:
        self.records: list[ConsentRecord] = []
        self.fail_on = fail_on
        self.receipts_written: list = []
        self.status: list[DsrStatus] = []
        self.record = DsrRecord(uuid4(), DsrKind.DELETE, PERSON, DsrStatus.IN_PROGRESS, NOW, NOW)

    async def record_consent(self, ctx, record):
        if record.purpose == self.fail_on:
            raise RefusedBeforeEffect("Made-up failure.", reason="x")
        self.records.append(record)
        return uuid4()

    async def get_dsr(self, ctx, dsr_id):
        return self.record

    async def update_dsr(self, ctx, dsr_id, status, *, outcome=""):
        self.status.append(status)

    async def active_holds(self, ctx, *, subject=None):
        return []

    async def write_receipt(self, ctx, receipt):
        self.receipts_written.append(receipt)
        return uuid4()


def test_a_yes_in_private_records_both_purposes_with_evidence() -> None:
    store = Store()
    done = run(ConsentService(store).answer(
        _ctx(), PERSON, "yes", question_ref="q1", answer_ref="a1", private=True))
    assert done is True
    assert {r.purpose for r in store.records} == {"audience_memory", "store_private_text"}
    assert all(r.granted and r.evidence_ref and r.method == "private_message" for r in store.records)


def test_a_yes_in_public_records_nothing() -> None:
    store = Store()
    assert run(ConsentService(store).answer(
        _ctx(), PERSON, "yes", question_ref="q1", answer_ref="a1", private=False)) is None
    assert store.records == []


def test_one_failed_withdrawal_does_not_stop_the_other() -> None:
    store = Store(fail_on="audience_memory")
    with pytest.raises(RefusedBeforeEffect):
        run(ConsentService(store).withdraw(_ctx(), PERSON, "", method="private_message"))
    assert [r.purpose for r in store.records] == ["store_private_text"]


def test_a_member_needs_the_right_and_evidence_to_record_consent() -> None:
    record = ConsentRecord(PERSON, "audience_memory", True, NOW, "paper", "form-7")
    with pytest.raises(NotPermitted):
        run(ConsentService(Store()).grant(_ctx(ActorKind.MEMBER), record))
    with pytest.raises(RefusedBeforeEffect):
        run(ConsentService(Store()).grant(
            _ctx(ActorKind.MEMBER, "consent.manage"),
            ConsentRecord(PERSON, "audience_memory", True, NOW, "paper")))


class Eraser:
    async def erase(self, ctx, subject, *, held=frozenset()):
        return [ErasureReport(DataClass.AUDIENCE_MEMORY, "memory_facts", 2)]


class Broken:
    async def erase(self, ctx, subject, *, held=frozenset()):
        raise NotWired("knowledge.store.postgres")


def test_erasure_withdraws_first_and_says_what_it_did_not_reach() -> None:
    store = Store()
    receipt = run(DataSubjectService(store, [Broken(), Eraser()]).erase(_ctx(), uuid4()))
    assert {r.granted for r in store.records} == {False}
    assert receipt.reports[0].affected == 2 and receipt.digest
    assert store.status[-1] is DsrStatus.PARTIALLY_COMPLETED


def test_a_request_is_verified_only_by_the_account_that_writes() -> None:
    store = Store()
    service = DataSubjectService(store, [])
    assert run(service.verify_identity(_ctx(), uuid4(), evidence="sample:2002")) is False
    assert run(service.verify_identity(_ctx(), uuid4(), evidence="sample:1001")) is True


def test_a_member_without_the_right_places_no_hold() -> None:
    from kazsocial.modules.privacy.ports import LegalHoldRecord

    with pytest.raises(NotPermitted):
        run(PostgresPrivacyStore().place_hold(
            _ctx(ActorKind.MEMBER), LegalHoldRecord(uuid4(), "made up", NOW)))


def test_the_migrations_exist_for_lifted_deletions_and_failed_erasures() -> None:
    conv = (MODULES / "conversations/migrations/0054_memory_deletions.sql").read_text(encoding="utf-8")
    memory = (MODULES / "memory/migrations/0005_withdrawal_always.sql").read_text(encoding="utf-8")
    assert "function kazsocial_network_deletion_lifted" in conv
    assert "exception" in memory


def _sql(path: str) -> str:
    return (MODULES / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["access", "export", "erase", "rectify", "restrict", "object_to_processing"])
def test_a_member_without_the_right_handles_no_request(name: str) -> None:
    service = DataSubjectService(Store(), [])
    extra = ({},) if name == "rectify" else ()
    with pytest.raises(NotPermitted):
        run(getattr(service, name)(_ctx(ActorKind.MEMBER), uuid4(), *extra))


def test_reads_of_holds_rules_and_consents_need_a_right() -> None:
    member = _ctx(ActorKind.MEMBER)
    with pytest.raises(NotPermitted):
        run(ConsentService(Store()).has_consent(member, PERSON, "audience_memory"))
    with pytest.raises(NotPermitted):
        run(LegalHoldService(Store()).decide(member, DataClass.DRAFTS, None))
    with pytest.raises(NotPermitted):
        run(RetentionService(Store(), []).sweep(member, now=NOW))


def test_an_area_with_nothing_to_export_does_not_break_an_export() -> None:
    async def collect() -> list[bytes]:
        service = DataSubjectService(Store(), [PostgresKnowledgeStore()])
        return [line async for line in await service.export(_ctx(), uuid4())]

    assert run(collect()) == []


def test_an_erasure_on_request_uses_the_deletion_path_with_its_own_cause() -> None:
    sql = _sql("conversations/migrations/0055_erase_on_request.sql")
    assert "function kazsocial_erase_on_request" in sql
    assert "kazsocial_note_deletion" in sql and "kazsocial_legal_hold_keeps" in sql
    assert "'requested'" in sql and "erase_requested_at" in sql
    # The person stays: no tombstone of the person, only of their messages.
    assert "'person', 'deleted'" not in sql
    assert "kazsocial_requested_held" in _sql("memory/migrations/0006_requested_holds.sql")
    assert "kazsocial_requested_held" in _sql("flows/migrations/0020_requested_holds.sql")
    assert "kazsocial.erasure_cause" in _sql("channels/migrations/0015_requested_holds.sql")


#: A table that names a person and has no eraser, with the reason.
_NO_ERASER = {
    "conv_identity_links": "two row ids and a consent mark; no words",
    "conv_opt_out_reports": "a stop must still hold; ids only",
    "conv_edit_ids": "ids only, so that a deleted message stays deleted",
    "forget_ledger": "the record that the person was forgotten must outlive them",
    "governor_circuits": "an allow list of row ids; no words",
    "channel_links": "a member's own chat account, not an audience person",
    "channel_link_attempts": "a count of a chat user's link tries; no words",
}
_NAMES_A_PERSON = r"(?:person_id|other_person_id|external_user_id|chat_user_id|allowed_person_ids)"


def _tables_naming_a_person() -> set[str]:
    found: set[str] = set()
    for path in MODULES.glob("*/migrations/*.sql"):
        sql = path.read_text(encoding="utf-8")
        for match in re.finditer(r"^create table (\w+)\s*\((.*?)\n\);", sql, re.S | re.M):
            if re.search(rf"^\s+{_NAMES_A_PERSON}\b", match[2], re.M):
                found.add(match[1])
        for match in re.finditer(r"^alter table (\w+)([^;]*);", sql, re.M):
            if re.search(rf"add column {_NAMES_A_PERSON}\b", match[2]):
                found.add(match[1])
    return found


def test_every_table_that_names_a_person_has_an_eraser_or_a_reason() -> None:
    erasers = (
        ConversationSubjects(), PostgresMemoryStore(), PostgresFlowStore(), GovernorSubjects(),
        ModerationSubjects(), ChannelSubjects(), PostgresKnowledgeStore())

    async def covered() -> set[str]:
        return {table for eraser in erasers for table in await eraser.covered_tables(_ctx())}

    reached = run(covered())
    found = _tables_naming_a_person()
    assert found - reached - set(_NO_ERASER) == set()
    assert set(_NO_ERASER) <= found
    assert not set(_NO_ERASER) & reached
