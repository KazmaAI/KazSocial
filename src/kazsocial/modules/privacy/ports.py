"""Privacy: data classes, retention, legal holds, data subject requests and consent.

Every table belongs to one :class:`DataClass` (``kazsocial.db.registry``). An
organisation sets retention per data class, and legal holds decide, per data
class, whether keeping a record or deleting it wins; the decision is logged.
"Forgetting is final" is one setting of this policy, not the whole of it.

Each area that keeps personal data offers an :class:`ErasurePort`, so a data
subject request reaches every copy through one service.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Port

DsrId = NewType("DsrId", UUID)
HoldId = NewType("HoldId", UUID)


class DataClass(StrEnum):
    """The kinds of data an organisation sets retention for."""

    SYSTEM = "system"
    ORGANISATION = "organisation"
    MEMBERS = "members"
    CREDENTIALS = "credentials"
    SESSIONS = "sessions"
    CONNECTED_ACCOUNTS = "connected_accounts"
    NETWORK_CONTENT = "network_content"
    PUBLISHED = "published"
    PRIVATE_MESSAGES = "private_messages"
    NETWORK_METRICS = "network_metrics"
    DRAFTS = "drafts"
    BEHAVIOUR = "behaviour"
    APPROVALS = "approvals"
    AGENT_TRACES = "agent_traces"
    PROMPTS = "prompts"
    AUDIENCE_MEMORY = "audience_memory"
    FORGET_LEDGER = "forget_ledger"
    FLOWS = "flows"
    KNOWLEDGE = "knowledge"
    MODEL_USAGE = "model_usage"
    MODERATION = "moderation"
    CHAT_MESSAGES = "chat_messages"
    NOTIFICATIONS = "notifications"
    SCHEDULING = "scheduling"
    JOBS = "jobs"
    EFFECTS = "effects"
    AUDIT = "audit"
    PRIVACY_RECORDS = "privacy_records"
    SECURITY = "security"
    EVENTS = "events"
    OBSERVABILITY = "observability"
    METERING = "metering"
    ANALYTICS = "analytics"
    MEDIA = "media"
    PLUGINS = "plugins"
    EVALS = "evals"
    BACKUPS = "backups"


class RetentionAction(StrEnum):
    DELETE = "delete"
    ANONYMISE = "anonymise"
    ARCHIVE = "archive"
    KEEP = "keep"


class HoldPrecedence(StrEnum):
    """Which wins when a legal hold meets a deletion (a request or a retention rule)."""

    HOLD_WINS = "hold_wins"
    DELETION_WINS = "deletion_wins"


class DsrKind(StrEnum):
    ACCESS = "access"
    EXPORT = "export"  # portability
    DELETE = "delete"
    RECTIFY = "rectify"
    RESTRICT = "restrict"
    OBJECT = "object"


class DsrStatus(StrEnum):
    RECEIVED = "received"
    VERIFYING = "verifying"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"  # some data is under a legal hold
    REJECTED = "rejected"


class SubjectKind(StrEnum):
    AUDIENCE_PERSON = "audience_person"  # an X user, keyed by X user id
    MEMBER = "member"
    EXTERNAL_CONTACT = "external_contact"


class LegalBasis(StrEnum):
    CONSENT = "consent"
    CONTRACT = "contract"
    LEGAL_OBLIGATION = "legal_obligation"
    VITAL_INTERESTS = "vital_interests"
    PUBLIC_TASK = "public_task"
    LEGITIMATE_INTERESTS = "legitimate_interests"


#: Traits never inferred about a person (docs/02-new-requirements.md, section 4). The one list:
#: memory's ``SensitiveTrait`` reuses these values, and ``memory_facts`` refuses an inferred fact in them.
SENSITIVE_CATEGORIES: frozenset[str] = frozenset({
    "health", "disability", "religion", "sect", "politics", "ethnicity", "tribe_or_lineage",
    "nationality", "immigration_status", "sexual_orientation", "sex_life", "gender_identity",
    "trade_union", "genetic", "biometric", "criminal_record", "financial_hardship", "children",
})


@dataclass(frozen=True, slots=True)
class DataSubject:
    kind: SubjectKind
    #: For an audience person "<network>:<their user id on it>", for a member their id,
    #: for a contact the verified address; never a handle.
    key: str


@dataclass(frozen=True, slots=True)
class RetentionRule:
    """``retention_policies``: how long one class of data is kept."""

    data_class: DataClass
    keep_days: int | None
    action: RetentionAction = RetentionAction.DELETE
    precedence: HoldPrecedence = HoldPrecedence.HOLD_WINS
    legal_basis: str = ""


@dataclass(frozen=True, slots=True)
class LegalHoldRecord:
    """``legal_holds``: a hold that stops deletion."""

    __columns__: ClassVar[dict[str, object]] = {"subject": ("subject_kind", "subject_key_hash")}

    id: HoldId
    reason: str
    placed_at: datetime
    data_classes: tuple[DataClass, ...] = ()
    subject: DataSubject | None = None
    case_ref: str | None = None
    released_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class DsrRecord:
    """``data_subject_requests``: a person's request about their data."""

    __columns__: ClassVar[dict[str, object]] = {"subject": ("subject_kind", "subject_key")}

    id: DsrId
    kind: DsrKind
    subject: DataSubject
    status: DsrStatus
    received_at: datetime
    due_at: datetime
    completed_at: datetime | None = None
    outcome: str = ""


