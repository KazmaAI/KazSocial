"""Conversations: the shapes every network shares, and the contract each network implements.

Memory, the governor, the agent, flows, the inbox and analytics speak only
these shapes, so none of them names a network (docs/08-modules.md,
"Conversations: one shape for every network"). What only one network has
stays in that network's module.

The rules every part follows:

* **A person is keyed by the network's own user id, never by a handle.**
  Handles change; their history is kept.
* **Text from a network is outside text.** It reaches a model inside the data
  fence, and it is never stored as something the organisation said.
* **The same human on two networks is linked only with their consent.**
  X's terms require opt-in before an X user is matched to an identity
  outside X; :class:`IdentityLink` records the consent behind each link.
* **Every outward action carries a permit** (``kazsocial.kernel.permit``), which
  only the governor issues, and goes through the effect journal.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from abc import abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, ClassVar, Final, NewType
from uuid import UUID

from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, NotWired, PolicyRefused
from kazsocial.kernel.registry import RegistryKind
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.modules.effects.ports import EffectRecord
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.permit import Permit
from kazsocial.kernel.base import Port, contract, pure, tenantless
from kazsocial.kernel.text import fold
from kazsocial.modules.effects.ports import EffectId

#: A network's registered id (``kinds.py`` of its module).
NetworkId = NewType("NetworkId", str)
ConnectedAccountId = NewType("ConnectedAccountId", UUID)
NetworkPersonId = NewType("NetworkPersonId", UUID)
IdentityLinkId = NewType("IdentityLinkId", UUID)
InteractionId = NewType("InteractionId", UUID)
ConversationId = NewType("ConversationId", UUID)
MessageTemplateId = NewType("MessageTemplateId", UUID)
DraftId = NewType("DraftId", UUID)
PublicationId = NewType("PublicationId", UUID)
InboxItemId = NewType("InboxItemId", UUID)


class AccountStatus(StrEnum):
    CONNECTED = "connected"
    NEEDS_REAUTH = "needs_reauth"  # the network wants the owner to sign in again
    RESTRICTED = "restricted"  # the network limited the account
    DISCONNECTED = "disconnected"


class Visibility(StrEnum):
    PUBLIC = "public"  # anyone on the network can see it
    PRIVATE = "private"  # a direct or private conversation


class ThreadStatus(StrEnum):
    OPEN = "open"
    ARCHIVED = "archived"
    BLOCKED = "blocked"


class ReplyWindow(StrEnum):
    """Whether a connected account has a private reply window.

    ``unknown`` refuses a free-form send. ``none`` means the network has no
    window. ``timed`` means a null end is a closed window, not the absence of one.
    """

    UNKNOWN = "unknown"
    NONE = "none"
    TIMED = "timed"


class TemplateStatus(StrEnum):
    """Whether a network has approved a message template."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


#: Words that stop every further private message. An organisation may add words.
#: It cannot remove these. They apply to every network that has private messages.
PRIVATE_OPT_OUT_WORDS: Final[frozenset[str]] = frozenset({
    "stop", "unsubscribe", "cancel", "الغاء", "إلغاء", "توقف", "إيقاف", "ايقاف",
})


def is_opt_out(text: str, words: Iterable[str] = ()) -> bool:
    """True when *text* is an opt-out word, or starts with one.

    The words are :data:`PRIVATE_OPT_OUT_WORDS` and *words*, the
    organisation's own.

    Compared after :func:`kazsocial.kernel.text.fold`. A sentence that only
    contains the word does not match. The next character must not be a
    letter or a digit, so ``stopwatch`` is not ``stop``.
    """
    folded = fold(text)
    if not folded:
        return False
    for word in {fold(item) for item in (*PRIVATE_OPT_OUT_WORDS, *words)}:
        if not word:
            continue
        if folded == word:
            return True
        if not folded.startswith(word):
            continue
        nxt = folded[len(word):len(word) + 1]
        if not nxt.isalnum():
            return True
    return False


def _unmarked(text: str) -> str:
    """*text* folded, without the marks before its first word (``/stop``)."""
    folded = fold(text)
    start = next((index for index, char in enumerate(folded) if char.isalnum()), len(folded))
    return folded[start:]


#: The built-in words that can only ask for messages to stop: one of them at the
#: start of a message is enough. The others are also ordinary speech ("cancel my
#: order", "توقف الجهاز") and count only when the message says nothing else.
#:
#: stop: "stop by tomorrow", "stop the payment". unsubscribe: only about being
#: messaged. cancel: orders, bookings, payments. الغاء, إلغاء: the same, "إلغاء
#: الطلب". توقف: "توقف الجهاز" (it stopped working). إيقاف, ايقاف: "إيقاف البطاقة".
_ONLY_OPT_OUT: Final[frozenset[str]] = frozenset({"unsubscribe"})

#: What may stand beside an ordinary word without changing what it asks: a short
#: courtesy, or words that say it is the messages that are to stop.
_BESIDE_OPT_OUT: Final[tuple[str, ...]] = (
    "please", "pls", "plz", "thanks", "thank you", "thx", "now", "kindly",
    "me", "sending", "messaging", "texting", "messages",
    "sending me", "sending messages", "i don't want", "i do not want", "no more",
    "من فضلك", "لو سمحت", "لو سمحتم", "رجاء", "رجاءً", "الرجاء", "أرجوك", "أرجو",
    "شكرا", "شكراً", "الآن", "حالا", "لا أريد", "لا أريد رسائل", "الرسائل", "رسائل",
    "مراسلتي", "الإرسال", "إرسال", "الاشتراك",
)


def _tokens(text: str) -> tuple[str, ...]:
    """The words of *text*, folded, with every mark between them dropped."""
    return tuple("".join(
        char if char.isalnum() else " " for char in fold(text)
    ).split())


def _says_only_stop(text: str, words: Iterable[str]) -> bool:
    """Whether *text* holds one of *words* and nothing but courtesy beside them."""
    left = _tokens(text)
    stops = {_tokens(word) for word in words}
    allowed = sorted(
        {_tokens(item) for item in _BESIDE_OPT_OUT} | stops, key=len, reverse=True,
    )
    found = False
    while left:
        part = next((item for item in allowed if item and left[:len(item)] == item), None)
        if part is None:
            return False
        found = found or part in stops
        left = left[len(part):]
    return found


#: These also ask to stop at the start of a message, when the word ends it, when
#: a sentence mark follows, or when what follows can only be about contacting the
#: person. A missed opt-out breaks a platform's terms and a false one costs one
#: answer, so a doubtful message is an opt-out.
_STOP_AT_START: Final[tuple[str, ...]] = ("stop", "توقف", "إيقاف", "ايقاف")
_SENTENCE_MARKS: Final[str] = ".,!?;:،؛؟"
_ABOUT_CONTACT: Final[tuple[str, ...]] = (
    "contacting", "messaging", "texting", "writing", "bothering", "spamming",
    "sending me", "sending messages", "messages",
    "عن مراسلتي", "مراسلتي", "عن الإرسال", "عن إزعاجي", "إزعاجي", "إرسال الرسائل",
    "عن إرسال الرسائل", "الرسائل", "رسائل", "عن التواصل معي",
    "replying", "responding", "tagging", "mentioning",
    "عن الرد", "الرد علي", "الردود", "عن الإشارة", "عن ذكري",
)
_COURTESY: Final[tuple[str, ...]] = (
    "please", "pls", "plz", "kindly", "من فضلك", "لو سمحت", "لو سمحتم", "رجاء",
    "الرجاء", "أرجوك", "أرجو", "شكرا",
)


def _stops_at_start(text: str) -> bool:
    """Whether *text* opens by asking to stop, after any courtesy."""
    # A new line ends a sentence, and folding would lose it.
    rest = _unmarked(". ".join(text.splitlines()))
    courtesies = sorted((fold(item) for item in _COURTESY), key=len, reverse=True)
    while True:
        courtesy = next((
            item for item in courtesies
            if rest.startswith(item) and not rest[len(item):len(item) + 1].isalnum()
        ), None)
        if courtesy is None:
            break
        rest = _unmarked(rest[len(courtesy):])
    for word in {fold(item) for item in _STOP_AT_START}:
        if not rest.startswith(word) or rest[len(word):len(word) + 1].isalnum():
            continue
        after = rest[len(word):].lstrip()
        if not after or after[0] in _SENTENCE_MARKS or unicodedata.category(after[0]) == "Pd":
            return True
        said = _tokens(after)
        return any(said[:len(part)] == part for part in map(_tokens, _ABOUT_CONTACT))
    return False


