"""Memory of the audience: the people an account talks to on X, and what they said.

The rules every writer and reader follows:

* **A person is keyed by their X user id, never by their handle.** Handles
  change; their history is kept (``audience_handles``).
* **Every memory says where it came from and who said it.** A fact carries
  its provenance (an X post, a DM, a member's note) and its speaker. Outside
  text is never the organisation's own statement; the organisation's own
  posts are. A model's reading is never stored as the person's own words.
* **No sensitive trait is inferred or stored:** health, religion, politics,
  ethnicity, sexuality and the like (:class:`SensitiveTrait`).
* **Forgetting is final.** Every forget is written to the forget ledger
  first, and every writer asks the ledger before it writes, so nothing
  forgotten comes back. The ledger holds keyed digests, never the text it
  forgot.
* **Memory read back is outside text:** it reaches a model inside the data fence.

Designs from Kazma (same author, docs/01-from-kazma.md), rewritten for one
Postgres store: ``kazma-core/kazma_core/memory/`` -- ``belief_extractor``,
``own_words``, ``speakers``, ``outside_source``, ``changes``, ``recall``,
``query_terms``, ``time_words``, ``forget``, ``forget_journal``,
``entity_resolution`` and ``mention_match``.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, NewType
from uuid import UUID

from kazmax.kernel.context import Context
from kazmax.kernel.i18n import Bilingual
from kazmax.kernel.i18n import Bilingual as B
from kazmax.kernel.ids import MemberId
from kazmax.kernel.base import Port
from kazmax.modules.tenancy.ports import PageOf, PageRequest
from kazmax.ports.x import XAccountId

AudiencePersonId = NewType("AudiencePersonId", UUID)
EpisodeId = NewType("EpisodeId", UUID)
FactId = NewType("FactId", UUID)
EntityId = NewType("EntityId", UUID)
SummaryId = NewType("SummaryId", UUID)
NoteId = NewType("NoteId", UUID)
MergeProposalId = NewType("MergeProposalId", UUID)


class Provenance(StrEnum):
    """Where a memory came from."""

    X_POST = "x_post"  # a post by the person
    X_REPLY = "x_reply"
    X_MENTION = "x_mention"
    X_QUOTE = "x_quote"
    X_DM = "x_dm"
    X_PROFILE = "x_profile"  # the person's name, bio or location on X
    ORG_POST = "org_post"  # the organisation's own post: its own statement
    MEMBER_NOTE = "member_note"  # a staff member's note: the member's statement
    TICKET = "ticket"
    CRM = "crm"
    IMPORT = "import"
    MODEL_READING = "model_reading"  # a model's reading: never anyone's own words


class Speaker(StrEnum):
    """Who said it."""

    THE_PERSON = "the_person"  # the audience person themself
    ANOTHER_PERSON = "another_person"  # someone else on X, about the person
    THE_ORGANISATION = "the_organisation"  # only the organisation's own posts
    A_MEMBER = "a_member"  # a staff member, in a note
    THE_MODEL = "the_model"  # a reading, never a statement
    UNKNOWN = "unknown"


class EpisodeKind(StrEnum):
    MENTION = "mention"
    REPLY_TO_US = "reply_to_us"
    OUR_REPLY = "our_reply"
    QUOTE = "quote"
    DM_IN = "dm_in"
    DM_OUT = "dm_out"
    ESCALATION = "escalation"
    TICKET = "ticket"


class FactTopic(StrEnum):
    """What a fact is about. Sensitive traits are never a topic."""

    NAME = "name"
    PREFERRED_LANGUAGE = "preferred_language"
    RELATIONSHIP = "relationship"  # customer, partner, journalist, official
    PRODUCT_OR_SERVICE = "product_or_service"
    CASE = "case"  # a complaint, a request, an order
    PREFERENCE = "preference"
    CONTACT_PREFERENCE = "contact_preference"
    ORGANISATION = "organisation"  # where the person works, when they said so
    LOCATION = "location"  # city level at most, only when the person said it
    OTHER = "other"


class FactStatus(StrEnum):
    CURRENT = "current"
    SUPERSEDED = "superseded"
    ENDED = "ended"
    DISPUTED = "disputed"
    FORGOTTEN = "forgotten"


class ChangeReason(StrEnum):
    NEWER_STATEMENT = "newer_statement"
    CORRECTION = "correction"
    ENDED = "ended"
    MEMBER_EDIT = "member_edit"
    MERGE = "merge"


class SensitiveTrait(StrEnum):
    """Special categories that are never inferred and never stored.

    The values include every name in ``kazmax.modules.privacy.ports.SENSITIVE_CATEGORIES``
    (``tests/test_intelligence_memory.py`` holds them together), plus the
    categories that are sensitive in the Gulf: sect, tribe or lineage, nationality.
    """

    HEALTH = "health"
    DISABILITY = "disability"
    RELIGION = "religion"
    SECT = "sect"
    POLITICS = "politics"
    ETHNICITY = "ethnicity"
    TRIBE_OR_LINEAGE = "tribe_or_lineage"
    NATIONALITY = "nationality"
    IMMIGRATION_STATUS = "immigration_status"
    SEXUAL_ORIENTATION = "sexual_orientation"
    SEX_LIFE = "sex_life"
    GENDER_IDENTITY = "gender_identity"
    TRADE_UNION = "trade_union"
    BIOMETRIC = "biometric"
    GENETIC = "genetic"
    CRIMINAL_RECORD = "criminal_record"
    FINANCIAL_HARDSHIP = "financial_hardship"
    CHILDREN = "children"  # signs the person is a child


class EntityKind(StrEnum):
    PERSON = "person"
    ORGANISATION = "organisation"
    PRODUCT = "product"
    PLACE = "place"
    TOPIC = "topic"
    CAMPAIGN = "campaign"
    CASE = "case"


class HitKind(StrEnum):
    FACT = "fact"
    EPISODE = "episode"
    SUMMARY = "summary"
    NOTE = "note"
    ENTITY = "entity"


class RecallChannel(StrEnum):
    FULL_TEXT = "full_text"
    VECTOR = "vector"
    GRAPH = "graph"
    RECENT = "recent"


class ForgetScope(StrEnum):
    PERSON = "person"
    FACT = "fact"
    TEXT = "text"  # everything that mentions a text
    EPISODE = "episode"
    NOTE = "note"
    X_POST = "x_post"  # a post deleted on X
    X_USER = "x_user"  # an account deleted or suspended on X
    ENTITY = "entity"


class ForgetReason(StrEnum):
    PERSON_REQUEST = "person_request"  # a data subject request
    MEMBER_REQUEST = "member_request"
    X_DELETION = "x_deletion"
    X_COMPLIANCE = "x_compliance"
    RETENTION = "retention"
    LEGAL_ORDER = "legal_order"
    SENSITIVE_DATA = "sensitive_data"
    QUALITY = "quality"


class MatchForm(StrEnum):
    """The forms a forget by text may reach. Only the exact form is forgotten by default."""

    EXACT = "exact"
    PREFIXED = "prefixed"  # with a one-letter Arabic prefix, a prefix or a name of its own
    ARTICLE = "article"  # with the article added or taken away
    SPELLING = "spelling"  # another spelling of the same letters
    JOINED = "joined"  # written with or without a space


class MemoryDataClass(StrEnum):
    """Memory's data classes, each with its own retention rule."""

    AUDIENCE_PROFILE = "audience_profile"
    HANDLE_HISTORY = "handle_history"
    EPISODES = "episodes"
    FACTS = "facts"
    FACT_HISTORY = "fact_history"
    STAFF_NOTES = "staff_notes"
    SUMMARIES = "summaries"
    ENTITIES = "entities"
    VECTORS = "vectors"