@dataclass(frozen=True, slots=True)
class ConsentRecord:
    """``consent_records``: one consent given or withdrawn."""

    __columns__: ClassVar[dict[str, object]] = {"subject": ("subject_kind", "subject_key_hash")}

    subject: DataSubject
    purpose: str
    granted: bool
    recorded_at: datetime
    method: str = ""
    evidence_ref: str | None = None
    policy_version: str = ""


@dataclass(frozen=True, slots=True)
class ErasureReport:
    data_class: DataClass
    table: str
    affected: int
    #: Rows kept because a legal hold won.
    held: int = 0


@dataclass(frozen=True, slots=True)
class DeletionReceipt:
    """``deletion_receipts``: proof that a deletion was done."""

    dsr_id: DsrId | None
    reports: tuple[ErasureReport, ...]
    completed_at: datetime
    #: A hash over the reports, so the receipt can be checked later.
    digest: str = ""


@dataclass(frozen=True, slots=True)
class ProcessingActivity:
    """``processing_records``: one entry of the record of processing activities."""

    name: str
    purpose: str
    legal_basis: LegalBasis
    data_classes: tuple[DataClass, ...]
    subject_kinds: tuple[SubjectKind, ...]
    recipients: tuple[str, ...] = ()
    transfers: tuple[str, ...] = ()
    retention: str = ""
    security_measures: str = ""
    details: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class BreachRecord:
    """``breach_records``: a personal data breach, as the law profiles require it to be recorded."""

    id: UUID
    detected_at: datetime
    description: str
    data_classes: tuple[DataClass, ...]
    subjects_affected: int | None = None
    authority_notified_at: datetime | None = None
    subjects_notified_at: datetime | None = None