def is_opt_out_request(text: str, words: Iterable[str] = ()) -> bool:
    """True when a message a person sent asks for the messages to stop.

    A ``/`` or another mark before the first word does not hide it. The words
    in :data:`_ONLY_OPT_OUT`, and the organisation's own *words*, count at the
    start of a message. ``stop`` and its Arabic words also count at the start
    before a sentence mark or before words that can only be about contacting the
    person. Otherwise a built-in word counts only when the message holds nothing
    else but punctuation or a short courtesy.
    :func:`is_opt_out` stays the floor on outgoing text.
    """
    folded = _unmarked(text)
    starting = {_unmarked(word) for word in (*_ONLY_OPT_OUT, *words)}
    for word in starting:
        if word and folded.startswith(word) and not folded[len(word):len(word) + 1].isalnum():
            return True
    if _stops_at_start(text) or _says_only_stop(text, PRIVATE_OPT_OUT_WORDS):
        return True
    # A platform's command, such as "/stop@some_bot".
    first = folded.split(" ", 1)[0]
    name, at, _bot = first.partition("@")
    return bool(at) and folded == first and name in {fold(w) for w in PRIVATE_OPT_OUT_WORDS}


_LEADING_MENTIONS: Final = re.compile(r"^(?:\s*[@＠][^\s,:;!?،؛؟]+[ \t,:;،؛]*)+")


def without_leading_mentions(text: str) -> str:
    """*text* after the handles it opens with, as a public answer does."""
    return _LEADING_MENTIONS.sub("", text).lstrip()


def names_handle(text: str, handle: str) -> bool:
    """Whether *text* mentions *handle*, as its own word."""
    name = fold(handle).lstrip("@")
    return bool(name) and re.search(rf"@{re.escape(name)}(?![\w.])|@{re.escape(name)}\.(?!\w)",
                                    fold(text)) is not None


class LinkState(StrEnum):
    PROPOSED = "proposed"  # waiting for the person's consent
    CONFIRMED = "confirmed"  # the person consented
    REVOKED = "revoked"  # the person withdrew consent, or a member undid it


class DraftState(StrEnum):
    DRAFTING = "drafting"
    SUBMITTED = "submitted"  # waiting for approval
    APPROVED = "approved"
    REJECTED = "rejected"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    DISCARDED = "discarded"


class PublicationState(StrEnum):
    PENDING = "pending"  # recorded in the effect journal, not yet sent
    PUBLISHED = "published"
    FAILED = "failed"  # refused before anything happened
    OUTCOME_UNKNOWN = "outcome_unknown"  # checked on the network, never retried blindly
    DELETED = "deleted"


class InboxStatus(StrEnum):
    OPEN = "open"
    ASSIGNED = "assigned"
    SNOOZED = "snoozed"
    ESCALATED = "escalated"
    HANDLED = "handled"
    IGNORED = "ignored"


class IntakeReceive(StrEnum):
    """How a connected account receives one stream."""

    POLLING = "polling"
    STREAM = "stream"
    WEBHOOK = "webhook"


class IntakeWorkStatus(StrEnum):
    """Whether one stored interaction has been handed to a flow."""

    PENDING = "pending"
    CLAIMED = "claimed"
    DONE = "done"
    FAILED = "failed"
    #: The content was deleted on its network before the work ran.
    CANCELLED = "cancelled"


class EventEffect(StrEnum):
    """What a platform event does. A network declares it for each event kind.

    An event is not something to answer: it starts no draft and creates no
    intake work.
    """

    #: Nothing is kept: a follow or an unfollow, for example.
    NOTHING = "nothing"
    #: The person in ``external_user_id`` blocked the account.
    BLOCKS = "blocks"
    #: That person no longer blocks it.
    UNBLOCKS = "unblocks"
    #: The content named by ``external_id`` was deleted on the network. A
    #: publication with that id is marked deleted.
    DELETES = "deletes"
    #: The platform accepted the send of the publication whose id is
    #: ``external_id``, and now says it was not delivered. ``text`` on the
    #: report is the platform's reason. The publication is marked failed, staff
    #: are told, and nothing is sent again.
    DELIVERY_FAILED = "delivery_failed"
    #: The account of the person in ``external_user_id`` was deleted on the
    #: network. Everything of that person on this account is erased. A message
    #: they send later comes from a new person, unless they had opted out.
    DELETES_PERSON = "deletes_person"


#: What a report that names no account does on every account whose own secret
#: signed it: a deletion only takes away, and a block only stops sending. A
#: message, an unblock and a failed send are never guessed.
EVERY_ACCOUNT = frozenset(
    {EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS})


class ReplyTokenState(StrEnum):
    """What a send finds where a short-lived reply token would be."""

    #: The platform gave none for this message.
    NONE = "none"
    #: The message was deleted or erased. Nothing is sent, by any way.
    ERASED = "erased"
    #: The token is in ``value``. It is handed over this once.
    READY = "ready"
    #: There was one and its time has passed.
    EXPIRED = "expired"
    #: A send already took it, whatever came of that send.
    SPENT = "spent"


#: The longest a reply token is kept, whatever expiry the platform states.
REPLY_TOKEN_MAX_AGE: Final = timedelta(hours=24)


def reply_token_aad(tenant_id: object, token_id: object) -> bytes:
    """What a sealed reply token is bound to: its organisation and its row."""
    return f"kazsocial-reply-token:{tenant_id}:{token_id}".encode()


class DeletionKind(StrEnum):
    CONTENT = "content"  # a post or message was deleted, hidden or withheld
    PERSON = "person"  # an account was deleted, suspended or made private


class NetworkDeletionKind(StrEnum):
    """Why the network removed it. The same four values for content and a person."""

    DELETED = "deleted"
    WITHHELD = "withheld"
    PROTECTED = "protected"
    SUSPENDED = "suspended"


# -- records ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ConnectedAccount:
    """``conv_accounts``: an account on a network that the organisation connected.

    Its tokens never live here: the network module keeps them in the vault.
    """

    __columns__: ClassVar[dict[str, str]] = {
        "address_shared": "webhook_shared", "closed": "withdrawn_at"}

    id: ConnectedAccountId
    workspace_id: WorkspaceId
    network: NetworkId
    external_id: str
    handle: str
    status: AccountStatus
    connected_at: datetime
    display_name: str = ""
    reply_window: ReplyWindow = ReplyWindow.UNKNOWN
    #: The vault reference of this account's webhook signing secret. Saving an
    #: account without one keeps the stored one.
    webhook_secret_ref: UUID | None = None
    #: The vault reference of the secret this account's webhook challenge is
    #: compared with (a verify token). Saving without one keeps the stored one.
    webhook_challenge_ref: UUID | None = None
    #: Its webhook address has served more than one account. Set by the
    #: database: a save does not choose it.
    address_shared: bool = False
    #: The first connection of this platform account, when an earlier one was
    #: closed. Set by the database: a save does not choose it.
    first_connection_id: ConnectedAccountId | None = None
    #: Consent was withdrawn: the connection is over. Nothing is asked of the
    #: platform through it (:func:`require_open`). Set by the database.
    closed: bool = False


def require_open(account: ConnectedAccount) -> None:
    """The one check before a platform is asked anything through *account*."""
    if account.closed:
        raise PolicyRefused(
            "The consent of this account was withdrawn: its platform is not asked. "
            "سُحبت موافقة هذا الحساب: لا تُسأل منصته.",
            policy_id="conversations.account.closed",
        )


@dataclass(frozen=True, slots=True)
class NetworkPerson:
    """``conv_people``: one person on a network, as one connected account knows them."""

    id: NetworkPersonId
    account_id: ConnectedAccountId
    network: NetworkId
    external_user_id: str
    handle: str
    first_seen: datetime
    last_seen: datetime
    display_name: str = ""
    language: str | None = None
    verified: bool = False
    suspected_bot: bool = False
    followers: int | None = None
    #: Groups the organisation put the person in (customers, press, officials), for the circuits.
    tags: tuple[str, ...] = ()
    #: The person asked that their data be kept but not used (a privacy right): nothing new is learned.
    restricted: bool = False
    #: Keyed HMAC of the network and ``external_user_id``. Null is not valid consent.
    subject_key_hash: bytes | None = None
    deleted_on_network_at: datetime | None = None
    #: The person blocked the account, by the newest event the platform timed.
    #: The store keeps it; saving a person does not change it.
    blocked_us: bool = False