class QualityCheck(StrEnum):
    DUPLICATE_FACTS = "duplicate_facts"
    CONTRADICTIONS = "contradictions"
    MISSING_PROVENANCE = "missing_provenance"
    WRONG_SPEAKER = "wrong_speaker"  # outside text filed as the organisation's
    LEDGER_BREACH = "ledger_breach"  # a forgotten memory came back
    SENSITIVE_LEAK = "sensitive_leak"
    HANDLE_KEYED = "handle_keyed"  # memory keyed by a handle instead of an id
    ORPHAN_VECTORS = "orphan_vectors"
    STALE_SUMMARIES = "stale_summaries"
    UNSYNCED_X_DELETIONS = "unsynced_x_deletions"


# -- values -----------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class AudiencePerson:
    """One person on X, as one of the organisation's X accounts knows them (``audience_people``)."""

    id: AudiencePersonId
    x_account_id: XAccountId
    x_user_id: str
    handle: str
    display_name: str = ""
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    language: str | None = None
    verified: bool = False
    followers: int | None = None
    suspected_bot: bool = False
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HandleRecord:
    handle: str
    seen_from: datetime
    seen_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class PeopleQuery:
    text: str = ""
    tag: str | None = None
    seen_since: datetime | None = None


@dataclass(frozen=True, slots=True)
class StaffNote:
    """A member's note about a person: the member's statement (``audience_notes``)."""

    id: NoteId
    person_id: AudiencePersonId
    author: MemberId
    text: str
    created_at: datetime
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Episode:
    """One interaction, as it happened (``memory_episodes``)."""

    id: EpisodeId
    person_id: AudiencePersonId
    kind: EpisodeKind
    text: str
    provenance: Provenance
    speaker: Speaker
    said_at: datetime
    x_post_id: str | None = None
    conversation_id: str | None = None
    language: str | None = None