class PrivacyStorePort(Port):
    """Retention rules, holds, requests, consent, receipts, processing records and breaches."""

    @abstractmethod
    async def set_retention(self, ctx: Context, rule: RetentionRule) -> None:
        """Store the tenant's rule for one data class."""

    @abstractmethod
    async def retention_rules(self, ctx: Context) -> list[RetentionRule]:
        """Every rule of the tenant."""

    @abstractmethod
    async def place_hold(self, ctx: Context, hold: LegalHoldRecord) -> HoldId:
        """Store a legal hold."""

    @abstractmethod
    async def release_hold(self, ctx: Context, hold_id: HoldId, *, reason: str) -> None:
        """End a legal hold."""

    @abstractmethod
    async def active_holds(
        self, ctx: Context, *, subject: DataSubject | None = None
    ) -> list[LegalHoldRecord]:
        """Holds in force, for a subject or for the whole tenant."""

    @abstractmethod
    async def create_dsr(
        self, ctx: Context, kind: DsrKind, subject: DataSubject, *, due_at: datetime,
        channel: str = "web", source_ref: UUID | None = None,
    ) -> DsrId:
        """Record a data subject request. One ``source_ref`` (a message) makes one request."""

    @abstractmethod
    async def update_dsr(self, ctx: Context, dsr_id: DsrId, status: DsrStatus, *, outcome: str = "") -> None:
        """Move a request on."""

    @abstractmethod
    async def get_dsr(self, ctx: Context, dsr_id: DsrId) -> DsrRecord | None:
        """One request."""

    @abstractmethod
    async def list_dsrs(self, ctx: Context, *, status: DsrStatus | None = None) -> list[DsrRecord]:
        """The tenant's requests, by due date."""

    @abstractmethod
    async def record_consent(self, ctx: Context, record: ConsentRecord) -> UUID:
        """Store a grant or a withdrawal; earlier records stay as history."""

    @abstractmethod
    async def consents(self, ctx: Context, subject: DataSubject) -> list[ConsentRecord]:
        """A subject's consent history, newest first."""

    @abstractmethod
    async def write_receipt(self, ctx: Context, receipt: DeletionReceipt) -> UUID:
        """Store a deletion receipt."""

    @abstractmethod
    async def receipts(self, ctx: Context, dsr_id: DsrId) -> list[DeletionReceipt]:
        """Receipts of one request."""

    @abstractmethod
    async def put_activity(self, ctx: Context, activity: ProcessingActivity) -> UUID:
        """Add or replace an entry of the record of processing activities."""

    @abstractmethod
    async def activities(self, ctx: Context) -> list[ProcessingActivity]:
        """The record of processing activities."""

    @abstractmethod
    async def record_breach(self, ctx: Context, breach: BreachRecord) -> UUID:
        """Record a breach or update its notifications."""

    @abstractmethod
    async def breaches(self, ctx: Context) -> list[BreachRecord]:
        """Every recorded breach of the tenant."""


def network_key(subject: DataSubject) -> tuple[str, str] | None:
    """The network and the id in an audience person's key, or None for anyone else."""
    network, _, external = subject.key.partition(":")
    if subject.kind is not SubjectKind.AUDIENCE_PERSON or not network or not external:
        return None
    return network, external


class ErasurePort(Port):
    """What one area keeps about a person, and how it is exported, corrected or erased."""

    @abstractmethod
    async def count(self, ctx: Context, subject: DataSubject) -> list[ErasureReport]:
        """How much the area keeps about *subject*, per table."""

    @abstractmethod
    async def export(self, ctx: Context, subject: DataSubject) -> AsyncIterator[bytes]:
        """Everything the area keeps about *subject*, as JSON lines."""

    @abstractmethod
    async def erase(
        self, ctx: Context, subject: DataSubject, *, held: frozenset[DataClass] = frozenset()
    ) -> list[ErasureReport]:
        """Erase *subject* from every copy, after the forget ledger records it; keep held classes."""

    @abstractmethod
    async def rectify(self, ctx: Context, subject: DataSubject, changes: Mapping[str, object]) -> int:
        """Correct stored facts about *subject*; return the rows changed."""

    @abstractmethod
    async def restrict(self, ctx: Context, subject: DataSubject, *, restricted: bool) -> int:
        """Stop (or allow again) any use of *subject*'s data other than storage."""

    @abstractmethod
    async def expire(self, ctx: Context, data_class: DataClass, before: datetime) -> ErasureReport:
        """Apply retention: act on rows of *data_class* older than *before*."""

    @abstractmethod
    async def covered_tables(self, ctx: Context) -> list[str]:
        """The tables this eraser reaches."""


class PseudonymiserPort(Port):
    """Stable pseudonyms for the audience, so analytics and exports need no X user id."""

    @abstractmethod
    async def pseudonym(self, ctx: Context, subject: DataSubject) -> str:
        """A keyed, per-tenant pseudonym of *subject*."""

    @abstractmethod
    async def matches(self, ctx: Context, pseudonym: str, subject: DataSubject) -> bool:
        """Whether *pseudonym* belongs to *subject* (re-identification needs the subject)."""

    @abstractmethod
    async def rotate_key(self, ctx: Context) -> int:
        """Move to a new pseudonym key; return how many stored pseudonyms were rewritten."""

    @abstractmethod
    async def pseudonymise_rows(
        self, ctx: Context, rows: Sequence[Mapping[str, object]]
    ) -> list[dict[str, object]]:
        """A copy of *rows* with identifying fields replaced, for exports and analytics."""