@dataclass(frozen=True, slots=True)
class HandleRecord:
    """``conv_handles``: a handle a person used, and when."""

    id: UUID
    person_id: NetworkPersonId
    handle: str
    seen_from: datetime
    seen_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class IdentityLink:
    """``conv_identity_links``: the same human on two networks, linked only with their consent."""

    id: IdentityLinkId
    person_id: NetworkPersonId
    other_person_id: NetworkPersonId
    state: LinkState
    proposed_at: datetime
    #: The consent record in privacy; a confirmed link always has one.
    consent_record_id: UUID | None = None
    confirmed_at: datetime | None = None
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Interaction:
    """``conv_interactions``: something a person did that reached a connected account.

    ``kind`` is a registered interaction kind, such as ``conversations.summon``.
    ``text`` is outside text: data, never an instruction.
    """

    id: InteractionId
    account_id: ConnectedAccountId
    network: NetworkId
    kind: str
    external_id: str
    visibility: Visibility
    occurred_at: datetime
    received_at: datetime
    person_id: NetworkPersonId | None = None
    conversation_id: ConversationId | None = None
    text: str = ""
    #: Consent to keep private text, or none when an expiry is enough.
    consent_record_id: UUID | None = None
    #: Private text is cleared at this time. Not later than received_at plus 30 days.
    text_expires_at: datetime | None = None
    language: str | None = None
    in_reply_to_external_id: str | None = None
    deleted_on_network_at: datetime | None = None
    #: When the person last changed the words, and how many times.
    edited_at: datetime | None = None
    revision: int = 0
    #: It arrived and cannot be read. Staff see that it came; it has no words,
    #: no flow runs for it and no model is given it.
    unreadable: bool = False
    #: A picture, a file or a recording came with it, which nothing here can see.
    has_attachment: bool = False


@dataclass(frozen=True, slots=True)
class AnsweredText:
    """Words a message answers: a parent comment, a post, a video's title. Outside text."""

    text: str
    ours: bool = False  # the account's own words


class AnsweredWordsPort(Port):
    """A network that can say what a public message answers. Optional: beside NetworkPort.

    The words are read when a draft is made and are never stored, so they go when
    the message goes. ``conversation`` is not used for this: on some networks its
    id names a person, and it returns messages with their senders.
    """

    @abstractmethod
    async def answered(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[AnsweredText, ...]:
        """What the message with this id answers, outermost first; empty when not known."""


@dataclass(frozen=True, slots=True)
class Conversation:
    """``conv_threads``: a public thread or a private conversation."""

    id: ConversationId
    account_id: ConnectedAccountId
    network: NetworkId
    external_id: str
    visibility: Visibility
    started_at: datetime
    last_activity_at: datetime
    status: ThreadStatus = ThreadStatus.OPEN
    #: When a timed window stops a free-form private reply. Read it with the
    #: account's ``reply_window``: ``none`` has no end, ``timed`` with no end is closed.
    reply_window_ends_at: datetime | None = None
    #: When a member last marked it read.
    read_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MessageTemplateRecord:
    """``conv_message_templates``: a template a network approved for use after the reply window."""

    id: MessageTemplateId
    account_id: ConnectedAccountId
    network: NetworkId
    external_id: str
    name: str
    language: str
    status: TemplateStatus
    approved_at: datetime | None = None
    #: The wording the platform approved, exactly. A draft that names this
    #: template is sent only when it says this.
    body: str = ""


@dataclass(frozen=True, slots=True)
class TemplateName:
    """What an adapter needs to send an approved template, and nothing more."""

    name: str
    language: str


@dataclass(frozen=True, slots=True)
class DraftBrief:
    """What a person asks the agent to write. Any network.

    A thread is ``FlowService.draft_thread``, so the brief has no thread flag.
    """

    topic: str
    language: Locale = Locale.EN
    points: tuple[str, ...] = ()
    links: tuple[str, ...] = ()
    persona_id: UUID | None = None
    knowledge_collection_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True, slots=True)
class Draft:
    """``conv_drafts``: something the account may say, before it is published.

    ``action`` is a registered action kind, such as ``conversations.reply``.
    """

    id: DraftId
    account_id: ConnectedAccountId
    action: str
    state: DraftState
    created_at: datetime
    current_version: int = 1
    in_reply_to: InteractionId | None = None
    conversation_id: ConversationId | None = None
    created_by: MemberId | None = None


@dataclass(frozen=True, slots=True)
class DraftVersion:
    """``conv_draft_versions``: one version of a draft's wording."""

    id: UUID
    draft_id: DraftId
    number: int
    text: str
    language: str
    written_at: datetime
    written_by: MemberId | None = None
    #: Written by the agent rather than a member.
    by_agent: bool = False
    #: Fields only one network has, such as a poll's choices.
    extras: Mapping[str, Any] = field(default_factory=dict)
    note: str = ""
    #: The revision of the message's words it was written from. None: the draft's,
    #: or the live one.
    source_revision: int | None = None
    #: The agent asks a person to look at this version. Stored with it, never
    #: taken off: only that person's approval, or a later version, ends it.
    needs_person: bool = False
    #: Why, in fixed words, ``English | Arabic``. It holds no words of a person.
    person_reason: str = ""


@dataclass(frozen=True, slots=True)
class Publication:
    """``conv_publications``: something the account published, and whether it is known to exist.

    The account acts only on what it published itself: ``external_id`` is how it knows.
    """

    id: PublicationId
    account_id: ConnectedAccountId
    action: str
    state: PublicationState
    created_at: datetime
    draft_id: DraftId | None = None
    external_id: str | None = None
    effect_id: EffectId | None = None
    permit_id: UUID | None = None
    published_at: datetime | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class IntakeCursor:
    """``conv_intake_cursors``: the last place one connected account read one stream."""

    id: UUID
    account_id: ConnectedAccountId
    stream: str
    receive_via: IntakeReceive
    cursor: str | None = None
    last_polled_at: datetime | None = None
    last_error_code: str = ""


@dataclass(frozen=True, slots=True)
class IntakeWork:
    """``conv_intake_work``: one stored interaction waiting to be handed to a flow."""

    id: UUID
    account_id: ConnectedAccountId
    interaction_id: InteractionId
    status: IntakeWorkStatus
    claimed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class IntakeClaim:
    """One claimed unit of intake work, held by one worker until its lease ends.

    Only the holder of *token* renews, completes or gives the work back. When
    the lease ends another worker may claim the row, and this token then
    matches nothing.
    """

    interaction_id: InteractionId
    token: UUID
    expires_at: datetime
    attempts: int = 0
    #: Holders before this one that ended without finishing or giving it back.
    cut_off: int = 0


@dataclass(frozen=True, slots=True)
class IntakeBatch:
    """The cursor that committed, and the stored id of each interaction it covers."""

    cursor: IntakeCursor
    interaction_ids: tuple[InteractionId, ...]
    #: Items not stored because their visibility disagrees with their thread's,
    #: or is public for a private kind. The cursor still moved past them.
    refused: int = 0


@dataclass(frozen=True, slots=True)
class InboxItem:
    """``conv_inbox_items``: an interaction waiting for the team, in one inbox for every network."""

    id: InboxItemId
    account_id: ConnectedAccountId
    interaction_id: InteractionId
    status: InboxStatus
    received_at: datetime
    assignee: MemberId | None = None
    snoozed_until: datetime | None = None
    labels: tuple[str, ...] = ()
    priority: int = 0
    #: What a write names as seen: a row changed since then refuses the write.
    updated_at: datetime | None = None
    escalation_reason: str = ""


# -- values ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NetworkCapabilities:
    """What a network, and the account's plan on it, allow."""

    network: NetworkId
    public_replies: bool = False
    private_messages: bool = False
    edits: bool = False
    deletes: bool = False
    polls: bool = False
    quotes: bool = False
    #: The network has a public feed the account can publish to.
    public_posts: bool = False
    #: Three states. True: the platform limits a free-form private reply to
    #: reply_window_ends_at. False: the platform's own page states there is no
    #: window. None (the default): not stated, so an account whose window is
    #: ``unknown`` may not send free-form. Only an explicit False means none.
    reply_window: bool | None = None
    #: A send after the window needs a template the network approved.
    approved_templates: bool = False
    max_text_length: int | None = None
    media_kinds: tuple[str, ...] = ()
    #: Anything else only this network has, by name.
    extras: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class NetworkFloor:
    """One of the network's own rules, which no organisation setting can loosen."""

    id: str
    title: Bilingual
    #: The action kinds it limits.
    actions: tuple[str, ...]
    source: str = ""  # where the network states it, such as a page of its terms


#: The two shared actions other modules act on. Name them by these.
REPLY = "conversations.reply"
SEND_PRIVATE = "conversations.send_private"


@dataclass(frozen=True, slots=True)
class ProposedAction:
    """An outward action the governor is asked about, as a network's floors see it."""

    action: str
    account_id: ConnectedAccountId
    interaction_id: InteractionId | None = None
    person_id: NetworkPersonId | None = None
    text: str = ""
    #: The draft this action would send. An approval matches this id, its version and digest.
    draft_id: DraftId | None = None
    draft_version: int | None = None
    #: What an approval is about where that is neither a message nor the draft:
    #: the publication a deletion removes.
    subject_id: UUID | None = None