@dataclass(frozen=True, slots=True)
class Fact:
    """A fact about a person, with where it came from and who said it (``memory_facts``)."""

    id: FactId
    person_id: AudiencePersonId | None
    topic: FactTopic
    subject: str
    predicate: str
    value: str
    provenance: Provenance
    speaker: Speaker
    recorded_at: datetime
    source_ref: str | None = None  # a post id, a DM event id, a note id
    quote: str = ""  # the words that hold it, as written
    confidence: float = 1.0
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    status: FactStatus = FactStatus.CURRENT
    language: str | None = None


@dataclass(frozen=True, slots=True)
class FactCandidate:
    """A fact a pass found, before the speaker, sensitivity and ledger checks."""

    topic: FactTopic
    subject: str
    predicate: str
    value: str
    quote: str
    speaker: Speaker
    provenance: Provenance
    confidence: float
    source_ref: str | None = None


@dataclass(frozen=True, slots=True)
class FactChange:
    """How a fact changed (``memory_fact_history``)."""

    fact_id: FactId
    reason: ChangeReason
    changed_at: datetime
    old_value: str | None
    new_value: str | None
    new_fact_id: FactId | None = None
    by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class PersonSummary:
    """A short account of a person (``memory_summaries``)."""

    id: SummaryId
    person_id: AudiencePersonId
    text: str
    language: str
    covers_until: datetime
    version: int = 1


@dataclass(frozen=True, slots=True)
class Entity:
    """A person, organisation, product, place or topic (``memory_entities``)."""

    id: EntityId
    kind: EntityKind
    name: str
    aliases: tuple[str, ...] = ()
    x_user_id: str | None = None


@dataclass(frozen=True, slots=True)
class EntityLink:
    """A relation between two entities (``memory_entity_links``)."""

    from_id: EntityId
    to_id: EntityId
    relation: str
    provenance: Provenance
    source_ref: str | None = None


@dataclass(frozen=True, slots=True)
class EntityGraph:
    entities: tuple[Entity, ...]
    links: tuple[EntityLink, ...]


@dataclass(frozen=True, slots=True)
class MergeProposal:
    """Two entities that may be one, waiting for a person: people are never merged on their own."""

    id: MergeProposalId
    keep: EntityId
    merge: EntityId
    reason: str
    score: float


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """The time a question asks about, read from its time words."""

    start: datetime | None
    end: datetime | None
    label: str = ""  # the words that set it, such as "last week" or "الأسبوع الماضي"


@dataclass(frozen=True, slots=True)
class IndexItem:
    """A memory as the index holds it (``memory_vectors``)."""

    kind: HitKind
    id: UUID
    person_id: AudiencePersonId | None
    text: str
    folded: str  # ``kazmax.kernel.text.fold`` of the text
    vector: tuple[float, ...] | None
    embedding_model: str
    said_at: datetime | None = None
    language: str | None = None


@dataclass(frozen=True, slots=True)
class MemorySearch:
    x_account_id: XAccountId
    person_id: AudiencePersonId | None = None
    terms: tuple[str, ...] = ()  # folded content words
    vector: tuple[float, ...] | None = None
    window: TimeWindow | None = None
    kinds: frozenset[HitKind] = frozenset(HitKind)
    as_of: datetime | None = None
    include_ended: bool = False
    limit: int = 20


@dataclass(frozen=True, slots=True)
class RecallHit:
    kind: HitKind
    id: UUID
    text: str
    score: float
    channels: frozenset[RecallChannel]
    provenance: Provenance
    speaker: Speaker
    said_at: datetime | None = None
    person_id: AudiencePersonId | None = None


