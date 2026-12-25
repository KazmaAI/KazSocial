"""Consent, requests of people about their data, retention and lifted deletions.

Every person and word here is made up. No network and no database: services run
against small fakes, and the store against a recording session.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired, RefusedBeforeEffect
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
    conv = (MODULES / "conversations/migrations/0053_memory_deletions.sql").read_text(encoding="utf-8")
    memory = (MODULES / "memory/migrations/0005_withdrawal_always.sql").read_text(encoding="utf-8")
    assert "function kazsocial_network_deletion_lifted" in conv
    assert "exception" in memory