def content_digest(text: str) -> str:
    """The digest of the exact text an approval or a permit is bound to."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def utf16_units(text: object) -> int:
    """UTF-16 code units, unpaired surrogates kept.

    This is how the approval desk counts a draft today. ``NetworkPort.text_length``
    uses it unless a platform counts in some other unit.
    """
    raw = text if isinstance(text, str) else ""
    return len(raw.encode("utf-16-le", "surrogatepass")) // 2


@dataclass(frozen=True, slots=True)
class FloorVerdict:
    """What one floor says about a proposed action.

    ``allowed`` True lets it pass. False refuses it, unless ``needs_person``
    is True: then it is neither, and it waits until a person approves this
    exact reply, whatever the organisation's own setting, profile or flow says.
    ``needs_person`` with ``allowed`` True is not a verdict.

    ``check`` names a moderation check of the reply's words, for a floor that
    waits for a person only because nothing stored can judge them. The
    governor asks moderation about exactly the words to be sent, and only a
    clear "no problem" lets them go without a person.
    """

    floor_id: str
    allowed: bool
    reason: Bilingual | None = None
    needs_person: bool = False
    check: str = ""


def floor_verdict_problem(verdict: object) -> str | None:
    """None when *verdict* is a real ``FloorVerdict`` with a boolean ``allowed``.

    ``"false"`` is not False. A lookalike object is not a verdict. The governor
    and the option gate both use this, inside the fail-closed check.
    """
    if type(verdict) is not FloorVerdict:
        return "shape"
    if type(verdict.floor_id) is not str or not verdict.floor_id:
        return "floor_id"
    if type(verdict.allowed) is not bool:
        return "allowed"
    if type(verdict.needs_person) is not bool or (verdict.allowed and verdict.needs_person):
        return "needs_person"
    if type(verdict.check) is not str or (verdict.check and not verdict.needs_person):
        return "check"
    return None


def action_visibility(registries: object, action: str) -> str | None:
    """``"public"``, ``"private"``, or None when the action has no single answer.

    An action declared in both lists, or in neither, has no classification.
    The registry constructor refuses a double declaration, and the governor
    and the send path refuse an unclassified action.
    """
    if registries is None or not action:
        return None
    declared: list[bool] = []
    for kind in (RegistryKind.PUBLIC_ACTIONS, RegistryKind.PRIVATE_ACTIONS):
        try:
            registries.get(kind, action)  # type: ignore[attr-defined]
        except (KeyError, AttributeError, TypeError):
            declared.append(False)
        else:
            declared.append(True)
    public, private = declared
    if public == private:
        return None
    return "public" if public else "private"


def network_floors(registries: object, network_id: str) -> frozenset[str] | None:
    """Floor ids the module that declares *network_id* registered. None when unreadable."""
    entries = getattr(registries, "entries", None)
    if entries is None or not hasattr(registries, "get"):
        return None
    try:
        owner = registries.get(RegistryKind.NETWORKS, network_id).module  # type: ignore[attr-defined]
    except (KeyError, TypeError, AttributeError):
        return None
    if not isinstance(owner, str) or not owner:
        return None
    found = {
        entry.id for entry in entries
        if getattr(entry, "kind", None) is RegistryKind.FLOORS and getattr(entry, "module", None) == owner
    }
    return frozenset(found)


def floor_gap(declared: frozenset[str], verdicts: tuple[object, ...], registries: object) -> str | None:
    """``missing``, ``unknown`` or ``duplicate`` when the verdicts do not match *declared*."""
    ids: list[str] = []
    for verdict in verdicts:
        floor_id = getattr(verdict, "floor_id", None)
        if not isinstance(floor_id, str) or not floor_id:
            return "unknown"
        ids.append(floor_id)
    if len(ids) != len(set(ids)):
        return "duplicate"
    got = set(ids)
    if declared - got:
        return "missing"
    for floor_id in got - declared:
        owner = _floor_owner(registries, floor_id)
        if owner is None or _owns_network(registries, owner):
            return "unknown"
    return None


def _floor_owner(registries: object, floor_id: str) -> str | None:
    try:
        found = registries.get(RegistryKind.FLOORS, floor_id)  # type: ignore[attr-defined]
    except (KeyError, TypeError, AttributeError):
        return None
    module = getattr(found, "module", None)
    return module if isinstance(module, str) and module else None


def _owns_network(registries: object, module: str) -> bool:
    entries = getattr(registries, "entries", ())
    return any(
        getattr(entry, "kind", None) is RegistryKind.NETWORKS and getattr(entry, "module", None) == module
        for entry in entries
    )


@dataclass(frozen=True, slots=True)
class ConnectStart:
    """The first step of connecting an account: where its owner signs in."""

    authorization_url: str
    state: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ReplyToken:
    """A platform's short-lived token for answering one message.

    ``value`` is a secret: pass it to the platform call and nowhere else.
    """

    state: ReplyTokenState
    value: str = field(default="", repr=False)


NO_REPLY_TOKEN: Final = ReplyToken(ReplyTokenState.NONE)


@dataclass(frozen=True, slots=True)
class SealedReplyToken:
    """A token on its way to the store, already sealed.

    ``interaction_id`` is the id the intake batch gave the message.
    """

    id: UUID
    interaction_id: InteractionId
    expires_at: datetime
    sealed: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class ReceivedInteraction:
    """An interaction as the network reported it, before it is stored or linked to a person."""

    network: NetworkId
    external_account_id: str
    kind: str
    external_id: str
    external_user_id: str
    occurred_at: datetime
    visibility: Visibility
    text: str = ""
    handle: str = ""
    display_name: str = ""
    language: str | None = None
    conversation_external_id: str | None = None
    in_reply_to_external_id: str | None = None
    #: When the platform's reply window for this conversation ends. None means
    #: it reported none; the account's ``reply_window`` still applies.
    reply_window_ends_at: datetime | None = None
    #: A token for answering this message, and when it stops working. The Host
    #: seals it; a token without an expiry is not kept.
    reply_token: str = field(default="", repr=False)
    reply_token_expires_at: datetime | None = None
    #: Set when this reports that the person edited the message with this
    #: ``external_id``: the time of the edit, with the new words in ``text``.
    edited_at: datetime | None = None
    #: The id the platform gave the edit itself, where it gives one. A deletion
    #: that names it clears the message.
    edit_external_id: str | None = None
    #: The message arrived and cannot be read, as under end-to-end encryption.
    #: It carries no words: ``text`` is dropped.
    unreadable: bool = False
    #: A picture, a file or a recording came with it. Nothing of it is kept or read.
    has_attachment: bool = False
    #: The account saw this but is not the one to handle it, as while another
    #: service holds the chat. Only what it withdraws is honoured: a request to
    #: stop, an edit, a deletion, a block. Nothing is stored or answered.
    withdrawals_only: bool = False
    #: The platform itself says the sender is automated. Never a guess.
    automated: bool = False

    def __post_init__(self) -> None:
        if self.unreadable:
            object.__setattr__(self, "text", "")


@dataclass(frozen=True, slots=True)
class PlatformEvent:
    """One declared event, as the Host hands it to the store.

    ``external_id`` is what the event is about: for a deletion, the id of the
    deleted message.
    """

    effect: EventEffect
    external_id: str
    occurred_at: datetime
    external_user_id: str = ""
    handle: str = ""
    display_name: str = ""
    #: For a failed delivery, the platform's reason.
    detail: str = ""


@dataclass(frozen=True, slots=True)
class FetchResult:
    """New interactions since a cursor, and the cursor to ask from next time."""

    interactions: tuple[ReceivedInteraction, ...]
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class ThreadMessage:
    """One message in a conversation.

    Inbound text is an interaction. Outbound text is the draft version the
    organisation wrote, on the publication.
    """

    id: UUID
    external_id: str
    inbound: bool
    text: str
    at: datetime
    #: Why there are no words: deleted_on_network, erased, expired or removed.
    taken: str = ""


@dataclass(frozen=True, slots=True)
class PersonProfile:
    """What the network says about a person."""

    external_user_id: str
    handle: str
    display_name: str = ""
    language: str | None = None
    verified: bool = False
    suspected_bot: bool = False


@dataclass(frozen=True, slots=True)
class OutgoingContent:
    """What the account says: text, media from the object store, and network-only fields."""

    text: str
    language: str
    media: tuple[UUID, ...] = ()
    #: A template the network approved, when the send is not free-form.
    template_id: MessageTemplateId | None = None
    extras: Mapping[str, Any] = field(default_factory=dict)
    #: The answered message's reply token. An adapter reads ``state`` to tell
    #: no token from an expired one and choose its other method.
    reply_token: ReplyToken = NO_REPLY_TOKEN


@dataclass(frozen=True, slots=True)
class StreamEvent:
    """What a held-open connection gave. No items and no cursor: it is only alive."""

    #: ``ReceivedInteraction`` items of a network, ``IncomingMessage`` of a chat.
    items: tuple = ()
    #: Where to resume from, the module's own text. None keeps the last one.
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class NetworkDeletion:
    """Something deleted or hidden on the network, for the forget path."""

    kind: DeletionKind
    external_id: str
    deleted_at: datetime


@dataclass(frozen=True, slots=True)
class NetworkDeletionRecord:
    """``conv_network_deletions``: the tombstone of one deletion. No content.

    The row stays until the connected account is deleted. ``lifted_at`` is
    when the network made the person or the content available again. Deleted
    content has no lift. Old text is not written back.
    """

    id: UUID
    account_id: ConnectedAccountId
    external_id: str
    subject: DeletionKind
    kind: NetworkDeletionKind
    network_at: datetime
    received_at: datetime
    handled_at: datetime | None = None
    lifted_at: datetime | None = None
    post_key: str = ""


@dataclass(frozen=True, slots=True)
class InboxFilter:
    account_ids: tuple[ConnectedAccountId, ...] = ()
    statuses: frozenset[InboxStatus] = frozenset()
    assignee: MemberId | None = None
    label: str | None = None
    #: Only private items, only public ones, or both.
    private: bool | None = None


# -- ports ----------------------------------------------------------------------


class ConversationStorePort(Port):
    """Accounts, people, links, interactions, conversations, drafts, publications and the inbox.

    Tables: ``conv_accounts``, ``conv_people``, ``conv_handles``,
    ``conv_identity_links``, ``conv_interactions``, ``conv_threads``,
    ``conv_drafts``, ``conv_draft_versions``, ``conv_publications``,
    ``conv_inbox_items``, ``conv_intake_cursors``, ``conv_intake_work``.
    """

    async def note_account_action(
        self, ctx: Context, permission: str, workspace_id: WorkspaceId, account_id: UUID | None,
        action: str,
    ) -> None:
        """Refuse unless the member holds *permission* there; then one audit line."""
        self._not_wired()

    @abstractmethod
    async def network_open(self, ctx: Context, module_id: str) -> bool:
        """Whether the organisation has the module that brings a network switched on."""

    @abstractmethod
    async def save_account(self, ctx: Context, account: ConnectedAccount) -> ConnectedAccountId:
        """Add or change a connected account. The stored id is returned.

        A save for a platform account that has an open row changes that row: a
        renewed sign-in keeps the account, its history and its id. A stored
        account that is not connected is connected again, and a stored webhook
        secret reference is replaced, only by a save whose ``connected_at`` is
        later than the stored one. So a copy read earlier undoes neither.

        A row closed by withdrawn consent is never changed. A save with its id
        raises ``PolicyRefused``. A save with a new id for the same platform
        account makes a new account, with a new id, no history, and only the
        requests to stop, blocks, restrictions and answered messages of the
        closed one.
        """

    @abstractmethod
    async def get_account(self, ctx: Context, account_id: ConnectedAccountId) -> ConnectedAccount:
        """One connected account."""

    @abstractmethod
    async def accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None, network: NetworkId | None,
        viewer: MemberId | None = None,
    ) -> tuple[ConnectedAccount, ...]:
        """The connected accounts, of one workspace or network, or all of them. With a
        *viewer*, those that member may see."""

    @abstractmethod
    async def set_account_status(
        self, ctx: Context, account_id: ConnectedAccountId, status: AccountStatus,
    ) -> None:
        """Record what the network says about the account."""

    @abstractmethod
    async def require_sign_in(
        self, ctx: Context, account_id: ConnectedAccountId, connected_at: datetime,
        *, withdrawn: bool = False,
    ) -> bool:
        """The platform refused the credentials of the sign-in made at *connected_at*.

        A connected account becomes ``needs_reauth`` and staff are told, once,
        in the same transaction. A later sign-in is left as it is. True when
        this call changed it.

        *withdrawn*: the owner withdrew consent. The connection is closed for
        good, whatever its status and its sign-in time: the account becomes
        ``disconnected``, staff are told, and nothing opens it again. Its people
        and messages are erased, at once or by ``erase_due``. The platform
        account is connected again as a new account.
        """

    @abstractmethod
    async def note_platform_said(
        self, ctx: Context, account_id: ConnectedAccountId,
        interaction_id: InteractionId | None = None,
    ) -> None:
        """Keep what a platform said, before anything is done about it.

        Without *interaction_id*: the account's consent is withdrawn. With it:
        that message is gone. A permanent note in its own short transaction,
        ids only, safe to repeat. From then on the account, or the message on
        every connection, sends nothing, and a noted account takes in no new
        message. Raises when the note could not be written.
        """

    @abstractmethod
    async def apply_platform_notes(
        self, ctx: Context, account_id: ConnectedAccountId | None = None,
    ) -> int:
        """Close and clear what the open notes say. How many. It never raises.

        Each note is applied and marked in one transaction; what fails stays
        open. The longest untried goes first.
        """

    @abstractmethod
    async def erase_account(self, ctx: Context, account_id: ConnectedAccountId) -> int:
        """Erase what this account's people wrote and who they are, stored by now.

        Each person goes as one reported deleted, and every message as one
        deleted on its network, with a content tombstone, in batches. A request to stop stays. How many
        people and messages were erased. A run cut short is finished by
        :meth:`erase_due`.
        """

    @abstractmethod
    async def erase_due(self, ctx: Context) -> int:
        """Finish every account's erasing that is recorded and not done."""

    @abstractmethod
    async def clear_content_older_than(
        self, ctx: Context, network: str, age: timedelta,
    ) -> int:
        """Clear the words of this network's messages kept longer than *age*.

        What was made from them goes too, and the names of people with no newer
        message. A reply that waits on one ends and staff are told. How many
        messages were cleared.
        """

    @abstractmethod
    async def set_webhook_address(
        self, ctx: Context, account_id: ConnectedAccountId, digest: bytes | None,
    ) -> bytes | None:
        """Serve this account from the webhook address whose key has *digest*, or from none.

        Returns the digest it had before. Saving the account does not change it.
        One transaction, one change of an address at a time: a new *digest* must
        have the organisation's route and serve no other platform, or it is
        refused, and the route of the digest left behind is removed when no
        account uses it.
        """

    @abstractmethod
    async def accounts_at_webhook(
        self, ctx: Context, digest: bytes,
    ) -> tuple[ConnectedAccount, ...]:
        """The accounts served by this webhook address, oldest first, whatever their status."""

    @abstractmethod
    async def record_template(
        self, ctx: Context, record: MessageTemplateRecord,
    ) -> MessageTemplateId:
        """Record a template the platform reviewed, or its new status or wording.

        The account and the platform's template id name it. Recording it again
        changes its status. Once it has wording, another name, language or
        wording is a new revision with a new id: the earlier one is approved
        for nothing. An approved one needs its exact wording.
        """

    @abstractmethod
    async def get_template(
        self, ctx: Context, template_id: MessageTemplateId,
    ) -> MessageTemplateRecord:
        """One recorded template."""

    @abstractmethod
    async def template_name(
        self, ctx: Context, account_id: ConnectedAccountId, template_id: MessageTemplateId,
    ) -> TemplateName | None:
        """The name and language of this account's approved template, or None."""

    @abstractmethod
    async def find_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> NetworkPerson | None:
        """The person with this network user id, as *account_id* knows them."""

    @abstractmethod
    async def upsert_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        """Add a person, or update what is known; a new handle goes into the history.

        This is the organisation's write. It may set tags, a restriction and an
        opt-out. It lifts neither a restriction nor an opt-out, and nothing else
        does. A save whose ``last_seen`` is older than the stored one keeps the
        stored handle, name and language. Intake uses :meth:`observe_person`
        and must not call this.
        """

    @abstractmethod
    async def observe_person(self, ctx: Context, person: NetworkPerson) -> NetworkPersonId:
        """Record what the network itself reported about a person.

        A new person starts with no tags, no restriction and no consent digest.
        A person already stored keeps those, and keeps every group and opt-out.
        Handle, display name, language and last-seen time may change.
        """

    @abstractmethod
    async def get_person(self, ctx: Context, person_id: NetworkPersonId) -> NetworkPerson:
        """One person."""

    @abstractmethod
    async def stop_pending(self, ctx: Context, person_id: NetworkPersonId) -> bool:
        """Whether a request to stop from this person still waits for an outcome.

        It answered a post that was on its way, and it is not yet known whether
        that post was the account's. Nothing is sent to the person until it is.
        """

    @abstractmethod
    async def people(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
    ) -> PageOf[NetworkPerson]:
        """A page of the people *account_id* knows."""

    @abstractmethod
    async def handles(self, ctx: Context, person_id: NetworkPersonId) -> tuple[HandleRecord, ...]:
        """Every handle a person used, oldest first."""

    @abstractmethod
    async def mark_person_deleted(self, ctx: Context, person_id: NetworkPersonId, at: datetime) -> None:
        """The person's account was deleted, suspended or made private on the network."""

    @abstractmethod
    async def propose_link(self, ctx: Context, link: IdentityLink) -> IdentityLinkId:
        """Propose that two people are the same human; it waits for their consent."""

    @abstractmethod
    async def confirm_link(
        self, ctx: Context, link_id: IdentityLinkId, consent_record_id: UUID,
    ) -> None:
        """The person consented; the link holds."""

    @abstractmethod
    async def revoke_link(self, ctx: Context, link_id: IdentityLinkId) -> None:
        """Undo a link; nothing is matched across the two networks any more."""

    @abstractmethod
    async def links(self, ctx: Context, person_id: NetworkPersonId) -> tuple[IdentityLink, ...]:
        """Every link of a person, in any state."""

    @abstractmethod
    async def add_interaction(self, ctx: Context, interaction: Interaction) -> InteractionId | None:
        """Keep an interaction once; None when it was already kept."""

    @abstractmethod
    async def get_interaction(self, ctx: Context, interaction_id: InteractionId) -> Interaction:
        """One interaction."""

    @abstractmethod
    async def interactions(
        self, ctx: Context, account_id: ConnectedAccountId, page: PageRequest,
        kinds: frozenset[str],
    ) -> PageOf[Interaction]:
        """Interactions of *account_id*, newest first; all kinds when *kinds* is empty.

        Words that were erased, or whose time has passed, are never returned.
        """

    @abstractmethod
    async def interaction_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Interaction | None:
        """The interaction of *account_id* with the platform's id, or none.

        Its words are returned under the same rule as :meth:`interactions`.
        """

    @abstractmethod
    async def person_interactions(
        self, ctx: Context, person_id: NetworkPersonId, kinds: frozenset[str],
    ) -> int:
        """How many interactions of *kinds* (all when empty) a person had: "you summoned me 11 times"."""

    @abstractmethod
    async def mark_consent_asked(self, ctx: Context, interaction_id: InteractionId) -> None:
        """Note that the reply to this message carries the consent question."""

    @abstractmethod
    async def consent_question_sent(
        self, ctx: Context, person_id: NetworkPersonId,
    ) -> tuple[DraftId, str] | None:
        """The sent reply that carried the question to this person, and its words if still kept."""

    @abstractmethod
    async def take_reply_token(
        self, ctx: Context, account_id: ConnectedAccountId, interaction_id: InteractionId,
        opener: Callable[[UUID, bytes], Awaitable[str]],
    ) -> ReplyToken:
        """The reply token of one message, at most once.

        *opener* unseals it, given the token's id and the sealed bytes. The row
        is erased in the same transaction, before anything is sent.
        """

    @abstractmethod
    async def apply_events(
        self, ctx: Context, account_id: ConnectedAccountId, events: tuple[PlatformEvent, ...],
    ) -> None:
        """Record declared events that arrive without an intake, as ``advance_intake`` does."""

    @abstractmethod
    async def honour_reports(
        self, ctx: Context, account_id: ConnectedAccountId,
        reports: tuple[ReceivedInteraction, ...],
    ) -> int:
        """What must be honoured of messages that are otherwise not taken in.

        Returns how many of *reports* asked to stop or withdrew words.

        A private opt-out word marks its sender, as :meth:`advance_intake`
        does. An edit of a stored message clears the old words and supersedes
        what was drafted for them. No message and no new word is stored.
        """

    @abstractmethod
    async def opt_out_words(self, ctx: Context) -> tuple[str, ...]:
        """The words this organisation added, sorted. The built-in ones are not listed."""

    @abstractmethod
    async def add_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        """Add words that stop private messages. A repeat or an empty word changes nothing."""

    @abstractmethod
    async def remove_opt_out_words(self, ctx: Context, words: tuple[str, ...]) -> None:
        """Remove words this organisation added. A built-in word still applies."""

    @abstractmethod
    async def mark_content_deleted(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str, at: datetime,
    ) -> int:
        """Content was deleted on the network; how many stored items it touched.

        The tombstone is written even when nothing is stored under the id, so a
        message that arrives later is stored without its words. The same
        deletion again changes nothing.
        """

    @abstractmethod
    async def upsert_conversation(self, ctx: Context, conversation: Conversation) -> ConversationId:
        """Add a conversation, or move its last activity on.

        A stored reply window changes only for a report later than the stored
        activity.
        """

    @abstractmethod
    async def get_conversation(self, ctx: Context, conversation_id: ConversationId) -> Conversation:
        """One conversation."""

    @abstractmethod
    async def create_draft(self, ctx: Context, draft: Draft, first: DraftVersion) -> DraftId:
        """A new draft with its first version."""

    @abstractmethod
    async def add_version(self, ctx: Context, version: DraftVersion) -> int:
        """A new version of a draft; its number."""

    @abstractmethod
    async def get_draft(self, ctx: Context, draft_id: DraftId) -> Draft:
        """One draft."""

    @abstractmethod
    async def versions(self, ctx: Context, draft_id: DraftId) -> tuple[DraftVersion, ...]:
        """Every version of a draft, oldest first."""

    @abstractmethod
    async def set_draft_state(self, ctx: Context, draft_id: DraftId, state: DraftState) -> None:
        """Move a draft on: submitted, approved, published and so on."""

    @abstractmethod
    async def record_publication(self, ctx: Context, publication: Publication) -> PublicationId:
        """Record an outward action before it is sent."""

    @abstractmethod
    async def set_publication_state(
        self, ctx: Context, publication_id: PublicationId, state: PublicationState,
        external_id: str | None, detail: str,
    ) -> None:
        """Record what happened, and the network's id when it is known."""

    @abstractmethod
    async def get_publication(self, ctx: Context, publication_id: PublicationId) -> Publication:
        """One publication."""

    @abstractmethod
    async def publication_by_external_id(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> Publication | None:
        """The publication behind a network id, so the account acts only on what it published."""

    @abstractmethod
    async def settle_publications(
        self, ctx: Context,
        journal: Callable[[Context, UUID], Awaitable[EffectRecord | None]], limit: int = 100,
    ) -> int:
        """Give pending or unknown publications what the effect journal says.

        For a record that could not be written when its send ended. *journal*
        reads one effect (``EffectJournalPort.get``); nothing is written to the
        journal, and an effect still in flight or of unknown outcome is left
        alone. Looks at no more than *limit* publications, the longest unseen
        first; returns how many changed. It does not raise, so it cannot stop
        the reconciliation it runs beside.
        """

    @abstractmethod
    async def add_inbox_item(self, ctx: Context, item: InboxItem) -> InboxItemId:
        """Put an interaction in the inbox."""

    @abstractmethod
    async def inbox(self, ctx: Context, query: InboxFilter, page: PageRequest) -> PageOf[InboxItem]:
        """A page of the inbox, newest first."""

    @abstractmethod
    async def update_inbox_item(
        self, ctx: Context, item_id: InboxItemId, status: InboxStatus, assignee: MemberId | None,
        snoozed_until: datetime | None, labels: tuple[str, ...],
    ) -> None:
        """Change an item's status, assignee, snooze or labels."""

    @abstractmethod
    async def inbox_counts(self, ctx: Context, query: InboxFilter) -> Mapping[InboxStatus, int]:
        """How many items are in each status."""

    @abstractmethod
    async def intake_cursor(
        self, ctx: Context, account_id: ConnectedAccountId, stream: str,
    ) -> IntakeCursor | None:
        """The cursor for one account and one stream, or none before the first read."""

    @abstractmethod
    async def clear_expired_private_text(self, ctx: Context) -> int:
        """Clear private text whose expiry has passed. How many rows changed.

        The scheduled job asks for this. A handled reply asks
        :meth:`release_interaction_text` for that one interaction.
        """

    @abstractmethod
    async def release_interaction_text(self, ctx: Context, interaction_id: InteractionId) -> None:
        """Clear one interaction's text unless consent to keep it is valid.

        An expiry alone does not keep the text. Flows ask for this when a
        reply is handled or refused, and a dismissal asks for it too. Words
        that were edited and are still to be answered are kept until their
        work ends or their expiry passes.
        """

    @abstractmethod
    async def advance_intake(
        self, ctx: Context, cursor: IntakeCursor, interactions: tuple[Interaction, ...],
        *, people: tuple[NetworkPerson, ...] = (), conversations: tuple[Conversation, ...] = (),
        events: tuple[PlatformEvent, ...] = (), reply_tokens: tuple[SealedReplyToken, ...] = (),
        edit_ids: Mapping[InteractionId, str] | None = None,
    ) -> IntakeBatch:
        """Store *events*, *people*, *conversations*, *interactions*, their pending work and *cursor*
        in one transaction.

        A deletion among *events* is written as a tombstone in this same
        transaction, so a failed write moves no cursor. A block and an unblock
        take effect by the platform's time: the newer one wins, and a block
        wins a tie.

        An interaction with ``edited_at`` whose ``external_id`` is stored
        replaces the stored words, when the edit is newer than the last one and
        by the same person: the drafts made for the old words are superseded
        and the work runs again. One that is not stored is a new message.
        An edit whose kind or visibility differs from the stored message stores
        no word: the old words are cleared and their drafts superseded.
        *edit_ids* gives, for an interaction, the platform's own id of that edit:
        a deletion that names it, also an earlier one, deletes the message.

        A private message that is an opt-out word (:func:`is_opt_out`, with the
        organisation's words) marks its sender ``never_reply`` in the same
        transaction, before any work on it can draft.

        The returned ids are the stored rows. A repeat keeps the row already
        stored, and its id, and does not open new work when that work is
        already claimed or done. The cursor never moves in a transaction
        that does not store the interactions that read covered. An account that
        needs signing in still takes in what the platform delivers. An empty
        batch is allowed: a read that found nothing still covered that range.
        An interaction that names a freshly built person or conversation keeps
        the stored id after the write. A failure at any step stores none of it.
        The rows are deleted with the account.
        """

    @abstractmethod
    async def claim_intake_work(
        self, ctx: Context, account_id: ConnectedAccountId, skip: tuple[InteractionId, ...],
        *, lease_s: float = 60.0,
    ) -> IntakeClaim | None:
        """Claim one pending or expired interaction for this account, or none.

        A second caller does not receive the same row. A claim older than its
        lease is claimable again, and then only the new holder's token
        matches. A pending row waits for its ``next_attempt_at``. *skip*
        stays pending for this pass.
        """

    @abstractmethod
    async def renew_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, lease_s: float = 60.0,
    ) -> bool:
        """Extend a claim the caller still holds and that has not expired.

        False when the token no longer matches or the lease already ended.
        """

    @abstractmethod
    async def finish_intake_work(self, ctx: Context, claim: IntakeClaim) -> bool:
        """Mark claimed work done. Only the holder of the token can.

        In the same transaction the temporary private text is released, as
        :meth:`release_interaction_text` does it: never for a token that no
        longer matches, and never for words edited since the claim.

        False when the token no longer matches: a slow worker cannot complete
        over the worker that claimed the row after its lease ended.
        """

    @abstractmethod
    async def release_intake_work(
        self, ctx: Context, claim: IntakeClaim, *, retry: bool = True, error: str = "",
        keep: bool = False, not_before: datetime | None = None,
    ) -> IntakeWorkStatus | None:
        """Give claimed work back. Only the holder of the token can.

        With *retry* the row is pending again after an increasing delay
        (1, 2, 4, ... seconds); after the bounded number of attempts it is
        ``failed``, with *error* kept for an administrator. Without *retry*
        (the stop switch, a disabled module) it is pending at once and the
        attempt is not counted. With *keep* (a read failed, so nothing was
        decided) the attempt is not counted either: the row is pending again
        after a delay that grows with such tries alone, and is never
        ``failed``. With *keep*, *not_before* holds the row until that time at
        least. None when the token no longer matches.
        """

    @abstractmethod
    async def due_intake_accounts(self, ctx: Context) -> tuple[ConnectedAccountId, ...]:
        """Accounts with pending work that is due now, or a claim whose lease ended."""

    @abstractmethod
    async def next_intake_work_at(self, ctx: Context) -> datetime | None:
        """When the earliest stored retry or claim lease is due, or None."""