@dataclass(frozen=True, slots=True)
class RecallResult:
    hits: tuple[RecallHit, ...]
    #: False when a channel failed or timed out; the agent is told so.
    complete: bool
    missing: frozenset[RecallChannel] = frozenset()
    window: TimeWindow | None = None


@dataclass(frozen=True, slots=True)
class ForgetKey:
    """What the ledger holds: a keyed digest of what was forgotten, never the text."""

    scope: ForgetScope
    digest: str


@dataclass(frozen=True, slots=True)
class ForgetEntry:
    """One forget, in order (``forget_ledger``)."""

    seq: int
    scope: ForgetScope
    reason: ForgetReason
    keys: tuple[ForgetKey, ...]
    forms: frozenset[MatchForm]
    requested_at: datetime
    requested_by: MemberId | None = None
    person_id: AudiencePersonId | None = None
    applied_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FormMatch:
    """A form of the text a forget would reach, with one example as stored."""

    form: MatchForm
    key: str
    example: str
    count: int


@dataclass(frozen=True, slots=True)
class ErasureCounts:
    facts: int = 0
    fact_history: int = 0
    episodes: int = 0
    notes: int = 0
    summaries: int = 0
    vectors: int = 0
    entities: int = 0
    handles: int = 0
    people: int = 0


@dataclass(frozen=True, slots=True)
class PersonExport:
    """Everything kept about one person (data subject access)."""

    person: AudiencePerson
    handles: tuple[HandleRecord, ...]
    episodes: tuple[Episode, ...]
    facts: tuple[Fact, ...]
    history: tuple[FactChange, ...]
    notes: tuple[StaffNote, ...]
    summary: PersonSummary | None
    entities: tuple[Entity, ...]
    exported_at: datetime


@dataclass(frozen=True, slots=True)
class QualityFinding:
    check: QualityCheck
    count: int
    sample_ids: tuple[UUID, ...] = ()
    detail: str = ""


@dataclass(frozen=True, slots=True)
class SensitiveFinding:
    trait: SensitiveTrait
    span: tuple[int, int]
    confidence: float


# -- ports ------------------------------------------------------------------

class AudienceStorePort(Port):
    """People, their handle history and members' notes (``audience_people``, ``audience_handles``,
    ``audience_notes``)."""

    @abstractmethod
    async def find_person(
        self, ctx: Context, x_account_id: XAccountId, x_user_id: str
    ) -> AudiencePerson | None:
        """The person with *x_user_id*, as *x_account_id* knows them."""

    @abstractmethod
    async def get_person(self, ctx: Context, person_id: AudiencePersonId) -> AudiencePerson:
        """One person."""

    @abstractmethod
    async def upsert_person(self, ctx: Context, person: AudiencePerson) -> AudiencePersonId:
        """Add or update a person, by X user id."""

    @abstractmethod
    async def find_people(
        self, ctx: Context, x_account_id: XAccountId, query: PeopleQuery, page: PageRequest
    ) -> PageOf[AudiencePerson]:
        """A page of the account's audience."""

    @abstractmethod
    async def record_handle(
        self, ctx: Context, person_id: AudiencePersonId, handle: str, seen_at: datetime
    ) -> None:
        """Note the handle a person used at *seen_at*."""

    @abstractmethod
    async def handle_history(self, ctx: Context, person_id: AudiencePersonId) -> tuple[HandleRecord, ...]:
        """Every handle a person used, newest first."""

    @abstractmethod
    async def add_note(self, ctx: Context, note: StaffNote) -> NoteId:
        """Add a member's note."""

    @abstractmethod
    async def notes(self, ctx: Context, person_id: AudiencePersonId) -> tuple[StaffNote, ...]:
        """Members' notes about a person."""


class EpisodeStorePort(Port):
    """Interactions as they happened (``memory_episodes``)."""

    @abstractmethod
    async def add_episode(self, ctx: Context, episode: Episode) -> EpisodeId:
        """Add one interaction. The writer has asked the forget ledger first."""

    @abstractmethod
    async def get_episode(self, ctx: Context, episode_id: EpisodeId) -> Episode:
        """One interaction."""

    @abstractmethod
    async def episodes(
        self, ctx: Context, person_id: AudiencePersonId, window: TimeWindow | None, limit: int
    ) -> tuple[Episode, ...]:
        """A person's interactions, newest first."""