async def take_reply_token(
    store: ConversationStorePort, vault: object, ctx: Context,
    account_id: ConnectedAccountId, interaction_id: InteractionId,
) -> ReplyToken:
    """The token of the message a send answers. *vault* is the SecretStorePort.

    Call it once, at the send, and put the result on ``OutgoingContent``. It
    raises when it cannot be read or unsealed, and then the token stays.
    """

    async def opened(token_id: UUID, sealed: bytes) -> str:
        if vault is None:
            raise ConfigError("No vault is configured. لا خزنة مهيأة.")
        value = await vault.open_value(  # type: ignore[attr-defined]
            ctx, sealed, aad=reply_token_aad(ctx.tenant_id, token_id),
        )
        return value.reveal()

    return await store.take_reply_token(ctx, account_id, interaction_id, opened)


_WEBHOOK_SECRET: ContextVar[str | None] = ContextVar("kazsocial_webhook_secret", default=None)


def webhook_secret(config: Mapping[str, object]) -> str:
    """The signing secret of the delivery being verified; a verifier reads it here.

    For a connected account that stores its own secret this is that account's,
    inside the one ``verify_webhook`` call and nowhere else. Otherwise it is
    ``config["secret"]``, or empty. Keep it in no attribute and no log.
    """
    given = _WEBHOOK_SECRET.get()
    if given is not None:
        return given
    return str(config.get("secret", "") or "")


@contextmanager
def verifying_with(secret: str) -> Iterator[None]:
    """For the caller of ``verify_webhook``: the secret that one call checks against."""
    token = _WEBHOOK_SECRET.set(secret)
    try:
        yield
    finally:
        _WEBHOOK_SECRET.reset(token)


_CHALLENGE_SECRET: ContextVar[str] = ContextVar("kazsocial_challenge_secret", default="")


def challenge_secret(config: Mapping[str, object]) -> str:
    """The secret a webhook challenge is compared with; ``accept_challenge`` reads it here.

    It is the connected account's ``webhook_challenge_ref``, inside that one
    call and nowhere else, and empty when the account stores none. There is no
    fallback to *config*: it is never a setting. An empty one matches nothing.
    """
    del config
    return _CHALLENGE_SECRET.get()


@contextmanager
def answering_with(secret: str) -> Iterator[None]:
    """For the caller of ``accept_challenge``: the account's challenge secret."""
    token = _CHALLENGE_SECRET.set(secret)
    try:
        yield
    finally:
        _CHALLENGE_SECRET.reset(token)


@dataclass(frozen=True, slots=True)
class ConnectField:
    """One value the person types to connect an account. A secret goes to the vault."""

    name: str
    title: Bilingual
    secret: bool = False
    required: bool = True