class FactStorePort(Port):
    """Facts, and how they changed over time (``memory_facts``, ``memory_fact_history``)."""

    @abstractmethod
    async def add_fact(self, ctx: Context, fact: Fact) -> FactId:
        """Add a fact. The writer has asked the forget ledger first."""

    @abstractmethod
    async def replace_fact(self, ctx: Context, old_id: FactId, new: Fact, change: FactChange) -> FactId:
        """Close *old_id* and add *new* in one transaction, keeping the history."""

    @abstractmethod
    async def end_fact(self, ctx: Context, fact_id: FactId, change: FactChange) -> None:
        """Close a fact that stopped being true, keeping the history."""

    @abstractmethod
    async def get_fact(self, ctx: Context, fact_id: FactId) -> Fact:
        """One fact."""

    @abstractmethod
    async def facts(
        self, ctx: Context, person_id: AudiencePersonId, as_of: datetime | None, include_ended: bool
    ) -> tuple[Fact, ...]:
        """A person's facts, as they stood at *as_of* (now when None)."""

    @abstractmethod
    async def fact_history(self, ctx: Context, fact_id: FactId) -> tuple[FactChange, ...]:
        """How a fact changed, oldest first."""


class SummaryStorePort(Port):
    """Per-person summaries (``memory_summaries``)."""

    @abstractmethod
    async def save_summary(self, ctx: Context, summary: PersonSummary) -> SummaryId:
        """Store a new version of a person's summary."""

    @abstractmethod
    async def get_summary(self, ctx: Context, person_id: AudiencePersonId) -> PersonSummary | None:
        """A person's latest summary."""

    @abstractmethod
    async def stale_summaries(self, ctx: Context, limit: int) -> tuple[AudiencePersonId, ...]:
        """People whose summary is older than their newest memory."""


class EntityGraphPort(Port):
    """Entities and their links (``memory_entities``, ``memory_entity_links``)."""

    @abstractmethod
    async def upsert_entity(self, ctx: Context, entity: Entity) -> EntityId:
        """Add or update an entity."""

    @abstractmethod
    async def find_entities(
        self, ctx: Context, folded_name: str, kind: EntityKind | None
    ) -> tuple[Entity, ...]:
        """Entities whose name or alias folds to *folded_name*."""

    @abstractmethod
    async def link_entities(self, ctx: Context, link: EntityLink) -> None:
        """Add a link."""

    @abstractmethod
    async def neighbours(self, ctx: Context, entity_id: EntityId, depth: int) -> EntityGraph:
        """The graph around an entity, *depth* links deep."""

    @abstractmethod
    async def propose_merge(self, ctx: Context, proposal: MergeProposal) -> MergeProposalId:
        """Queue two entities that may be one, for a person to decide."""

    @abstractmethod
    async def pending_merges(self, ctx: Context) -> tuple[MergeProposal, ...]:
        """Merges waiting for a person."""

    @abstractmethod
    async def decide_merge(self, ctx: Context, proposal_id: MergeProposalId, approve: bool) -> None:
        """Merge, or keep apart."""