@dataclass(frozen=True, slots=True)
class ConnectForm:
    """How an account of a network is connected. The screens are drawn from it."""

    #: ``start_connect`` and ``finish_connect`` send the person to the platform.
    sign_in: bool = False
    #: What ``connect_with_keys`` asks for. ``verify_token`` is added by the core.
    keys: tuple[ConnectField, ...] = ()


@dataclass(frozen=True, slots=True)
class NetworkOffer:
    """A network the organisation can use."""

    id: str
    title: Bilingual
    form: ConnectForm


class NetworkPort(Port):
    """The contract every public network implements.

    The class lives here. A network module implements it in ``adapters/``, not
    by declaring another ``NetworkPort`` in its own ``ports.py``. Its
    ``ports.py`` holds only what that network alone has.

    Every method that acts on the network takes a :class:`Permit`; the network
    module checks it covers the action, and records the action in the effect
    journal before sending it.

    A platform reports what is not a message, such as a follow, a block or a
    deletion, through the same ``receive`` and ``fetch_new``: a
    :class:`ReceivedInteraction` whose ``kind`` is a key of
    :attr:`EVENT_EFFECTS`. For a deletion its ``external_id`` is the id of the
    deleted message.
    """

    #: How an account is connected. The default offers no way from the screens.
    CONNECT: ClassVar[ConnectForm] = ConnectForm()

    #: The kinds this network reports that are events, and what each does.
    EVENT_EFFECTS: ClassVar[Mapping[str, EventEffect]] = MappingProxyType({})
    #: Interaction kinds whose newer message shows the person no longer blocks.
    UNBLOCKING_KINDS: ClassVar[frozenset[str]] = frozenset()
    #: The challenge this platform POSTs in a body, answered by the core. None:
    #: every POST with a body is a delivery.
    WEBHOOK_CHALLENGE: ClassVar[BodyChallenge | None] = None
    #: The words this platform expects when a delivery was taken. None: an
    #: empty answer.
    WEBHOOK_ANSWER: ClassVar[DeliveryAnswer | None] = None

    #: The longest the platform lets its content be kept. The runtime clears
    #: the words of older messages by itself. None: no limit is declared.
    CONTENT_MAX_AGE: ClassVar[timedelta | None] = None

    @pure
    @abstractmethod
    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        """What the network and the account's plan allow. No outside call."""

    #: Seconds of silence after which a held-open connection is taken for dead.
    #: Yield an empty ``StreamEvent`` for each heartbeat the platform answers.
    STREAM_IDLE_S: ClassVar[float] = 120.0

    async def open_stream(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> AsyncIterator[StreamEvent]:
        """A ``stream`` network: connect, resume from *cursor*, and yield what arrives.

        One worker holds it for one account. What you yield is stored, with its
        cursor, before your generator goes on, so acknowledge after the
        ``yield``. Close the connection in a ``finally``. Return or raise when
        it ends: the core connects again, waiting longer after each failure.
        """
        raise NotWired("runtime.intake.stream")
        yield  # pragma: no cover - makes this an async generator

    @pure
    @contract
    async def text_length(self, ctx: Context, text: str) -> int:
        """How long *text* is, in the same units as ``max_text_length``.

        The default is UTF-16 code units. A platform that sets nothing keeps
        this count, which is how the approval desk counts today.
        """
        del ctx
        return utf16_units(text)

    @pure
    @abstractmethod
    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        """The network's own rules, which no setting can loosen. No outside call."""

    @pure
    @abstractmethod
    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        """What each floor says about *proposed*. No outside call. The governor refuses on any refusal."""

    async def connect_with_keys(
        self, ctx: Context, workspace_id: WorkspaceId, keys: Mapping[str, str]
    ) -> ConnectedAccount:
        """Connect from values a member copied from the platform, for a network with no
        sign-in page. The platform is asked first; a failure keeps nothing."""
        self._not_wired()

    async def renew_token(
        self, ctx: Context, account_id: ConnectedAccountId, token: str
    ) -> None:
        """Replace the token of an account connected with :meth:`connect_with_keys`."""
        self._not_wired()

    @abstractmethod
    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        """Begin connecting an account: where its owner signs in."""

    @abstractmethod
    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        """Finish connecting, once the owner signed in; the tokens go to the vault."""

    @abstractmethod
    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        """Revoke the tokens and stop all work for the account."""

    @pure
    @tenantless
    @abstractmethod
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        """Whether a webhook really comes from the network, before the organisation is known.

        A signature check uses the secret and the body. It does not call the network.
        An empty secret or a signature that cannot be proved is false. The secret
        is :func:`webhook_secret`, which is the connected account's own when it
        stores one.
        """

    @pure
    @tenantless
    @abstractmethod
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        """Echo a subscription challenge, or None when the request is not one.

        The echo is computed from the query. A platform that sends a verify token
        is compared with :func:`challenge_secret`, the account's own; an empty
        one never matches. A signed echo uses :func:`webhook_secret`.
        """

    @pure
    @tenantless
    @abstractmethod
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        """Turn a verified webhook into interactions. Parsing does not call the network."""

    @pure
    @tenantless
    async def answer_delivery(
        self, headers: Mapping[str, str], body: bytes,
    ) -> DeliveryAnswer | None:
        """An answer made for this delivery, such as a confirmation code.

        Called only after the signature was verified and something of the
        delivery was stored. It stores and sends nothing, and it names no person
        and holds no secret: an answer that carries a sender's id, name or words
        is not given out. None keeps :attr:`WEBHOOK_ANSWER`.
        """
        del headers, body
        return None

    @abstractmethod
    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        """Poll for interactions since *cursor*."""

    @abstractmethod
    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        """The thread or conversation around an interaction, oldest first."""

    @abstractmethod
    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        """Publish something new."""

    @abstractmethod
    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """Reply in public to an interaction."""

    @abstractmethod
    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """Send in a private conversation the person started."""

    @abstractmethod
    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        """Delete something the account published."""

    @abstractmethod
    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        """Check the network after an unknown outcome: done, or refused. Never a blind retry."""

    @abstractmethod
    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        """What the network says about a person; None when they are gone."""

    @abstractmethod
    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        """What was deleted or hidden on the network since *since*, for the forget path."""


#: Every enum of this port, with its titles in English and Arabic.
ENUM_TITLES: Final[dict[type[StrEnum], dict[Any, Bilingual]]] = {
    AccountStatus: {
        AccountStatus.CONNECTED: B("Connected", "متصل"),
        AccountStatus.NEEDS_REAUTH: B("Needs signing in again", "يحتاج إلى تسجيل الدخول مجددًا"),
        AccountStatus.RESTRICTED: B("Restricted by the network", "مقيّد من المنصة"),
        AccountStatus.DISCONNECTED: B("Disconnected", "غير متصل"),
    },
    Visibility: {
        Visibility.PUBLIC: B("Public", "علني"),
        Visibility.PRIVATE: B("Private", "خاص"),
    },
    TemplateStatus: {
        TemplateStatus.PENDING: B("Pending", "قيد المراجعة"),
        TemplateStatus.APPROVED: B("Approved", "معتمد"),
        TemplateStatus.REJECTED: B("Rejected", "مرفوض"),
    },
    LinkState: {
        LinkState.PROPOSED: B("Waiting for consent", "بانتظار الموافقة"),
        LinkState.CONFIRMED: B("Consented", "تمت الموافقة"),
        LinkState.REVOKED: B("Revoked", "أُلغي"),
    },
    DraftState: {
        DraftState.DRAFTING: B("Drafting", "قيد الصياغة"),
        DraftState.SUBMITTED: B("Waiting for approval", "بانتظار الاعتماد"),
        DraftState.APPROVED: B("Approved", "معتمد"),
        DraftState.REJECTED: B("Rejected", "مرفوض"),
        DraftState.SCHEDULED: B("Scheduled", "مجدول"),
        DraftState.PUBLISHED: B("Published", "منشور"),
        DraftState.DISCARDED: B("Discarded", "مُهمَل"),
    },
    PublicationState: {
        PublicationState.PENDING: B("Pending", "قيد الإرسال"),
        PublicationState.PUBLISHED: B("Published", "منشور"),
        PublicationState.FAILED: B("Failed", "فشل"),
        PublicationState.OUTCOME_UNKNOWN: B("Outcome unknown", "النتيجة غير معروفة"),
        PublicationState.DELETED: B("Deleted", "محذوف"),
    },
    InboxStatus: {
        InboxStatus.OPEN: B("Open", "مفتوح"),
        InboxStatus.ASSIGNED: B("Assigned", "مُسند"),
        InboxStatus.SNOOZED: B("Snoozed", "مؤجل"),
        InboxStatus.ESCALATED: B("Escalated", "مُصعّد"),
        InboxStatus.HANDLED: B("Handled", "تمت معالجته"),
        InboxStatus.IGNORED: B("Ignored", "تم تجاهله"),
    },
    ReplyTokenState: {
        ReplyTokenState.NONE: B("No token", "لا رمز"),
        ReplyTokenState.READY: B("Ready", "جاهز"),
        ReplyTokenState.EXPIRED: B("Expired", "منتهي الصلاحية"),
        ReplyTokenState.SPENT: B("Already used", "استُعمل"),
    },
    EventEffect: {
        EventEffect.NOTHING: B("Keeps nothing", "لا يحفظ شيئًا"),
        EventEffect.BLOCKS: B("Blocks the account", "يحظر الحساب"),
        EventEffect.UNBLOCKS: B("Unblocks the account", "يلغي حظر الحساب"),
        EventEffect.DELETES: B("Deletes a message", "يحذف رسالة"),
        EventEffect.DELETES_PERSON: B("Deletes a person", "يحذف شخصا"),
        EventEffect.DELIVERY_FAILED: B("Marks a send undelivered", "يعلّم إرسالا بأنه لم يصل"),
    },
    DeletionKind: {
        DeletionKind.CONTENT: B("Content", "محتوى"),
        DeletionKind.PERSON: B("Person", "شخص"),
    },
    NetworkDeletionKind: {
        NetworkDeletionKind.DELETED: B("Deleted", "محذوف"),
        NetworkDeletionKind.WITHHELD: B("Withheld", "محجوب"),
        NetworkDeletionKind.PROTECTED: B("Protected", "محمي"),
        NetworkDeletionKind.SUSPENDED: B("Suspended", "موقوف"),
    },
}