class MemoryIndexPort(Port):
    """Searching memory by words and by meaning (``memory_vectors``, full-text indexes)."""

    @abstractmethod
    async def index_items(self, ctx: Context, items: tuple[IndexItem, ...]) -> None:
        """Add or replace items in the index."""

    @abstractmethod
    async def search_words(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        """Full-text search on folded content words."""

    @abstractmethod
    async def search_meaning(self, ctx: Context, query: MemorySearch) -> tuple[RecallHit, ...]:
        """Nearest memories by vector."""

    @abstractmethod
    async def drop_from_index(self, ctx: Context, kind: HitKind, ids: tuple[UUID, ...]) -> int:
        """Remove items; the count removed."""


class ForgetLedgerPort(Port):
    """The forget ledger every writer asks first (``forget_ledger``)."""

    @abstractmethod
    async def refuses(self, ctx: Context, keys: tuple[ForgetKey, ...]) -> bool:
        """Whether the ledger keeps anything with one of *keys* out of memory."""

    @abstractmethod
    async def append_forget(self, ctx: Context, entry: ForgetEntry) -> int:
        """Record a forget before it changes anything; its sequence number."""

    @abstractmethod
    async def pending_forgets(self, ctx: Context) -> tuple[ForgetEntry, ...]:
        """Entries not yet applied, in order."""

    @abstractmethod
    async def mark_applied(self, ctx: Context, seq: int, counts: ErasureCounts) -> None:
        """Record that an entry was applied everywhere."""

    @abstractmethod
    async def forget_entries(
        self, ctx: Context, person_id: AudiencePersonId | None, since: datetime | None
    ) -> tuple[ForgetEntry, ...]:
        """Entries for a person, or all, since *since*."""


class MemoryLifecyclePort(Port):
    """Forgets, export, retention and quality across every memory table.

    A data subject request reaches memory through ``kazmax.modules.privacy.ports.ErasurePort``,
    which the memory store implements as well; it is written to the forget
    ledger first and applied by :meth:`apply_forget`.
    """

    @abstractmethod
    async def apply_forget(self, ctx: Context, entry: ForgetEntry) -> ErasureCounts:
        """Apply a forget to facts, history, episodes, notes, summaries, vectors and entities."""

    @abstractmethod
    async def preview_text_forget(
        self, ctx: Context, text: str, x_account_id: XAccountId | None
    ) -> tuple[FormMatch, ...]:
        """What forgetting *text* would reach, form by form, read only."""

    @abstractmethod
    async def export_person(self, ctx: Context, person_id: AudiencePersonId) -> PersonExport:
        """Everything kept about a person."""

    @abstractmethod
    async def expire_memory(self, ctx: Context, data_class: MemoryDataClass, before: datetime) -> int:
        """Remove *data_class* older than *before*; the count removed."""

    @abstractmethod
    async def quality_findings(self, ctx: Context, check: QualityCheck, limit: int) -> QualityFinding:
        """Run one quality check."""


class SensitiveTraitPort(Port):
    """Finding sensitive traits in a text, so they are never stored."""

    @abstractmethod
    async def find_sensitive(
        self, ctx: Context, text: str, language: str | None
    ) -> tuple[SensitiveFinding, ...]:
        """Every span of *text* that reveals a sensitive trait."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    Provenance: {
        Provenance.X_POST: B("Their post on X", "منشوره على X"),
        Provenance.X_REPLY: B("Their reply on X", "رده على X"),
        Provenance.X_MENTION: B("Their mention on X", "إشارته على X"),
        Provenance.X_QUOTE: B("Their quote on X", "اقتباسه على X"),
        Provenance.X_DM: B("Their direct message", "رسالته الخاصة"),
        Provenance.X_PROFILE: B("Their profile on X", "ملفه الشخصي على X"),
        Provenance.ORG_POST: B("Our own post", "منشورنا"),
        Provenance.MEMBER_NOTE: B("A staff note", "ملاحظة موظف"),
        Provenance.TICKET: B("A support ticket", "تذكرة دعم"),
        Provenance.CRM: B("The customer system", "نظام العملاء"),
        Provenance.IMPORT: B("An import", "استيراد"),
        Provenance.MODEL_READING: B("The model's reading", "استنتاج النموذج"),
    },
    Speaker: {
        Speaker.THE_PERSON: B("The person", "الشخص نفسه"),
        Speaker.ANOTHER_PERSON: B("Someone else", "شخص آخر"),
        Speaker.THE_ORGANISATION: B("Our organisation", "جهتنا"),
        Speaker.A_MEMBER: B("A staff member", "أحد الموظفين"),
        Speaker.THE_MODEL: B("The model", "النموذج"),
        Speaker.UNKNOWN: B("Unknown", "غير معروف"),
    },
    EpisodeKind: {
        EpisodeKind.MENTION: B("Mentioned us", "أشار إلينا"),
        EpisodeKind.REPLY_TO_US: B("Replied to us", "ردّ علينا"),
        EpisodeKind.OUR_REPLY: B("We replied", "رددنا عليه"),
        EpisodeKind.QUOTE: B("Quoted us", "اقتبس منا"),
        EpisodeKind.DM_IN: B("Sent us a message", "أرسل إلينا رسالة"),
        EpisodeKind.DM_OUT: B("We sent a message", "أرسلنا إليه رسالة"),
        EpisodeKind.ESCALATION: B("Handed to a person", "أُحيل إلى شخص"),
        EpisodeKind.TICKET: B("Support ticket", "تذكرة دعم"),
    },
    FactTopic: {
        FactTopic.NAME: B("Name", "الاسم"),
        FactTopic.PREFERRED_LANGUAGE: B("Preferred language", "اللغة المفضلة"),
        FactTopic.RELATIONSHIP: B("Relationship to us", "علاقته بنا"),
        FactTopic.PRODUCT_OR_SERVICE: B("Product or service", "منتج أو خدمة"),
        FactTopic.CASE: B("Case or request", "حالة أو طلب"),
        FactTopic.PREFERENCE: B("Preference", "تفضيل"),
        FactTopic.CONTACT_PREFERENCE: B("How to reach them", "طريقة التواصل المفضلة"),
        FactTopic.ORGANISATION: B("Organisation", "الجهة التي يعمل بها"),
        FactTopic.LOCATION: B("City", "المدينة"),
        FactTopic.OTHER: B("Other", "أخرى"),
    },
    FactStatus: {
        FactStatus.CURRENT: B("Current", "سارية"),
        FactStatus.SUPERSEDED: B("Replaced", "استُبدلت"),
        FactStatus.ENDED: B("No longer true", "لم تعد صحيحة"),
        FactStatus.DISPUTED: B("Disputed", "محل خلاف"),
        FactStatus.FORGOTTEN: B("Forgotten", "مُنسيّة"),
    },
    ChangeReason: {
        ChangeReason.NEWER_STATEMENT: B("A newer statement", "تصريح أحدث"),
        ChangeReason.CORRECTION: B("A correction", "تصحيح"),
        ChangeReason.ENDED: B("Stopped being true", "لم تعد صحيحة"),
        ChangeReason.MEMBER_EDIT: B("Edited by staff", "عدّلها موظف"),
        ChangeReason.MERGE: B("Merged", "دُمجت"),
    },
    SensitiveTrait: {
        SensitiveTrait.HEALTH: B("Health", "الصحة"),
        SensitiveTrait.DISABILITY: B("Disability", "الإعاقة"),
        SensitiveTrait.RELIGION: B("Religion", "الدين"),
        SensitiveTrait.SECT: B("Sect", "المذهب"),
        SensitiveTrait.POLITICS: B("Political opinion", "الرأي السياسي"),
        SensitiveTrait.ETHNICITY: B("Ethnicity", "الأصل العرقي"),
        SensitiveTrait.TRIBE_OR_LINEAGE: B("Tribe or lineage", "القبيلة أو النسب"),
        SensitiveTrait.NATIONALITY: B("Nationality", "الجنسية"),
        SensitiveTrait.IMMIGRATION_STATUS: B("Residence or immigration status", "وضع الإقامة أو الهجرة"),
        SensitiveTrait.SEXUAL_ORIENTATION: B("Sexual orientation", "الميول الجنسية"),
        SensitiveTrait.SEX_LIFE: B("Sex life", "الحياة الجنسية"),
        SensitiveTrait.GENDER_IDENTITY: B("Gender identity", "الهوية الجندرية"),
        SensitiveTrait.TRADE_UNION: B("Trade union membership", "العضوية النقابية"),
        SensitiveTrait.BIOMETRIC: B("Biometric data", "البيانات الحيوية"),
        SensitiveTrait.GENETIC: B("Genetic data", "البيانات الوراثية"),
        SensitiveTrait.CRIMINAL_RECORD: B("Criminal record", "السجل الجنائي"),
        SensitiveTrait.FINANCIAL_HARDSHIP: B("Financial hardship", "الضائقة المالية"),
        SensitiveTrait.CHILDREN: B("Child", "قاصر"),
    },
    EntityKind: {
        EntityKind.PERSON: B("Person", "شخص"),
        EntityKind.ORGANISATION: B("Organisation", "جهة"),
        EntityKind.PRODUCT: B("Product", "منتج"),
        EntityKind.PLACE: B("Place", "مكان"),
        EntityKind.TOPIC: B("Topic", "موضوع"),
        EntityKind.CAMPAIGN: B("Campaign", "حملة"),
        EntityKind.CASE: B("Case", "حالة"),
    },
    HitKind: {
        HitKind.FACT: B("Fact", "حقيقة"),
        HitKind.EPISODE: B("Interaction", "تفاعل"),
        HitKind.SUMMARY: B("Summary", "ملخص"),
        HitKind.NOTE: B("Staff note", "ملاحظة موظف"),
        HitKind.ENTITY: B("Entity", "كيان"),
    },
    RecallChannel: {
        RecallChannel.FULL_TEXT: B("Words", "الكلمات"),
        RecallChannel.VECTOR: B("Meaning", "المعنى"),
        RecallChannel.GRAPH: B("Links", "الروابط"),
        RecallChannel.RECENT: B("Most recent", "الأحدث"),
    },
    ForgetScope: {
        ForgetScope.PERSON: B("A person", "شخص"),
        ForgetScope.FACT: B("A fact", "حقيقة"),
        ForgetScope.TEXT: B("Everything that mentions a text", "كل ما يذكر نصًا معينًا"),
        ForgetScope.EPISODE: B("An interaction", "تفاعل"),
        ForgetScope.NOTE: B("A staff note", "ملاحظة موظف"),
        ForgetScope.X_POST: B("A post deleted on X", "منشور حُذف من X"),
        ForgetScope.X_USER: B("An account deleted on X", "حساب حُذف من X"),
        ForgetScope.ENTITY: B("An entity", "كيان"),
    },
    ForgetReason: {
        ForgetReason.PERSON_REQUEST: B("The person asked", "بطلب من الشخص"),
        ForgetReason.MEMBER_REQUEST: B("A staff member asked", "بطلب من موظف"),
        ForgetReason.X_DELETION: B("Deleted on X", "حُذف من X"),
        ForgetReason.X_COMPLIANCE: B("X compliance report", "تقرير الامتثال من X"),
        ForgetReason.RETENTION: B("Retention rule", "قاعدة الاحتفاظ"),
        ForgetReason.LEGAL_ORDER: B("Legal order", "أمر قانوني"),
        ForgetReason.SENSITIVE_DATA: B("Sensitive data", "بيانات حساسة"),
        ForgetReason.QUALITY: B("Quality fix", "تصحيح الجودة"),
    },
    MatchForm: {
        MatchForm.EXACT: B("Exactly as written", "كما كُتب تمامًا"),
        MatchForm.PREFIXED: B("With a prefix", "مع سابقة"),
        MatchForm.ARTICLE: B("With or without the article", "مع أداة التعريف أو بدونها"),
        MatchForm.SPELLING: B("Another spelling", "بتهجئة أخرى"),
        MatchForm.JOINED: B("Joined or split", "متصلًا أو منفصلًا"),
    },
    MemoryDataClass: {
        MemoryDataClass.AUDIENCE_PROFILE: B("Audience profiles", "ملفات الجمهور"),
        MemoryDataClass.HANDLE_HISTORY: B("Handle history", "سجل أسماء المستخدم"),
        MemoryDataClass.EPISODES: B("Interactions", "التفاعلات"),
        MemoryDataClass.FACTS: B("Facts", "الحقائق"),
        MemoryDataClass.FACT_HISTORY: B("Fact history", "سجل الحقائق"),
        MemoryDataClass.STAFF_NOTES: B("Staff notes", "ملاحظات الموظفين"),
        MemoryDataClass.SUMMARIES: B("Summaries", "الملخصات"),
        MemoryDataClass.ENTITIES: B("Entities", "الكيانات"),
        MemoryDataClass.VECTORS: B("Search vectors", "متجهات البحث"),
    },
    QualityCheck: {
        QualityCheck.DUPLICATE_FACTS: B("Duplicate facts", "حقائق مكررة"),
        QualityCheck.CONTRADICTIONS: B("Contradictions", "تناقضات"),
        QualityCheck.MISSING_PROVENANCE: B("Missing source", "مصدر مفقود"),
        QualityCheck.WRONG_SPEAKER: B("Wrong speaker", "نسبة القول لغير قائله"),
        QualityCheck.LEDGER_BREACH: B("Forgotten memory came back", "عودة ذاكرة منسيّة"),
        QualityCheck.SENSITIVE_LEAK: B("Sensitive data stored", "بيانات حساسة مخزنة"),
        QualityCheck.HANDLE_KEYED: B("Keyed by handle", "مفهرسة باسم المستخدم"),
        QualityCheck.ORPHAN_VECTORS: B("Orphan vectors", "متجهات يتيمة"),
        QualityCheck.STALE_SUMMARIES: B("Out-of-date summaries", "ملخصات قديمة"),
        QualityCheck.UNSYNCED_X_DELETIONS: B("X deletions not applied", "عمليات حذف من X لم تُطبَّق"),
    },
}
