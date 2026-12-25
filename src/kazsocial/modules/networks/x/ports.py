"""X: the contracts for everything KazSocial does on X, through the official X API.

One module covers the whole X area from day 0: connected accounts and
sign-in, the API itself, streams, webhooks, compliance, the post ledger,
rate limits, the plan probe, the X data KazSocial keeps, X Chat encryption and
the X simulator. Adding an X feature later fills in an adapter or a service;
it never changes these contracts.

Lists of KazSocial's own records page with ``kazsocial.kernel.paging``; lists read from
X keep X's own paging (``XPage``: X's ``next_token`` and the ``includes`` beside
the page).

Two kinds of identifier live here, and they are never mixed:

* ``X...Id``: KazSocial's own row ids (UUID v7), one kind per X table;
* ``X...Ref``: the ids X itself assigns (strings: a post id, a user id, a
  media key). A post KazSocial published has an ``XPublicationId`` and, once X
  accepts it, an ``XPostRef``.

Secrets never appear here. A token or key is held by the vault, and a value
type carries only an ``XSecretRef`` to it.

Every outward write (a post, a reply, a like, a message) takes the
``EffectId`` the effect journal gave it and returns an ``EffectResult``:
done, refused before anything was sent, or unknown. The adapter decides
which, because only it knows whether the request left the machine. An
unknown outcome is checked on X, never retried blindly.
"""

from __future__ import annotations

import re
from abc import abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import NewType
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, TenantId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.text import fold
from kazsocial.kernel.base import Port, tenantless
from kazsocial.modules.conversations.ports import (
    PRIVATE_OPT_OUT_WORDS, ConversationId, DraftId, EventEffect, InteractionId,
)

#: A post deleted on the network. The adapter declares this as its event effect.
DELETED_POST = "x.post_deleted"
EVENT_EFFECTS = {DELETED_POST: EventEffect.DELETES}

#: What X alone stores for a connected account. The API names this constant.
ACCOUNT_DETAILS_TABLE = "x_account_details"
from kazsocial.modules.effects.ports import EffectId

# --------------------------------------------------------------------------
# KazSocial's own row ids (UUID v7), one kind per X table
# --------------------------------------------------------------------------

XAppId = NewType("XAppId", UUID)
XAccountId = NewType("XAccountId", UUID)
XTokenId = NewType("XTokenId", UUID)
XAuthAttemptId = NewType("XAuthAttemptId", UUID)
XPostRecordId = NewType("XPostRecordId", UUID)
XPublicationId = NewType("XPublicationId", UUID)
XDraftId = NewType("XDraftId", UUID)
XDraftVersionId = NewType("XDraftVersionId", UUID)
XThreadId = NewType("XThreadId", UUID)
XThreadItemId = NewType("XThreadItemId", UUID)
XMediaId = NewType("XMediaId", UUID)
XPollId = NewType("XPollId", UUID)
XChatConversationId = NewType("XChatConversationId", UUID)
XListId = NewType("XListId", UUID)
XSpaceId = NewType("XSpaceId", UUID)
XCommunityId = NewType("XCommunityId", UUID)
XBookmarkId = NewType("XBookmarkId", UUID)
XLikeId = NewType("XLikeId", UUID)
XMonitorId = NewType("XMonitorId", UUID)
XStreamRuleId = NewType("XStreamRuleId", UUID)
XWebhookSubscriptionId = NewType("XWebhookSubscriptionId", UUID)
XActivityEventId = NewType("XActivityEventId", UUID)
XQuotaEntryId = NewType("XQuotaEntryId", UUID)
XUsageSnapshotId = NewType("XUsageSnapshotId", UUID)
XComplianceJobId = NewType("XComplianceJobId", UUID)
XPostMetricsId = NewType("XPostMetricsId", UUID)
XUserMetricsId = NewType("XUserMetricsId", UUID)
XTrendsSnapshotId = NewType("XTrendsSnapshotId", UUID)
XCommunityNoteId = NewType("XCommunityNoteId", UUID)
XMonitorMatchId = NewType("XMonitorMatchId", UUID)

# --------------------------------------------------------------------------
# Ids X assigns (strings), and the vault reference
# --------------------------------------------------------------------------

XPostRef = NewType("XPostRef", str)
XUserRef = NewType("XUserRef", str)
XListRef = NewType("XListRef", str)
XMediaRef = NewType("XMediaRef", str)  # media_id_string, used to attach media
XMediaKey = NewType("XMediaKey", str)  # media_key, used to read media back
XSpaceRef = NewType("XSpaceRef", str)
XCommunityRef = NewType("XCommunityRef", str)
XDmConversationRef = NewType("XDmConversationRef", str)
XDmEventRef = NewType("XDmEventRef", str)
XChatConversationRef = NewType("XChatConversationRef", str)
XChatMessageRef = NewType("XChatMessageRef", str)
XChatRequestRef = NewType("XChatRequestRef", str)
XNoteRef = NewType("XNoteRef", str)
XComplianceJobRef = NewType("XComplianceJobRef", str)
XWebhookRef = NewType("XWebhookRef", str)
XStreamRuleRef = NewType("XStreamRuleRef", str)
XStreamConnectionRef = NewType("XStreamConnectionRef", str)
XActivitySubscriptionRef = NewType("XActivitySubscriptionRef", str)
XBookmarkFolderRef = NewType("XBookmarkFolderRef", str)
XNativeDraftRef = NewType("XNativeDraftRef", str)  # a draft kept by X itself
XArticleRef = NewType("XArticleRef", str)
XBroadcastRef = NewType("XBroadcastRef", str)
XNewsRef = NewType("XNewsRef", str)
XBotRef = NewType("XBotRef", str)
XWoeid = NewType("XWoeid", int)  # Yahoo "where on earth" id, used by trends
#: A reference into the vault (``secret_refs``); never the secret itself.
XSecretRef = NewType("XSecretRef", str)

# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------


class XAuthKind(StrEnum):
    """How a request is signed. Values match ``auth`` in operations.json."""

    OAUTH1_USER = "user"  # OAuth 1.0a user context (four keys)
    OAUTH2_USER = "oauth2"  # OAuth 2.0 user token, from PKCE sign-in
    APP = "app"  # the app's bearer token: app-only, no user


class XSignInKind(StrEnum):
    """How the connected account signed in. One value, stored on the account."""

    OAUTH2_PKCE = "oauth2_pkce"
    OAUTH1A = "oauth1a"


class XAppKind(StrEnum):
    """Whose X developer app signs the account's requests."""

    OWN = "own"  # the organisation's own developer app and plan
    SHARED = "shared"  # the installation's app, shared by its organisations


class XApiPlan(StrEnum):
    """The X API access level of a developer app."""

    FREE = "free"
    BASIC = "basic"
    PRO = "pro"
    ENTERPRISE = "enterprise"
    PAY_PER_USE = "pay_per_use"
    UNKNOWN = "unknown"


class XAccountStatus(StrEnum):
    """Combined reading for a service. Not a column.

    The stored pieces are ``conv_accounts.status`` and ``x_account_details.x_status``.
    """

    PENDING = "pending"  # authorization started, not finished
    CONNECTED = "connected"
    NEEDS_REAUTH = "needs_reauth"  # token expired, refused or revoked
    SUSPENDED = "suspended"
    LOCKED = "locked"  # X locked the account until its owner acts
    RESTRICTED = "restricted"  # X limits what it may do (read-only, write-limited)
    DEACTIVATED = "deactivated"
    DISCONNECTED = "disconnected"


class XRestriction(StrEnum):
    """``x_account_details.x_status``. Empty means no X-only restriction."""

    NONE = ""
    TOKEN_FAILED = "token_failed"
    SUSPENDED = "suspended"
    LOCKED = "locked"


class XAuthAttemptStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"


class XLabelState(StrEnum):
    """Whether X shows the "automated" label on the account."""

    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"


def automated_label_confirmed(state: XLabelState) -> bool:
    """``x.floor.automated_label`` passes only when X shows the label."""
    return state is XLabelState.PRESENT


class XReplySettings(StrEnum):
    """Who may reply to a post. Chosen when the post is created."""

    EVERYONE = "everyone"
    MENTIONED_USERS = "mentionedUsers"
    FOLLOWING = "following"
    SUBSCRIBERS = "subscribers"
    VERIFIED = "verified"


class XMediaCategory(StrEnum):
    TWEET_IMAGE = "tweet_image"
    TWEET_GIF = "tweet_gif"
    TWEET_VIDEO = "tweet_video"
    AMPLIFY_VIDEO = "amplify_video"
    DM_IMAGE = "dm_image"
    DM_GIF = "dm_gif"
    DM_VIDEO = "dm_video"
    SUBTITLES = "subtitles"


class XSensitiveKind(StrEnum):
    """Content warnings X can put on media."""

    ADULT_CONTENT = "adult_content"
    GRAPHIC_VIOLENCE = "graphic_violence"
    OTHER = "other"


class XUploadState(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"  # X forgets an unused media id after a day


class XPublicationKind(StrEnum):
    POST = "post"
    REPLY = "reply"
    QUOTE = "quote"
    THREAD_ITEM = "thread_item"
    POLL = "poll"
    COMMUNITY_POST = "community_post"
    ARTICLE = "article"
    REPOST = "repost"
    EDIT = "edit"


class XPublicationState(StrEnum):
    RESERVED = "reserved"  # checks passed, quota reserved, not sent
    SENDING = "sending"
    PUBLISHED = "published"
    REFUSED = "refused"  # refused before anything was sent
    FAILED = "failed"  # X answered with an error: nothing was posted
    OUTCOME_UNKNOWN = "outcome_unknown"  # may or may not exist on X
    ABSENT_ON_X = "absent_on_x"  # checked on X after an unknown outcome: not there
    SUPERSEDED = "superseded"  # replaced by an edit
    DELETED = "deleted"


class XDraftState(StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    DISCARDED = "discarded"


class XDraftSource(StrEnum):
    MEMBER = "member"  # written by a person
    AGENT = "agent"  # written by the agent from a brief
    MENTION = "mention"  # a reply drafted for a mention
    DM = "dm"
    CAMPAIGN = "campaign"
    TEMPLATE = "template"
    X_NATIVE = "x_native"  # imported from X's own drafts


class XIntakeMode(StrEnum):
    """How mentions and messages reach KazSocial."""

    POLLING = "polling"
    FILTERED_STREAM = "filtered_stream"
    ACCOUNT_ACTIVITY = "account_activity"  # Account Activity webhooks
    X_ACTIVITY = "x_activity"  # X Activity API subscriptions
    STREAM_WEBHOOK = "stream_webhook"  # filtered stream delivered to a webhook


class XStreamKind(StrEnum):
    FILTERED = "filtered"
    SAMPLE = "sample"
    SAMPLE10 = "sample10"
    FIREHOSE = "firehose"
    LIKES_SAMPLE10 = "likes_sample10"
    LIKES_FIREHOSE = "likes_firehose"
    ACTIVITY = "activity"
    POSTS_COMPLIANCE = "posts_compliance"
    USERS_COMPLIANCE = "users_compliance"
    LIKES_COMPLIANCE = "likes_compliance"
    LABELS = "labels"


class XStreamEventKind(StrEnum):
    POST = "post"
    LIKE = "like"
    ACTIVITY = "activity"
    COMPLIANCE = "compliance"
    KEEP_ALIVE = "keep_alive"
    ERROR = "error"  # an operational error X sent in the stream


class XActivityEventKind(StrEnum):
    """Account Activity and X Activity events."""

    POST_CREATE = "post_create"
    POST_DELETE = "post_delete"
    LIKE = "like"
    FOLLOW = "follow"
    UNFOLLOW = "unfollow"
    BLOCK = "block"
    UNBLOCK = "unblock"
    MUTE = "mute"
    UNMUTE = "unmute"
    DM_EVENT = "dm_event"
    DM_TYPING = "dm_typing"
    DM_READ = "dm_read"
    CHAT_EVENT = "chat_event"
    PROFILE_UPDATE = "profile_update"
    USER_REVOKE = "user_revoke"  # the user revoked the app's access
    OTHER = "other"


class XComplianceKind(StrEnum):
    POSTS = "tweets"
    USERS = "users"


class XComplianceJobStatus(StrEnum):
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    FAILED = "failed"
    EXPIRED = "expired"


class XComplianceAction(StrEnum):
    """What X says happened to a post or user. Each one is honoured locally."""

    DELETE = "delete"
    WITHHELD = "withheld"
    DROP = "drop"
    UNDROP = "undrop"
    SCRUB_GEO = "scrub_geo"
    USER_DELETE = "user_delete"
    USER_PROTECT = "user_protect"
    USER_UNPROTECT = "user_unprotect"
    USER_SUSPEND = "user_suspend"
    USER_UNSUSPEND = "user_unsuspend"
    USER_WITHHELD = "user_withheld"
    USER_PROFILE_CHANGE = "user_profile_change"
    LABEL = "label"
    LIKE_DELETE = "like_delete"
    OTHER = "other"


class XCapability(StrEnum):
    """Something an X account may or may not do under its app's plan."""

    READ_POSTS = "read_posts"
    READ_MENTIONS = "read_mentions"
    READ_TIMELINE = "read_timeline"
    SEARCH_RECENT = "search_recent"
    SEARCH_ALL = "search_all"
    COUNTS_RECENT = "counts_recent"
    COUNTS_ALL = "counts_all"
    FILTERED_STREAM = "filtered_stream"
    SAMPLE_STREAM = "sample_stream"
    FIREHOSE = "firehose"
    WRITE_POSTS = "write_posts"
    EDIT_POSTS = "edit_posts"
    LONG_POSTS = "long_posts"  # longer than 280 weighted characters
    POLLS = "polls"
    MEDIA_UPLOAD = "media_upload"
    VIDEO_UPLOAD = "video_upload"
    LIKES = "likes"
    REPOSTS = "reposts"
    FOLLOWS = "follows"
    BOOKMARKS = "bookmarks"
    LISTS = "lists"
    MUTES_BLOCKS = "mutes_blocks"
    DM_READ = "dm_read"
    DM_WRITE = "dm_write"
    X_CHAT = "x_chat"
    SPACES = "spaces"
    COMMUNITIES = "communities"
    COMMUNITY_NOTES = "community_notes"
    TRENDS = "trends"
    PERSONALIZED_TRENDS = "personalized_trends"
    NEWS = "news"
    POST_ANALYTICS = "post_analytics"
    USAGE = "usage"
    ACCOUNT_ACTIVITY = "account_activity"
    X_ACTIVITY = "x_activity"
    COMPLIANCE = "compliance"
    ARTICLES = "articles"
    BROADCASTS = "broadcasts"


class XCapabilityState(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"  # X answered 403
    RATE_LIMITED = "rate_limited"  # X answered 429 while probing
    NOT_IN_PLAN = "not_in_plan"  # known from the declared plan, not probed
    ERROR = "error"
    NOT_RUN = "not_run"


class XCountGranularity(StrEnum):
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"


class XSortOrder(StrEnum):
    RECENCY = "recency"
    RELEVANCY = "relevancy"


class XEngagementKind(StrEnum):
    LIKE = "like"
    UNLIKE = "unlike"
    REPOST = "repost"
    UNREPOST = "unrepost"
    FOLLOW = "follow"
    UNFOLLOW = "unfollow"
    BOOKMARK = "bookmark"
    UNBOOKMARK = "unbookmark"
    MUTE = "mute"
    UNMUTE = "unmute"
    BLOCK = "block"
    UNBLOCK = "unblock"
    HIDE_REPLY = "hide_reply"
    UNHIDE_REPLY = "unhide_reply"
    BLOCK_DMS = "block_dms"
    UNBLOCK_DMS = "unblock_dms"


class XSkipReason(StrEnum):
    OWN_POST = "own_post"
    ALREADY_SEEN = "already_seen"
    ALREADY_REPLIED = "already_replied"
    BLOCKED_AUTHOR = "blocked_author"
    MUTED_AUTHOR = "muted_author"
    NOT_ADDRESSED = "not_addressed"  # the account is only tagged along
    TOO_OLD = "too_old"
    AUTHOR_LIMIT = "author_limit"  # replied to this author enough today
    REPLY_POLICY = "reply_policy"
    QUIET_HOURS = "quiet_hours"
    QUOTA = "quota"
    KILL_SWITCH = "kill_switch"
    MODERATION = "moderation"
    DELETED_ON_X = "deleted_on_x"


# Operators read from docs.x.com on 17 Dec 2026. The page is recorded in docs/08.
# conversation_id names a post. A longer operator name is matched first.
_NAMED_ACCOUNT = re.compile(
    r"(?<![a-z0-9_])(?P<op>retweets_of|from|to|list|url):"
    r"\s*[\"']*\s*@?\s*(?P<value>[^\s\"')]+)",
)
_MENTION = re.compile(r"(?<![a-z0-9_])@(?P<name>[^\s\"'(),.;:!?]+)")
_PROFILE_HOST = re.compile(
    r"^(?:https?://)?(?:[a-z0-9-]+\.)*(?:x|twitter)\.com(?P<path>/[^?#]*)?$",
)
_NOT_A_PROFILE = frozenset({
    "i", "intent", "share", "search", "hashtag", "home", "explore",
    "settings", "tos", "privacy", "status", "statuses", "compose",
})


def named_accounts(query: str) -> tuple[str, ...]:
    """Handles and ids *query* names, after fold. Empty when it names nobody."""
    folded = fold(query)
    found: list[str] = []
    for match in _NAMED_ACCOUNT.finditer(folded):
        op = match.group("op")
        value = _clean_account(match.group("value"))
        if op == "url":
            handle = _profile_account(value)
            if handle:
                _add_account(found, handle)
            continue
        if op == "list":
            owner, slash, _rest = value.partition("/")
            _add_account(found, owner if slash else value)
            continue
        _add_account(found, value)
    for match in _MENTION.finditer(folded):
        _add_account(found, match.group("name"))
    return tuple(found)


def _clean_account(value: str) -> str:
    text = value.strip().strip("\"'").lstrip("(").lstrip("@")
    return text.rstrip(".,;:!?\"')")


def _add_account(found: list[str], name: str) -> None:
    name = _clean_account(name)
    if name and name not in found:
        found.append(name)


def _profile_account(value: str) -> str | None:
    """The handle or user id in a profile URL, including one that continues to a status."""
    raw = value.split("?")[0].split("#")[0].rstrip(".,;:!?\"'")
    host = _PROFILE_HOST.fullmatch(raw.rstrip("/"))
    if host is None:
        return None
    parts = [part for part in (host.group("path") or "").split("/") if part]
    if not parts:
        return None
    if parts[0] == "i" and len(parts) >= 3 and parts[1] == "user":
        return parts[2]
    if parts[0] in _NOT_A_PROFILE:
        return None
    return parts[0]


class XMonitorKind(StrEnum):
    KEYWORD = "keyword"
    QUERY = "query"  # a full X search query
    HASHTAG = "hashtag"
    CASHTAG = "cashtag"
    ACCOUNT = "account"  # posts from one account, only with consent
    DOMAIN = "domain"  # posts linking to a web domain
    BRAND = "brand"  # the organisation's own names, in every spelling
    TREND = "trend"  # a subject that may start trending
    NEWS = "news"  # X news stories on a subject


class XTrendScope(StrEnum):
    WORLDWIDE = "worldwide"
    COUNTRY = "country"
    TOWN = "town"
    PERSONALIZED = "personalized"


class XMetricsKind(StrEnum):
    PUBLIC = "public"
    ORGANIC = "organic"
    NON_PUBLIC = "non_public"
    PROMOTED = "promoted"


class XNoteStatus(StrEnum):
    NEEDS_MORE_RATINGS = "needs_more_ratings"
    CURRENTLY_RATED_HELPFUL = "currently_rated_helpful"
    CURRENTLY_RATED_NOT_HELPFUL = "currently_rated_not_helpful"
    DELETED = "deleted"
    UNKNOWN = "unknown"


class XThreadNumbering(StrEnum):
    NONE = "none"
    FRACTION = "fraction"  # "1/5"
    ARABIC_INDIC = "arabic_indic"  # "١/٥", for Arabic threads


class XLiveState(StrEnum):
    SCHEDULED = "scheduled"
    RUNNING = "running"
    ENDED = "ended"


class XSimFault(StrEnum):
    """A failure the X simulator can be told to produce on the next call."""

    TIMEOUT_BEFORE_SEND = "timeout_before_send"  # safe to correct: refused
    TIMEOUT_AFTER_SEND = "timeout_after_send"  # the post exists: unknown outcome
    HTTP_400 = "http_400"
    HTTP_401 = "http_401"
    HTTP_403 = "http_403"
    HTTP_429 = "http_429"
    HTTP_503 = "http_503"
    DUPLICATE_CONTENT = "duplicate_content"
    ACCOUNT_SUSPENDED = "account_suspended"
    ACCOUNT_LOCKED = "account_locked"
    STREAM_DISCONNECT = "stream_disconnect"


# --------------------------------------------------------------------------
# Value types: reading
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XFieldSet:
    """Which fields and expansions X returns. Empty means the adapter's defaults."""

    post_fields: tuple[str, ...] = ()
    user_fields: tuple[str, ...] = ()
    media_fields: tuple[str, ...] = ()
    poll_fields: tuple[str, ...] = ()
    place_fields: tuple[str, ...] = ()
    list_fields: tuple[str, ...] = ()
    space_fields: tuple[str, ...] = ()
    expansions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class XReadOptions:
    """Paging, time window and fields for a read."""

    max_results: int | None = None
    page_token: str | None = None
    since_id: XPostRef | None = None
    until_id: XPostRef | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    sort_order: XSortOrder | None = None
    exclude: tuple[str, ...] = ()  # "replies", "retweets"
    fields: XFieldSet | None = None


@dataclass(frozen=True, slots=True)
class XPage[T]:
    """One page of a list X returns."""

    items: tuple[T, ...] = ()
    next_token: str | None = None
    previous_token: str | None = None
    result_count: int = 0
    #: Related objects X returned beside the page (users, media, polls...).
    includes: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XRateLimitState:
    """What X's ``x-rate-limit-*`` headers said about one endpoint."""

    operation_id: str
    limit: int | None = None
    remaining: int | None = None
    reset_at: datetime | None = None
    #: The 24-hour posting limits X reports on writes.
    user_24h_limit: int | None = None
    user_24h_remaining: int | None = None
    app_24h_limit: int | None = None
    app_24h_remaining: int | None = None
    observed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XApiResponse:
    """X's answer to one call: data, includes, errors and limits, never raw tokens."""

    status: int
    data: object = None
    includes: Mapping[str, object] = field(default_factory=dict)
    errors: tuple[Mapping[str, object], ...] = ()
    meta: Mapping[str, object] = field(default_factory=dict)
    rate_limit: XRateLimitState | None = None
    #: X's ``x-transaction-id``, for support requests to X.
    transaction_id: str = ""


@dataclass(frozen=True, slots=True)
class XReferencedPost:
    kind: str  # "replied_to", "quoted", "retweeted"
    post: XPostRef


@dataclass(frozen=True, slots=True)
class XPost:
    """A post as X returned it. Always outside text."""

    id: XPostRef
    text: str
    author: XUserRef | None = None
    created_at: datetime | None = None
    lang: str | None = None
    conversation_id: XPostRef | None = None
    in_reply_to_user: XUserRef | None = None
    referenced: tuple[XReferencedPost, ...] = ()
    media_keys: tuple[XMediaKey, ...] = ()
    poll_id: str | None = None
    community: XCommunityRef | None = None
    reply_settings: XReplySettings | None = None
    possibly_sensitive: bool = False
    edit_history: tuple[XPostRef, ...] = ()
    public_metrics: Mapping[str, int] = field(default_factory=dict)
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XUser:
    """An X user as X returned it. Keyed by id, never by handle: handles change."""

    id: XUserRef
    username: str
    name: str = ""
    created_at: datetime | None = None
    description: str = ""
    location: str = ""
    url: str = ""
    protected: bool = False
    verified_type: str | None = None
    parody: bool = False
    profile_image_url: str = ""
    public_metrics: Mapping[str, int] = field(default_factory=dict)
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XMediaInfo:
    key: XMediaKey
    kind: str  # "photo", "video", "animated_gif"
    url: str = ""
    preview_url: str = ""
    alt_text: str = ""
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XPollInfo:
    id: str
    options: tuple[tuple[str, int], ...]  # (label, votes)
    duration_minutes: int | None = None
    end_at: datetime | None = None
    voting_status: str = ""  # "open", "closed"


@dataclass(frozen=True, slots=True)
class XListInfo:
    id: XListRef
    name: str
    description: str = ""
    private: bool = False
    owner: XUserRef | None = None
    member_count: int | None = None
    follower_count: int | None = None


@dataclass(frozen=True, slots=True)
class XSpaceInfo:
    id: XSpaceRef
    state: str  # "live", "scheduled", "ended"
    title: str = ""
    creator: XUserRef | None = None
    host_ids: tuple[XUserRef, ...] = ()
    scheduled_start: datetime | None = None
    started_at: datetime | None = None
    lang: str | None = None
    participant_count: int | None = None
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XCommunityInfo:
    id: XCommunityRef
    name: str
    description: str = ""
    member_count: int | None = None
    access: str = ""  # "public", "closed"
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XDmEvent:
    id: XDmEventRef
    kind: str  # "MessageCreate", "ParticipantsJoin", "ParticipantsLeave"
    conversation: XDmConversationRef | None = None
    sender: XUserRef | None = None
    text: str = ""
    created_at: datetime | None = None
    media_keys: tuple[XMediaKey, ...] = ()
    referenced_post: XPostRef | None = None
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XChatConversationInfo:
    id: XChatConversationRef
    is_group: bool = False
    title: str = ""
    members: tuple[XUserRef, ...] = ()
    muted: bool = False
    archived: bool = False
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XChatEvent:
    """One X Chat event. ``text`` is filled only after decryption."""

    id: XChatMessageRef
    conversation: XChatConversationRef
    kind: str  # "message", "reaction", "member_change", ...
    sender: XUserRef | None = None
    created_at: datetime | None = None
    text: str = ""
    encrypted: Mapping[str, object] = field(default_factory=dict)
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XTrend:
    name: str
    post_count: int | None = None
    woeid: XWoeid | None = None
    category: str = ""
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XTrendLocation:
    woeid: XWoeid
    name: str
    country_code: str = ""
    scope: XTrendScope = XTrendScope.COUNTRY


@dataclass(frozen=True, slots=True)
class XNewsStory:
    id: XNewsRef
    title: str
    summary: str = ""
    category: str = ""
    updated_at: datetime | None = None
    post_ids: tuple[XPostRef, ...] = ()
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XNoteInfo:
    id: XNoteRef
    post: XPostRef
    text: str = ""
    status: XNoteStatus = XNoteStatus.UNKNOWN
    created_at: datetime | None = None
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XCounts:
    """Post volume for a query, bucket by bucket."""

    query: str
    granularity: XCountGranularity
    buckets: tuple[tuple[datetime, datetime, int], ...] = ()  # (start, end, count)
    total: int = 0


@dataclass(frozen=True, slots=True)
class XPostAnalytics:
    post: XPostRef
    metrics: Mapping[str, int] = field(default_factory=dict)
    kind: XMetricsKind = XMetricsKind.PUBLIC
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True, slots=True)
class XUsage:
    """X's own count of the posts an app has read this cycle."""

    project_cap: int | None = None
    project_usage: int | None = None
    cap_reset_day: int | None = None
    daily: tuple[tuple[datetime, int], ...] = ()
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XUsageCredits:
    """Pay-per-use credit balance of the developer account."""

    balance: float | None = None
    currency: str = ""
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XDeveloperAccount:
    id: str
    plan: XApiPlan = XApiPlan.UNKNOWN
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XBookmarkFolder:
    id: XBookmarkFolderRef
    name: str


@dataclass(frozen=True, slots=True)
class XNativeDraft:
    id: XNativeDraftRef
    text: str
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XBroadcastInfo:
    id: XBroadcastRef
    state: XLiveState
    title: str = ""
    scheduled_start: datetime | None = None
    raw: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XBotInfo:
    id: XBotRef
    handle: str
    display_name: str = ""
    org_only: bool = False


# --------------------------------------------------------------------------
# Value types: writing
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XPollSpec:
    """A poll: two to four options, open five minutes to seven days."""

    options: tuple[str, ...]
    duration_minutes: int
    reply_settings: XReplySettings | None = None


@dataclass(frozen=True, slots=True)
class XPostRequest:
    """Everything ``POST /2/tweets`` accepts, in KazSocial's words."""

    text: str = ""
    reply_to: XPostRef | None = None
    exclude_reply_users: tuple[XUserRef, ...] = ()
    quote_of: XPostRef | None = None
    media: tuple[XMediaRef, ...] = ()
    tagged_users: tuple[XUserRef, ...] = ()
    poll: XPollSpec | None = None
    reply_settings: XReplySettings | None = None
    community: XCommunityRef | None = None
    share_with_followers: bool = False
    for_super_followers_only: bool = False
    place_id: str | None = None
    card_uri: str | None = None
    direct_message_deep_link: str | None = None
    #: Disclosure labels X shows on the post.
    made_with_ai: bool = False
    paid_partnership: bool = False
    nullcast: bool = False  # promoted-only, never shown to followers
    #: When set, the request edits this post instead of creating one.
    edit_of: XPostRef | None = None


@dataclass(frozen=True, slots=True)
class XMediaMetadata:
    alt_text: str = ""
    sensitive: frozenset[XSensitiveKind] = frozenset()
    allow_download: bool | None = None


@dataclass(frozen=True, slots=True)
class XUploadSession:
    """One chunked media upload (INIT, APPEND, FINALIZE, STATUS)."""

    media: XMediaRef
    state: XUploadState
    media_key: XMediaKey | None = None
    expires_at: datetime | None = None
    check_after_seconds: int | None = None
    progress_percent: int | None = None
    error: str = ""


@dataclass(frozen=True, slots=True)
class XDmMessage:
    text: str = ""
    media: tuple[XMediaRef, ...] = ()
    attached_post: XPostRef | None = None


@dataclass(frozen=True, slots=True)
class XChatMessage:
    """A message for X Chat; encrypted by the chat crypto port before it is sent."""

    text: str = ""
    media: tuple[str, ...] = ()
    reply_to: XChatMessageRef | None = None


@dataclass(frozen=True, slots=True)
class XListSpec:
    name: str
    description: str = ""
    private: bool = False


@dataclass(frozen=True, slots=True)
class XNoteRequest:
    """A Community Note, for an account admitted as a note writer."""

    post: XPostRef
    text: str
    classification: str  # "misinformed_or_potentially_misleading", "not_misleading"
    reasons: tuple[str, ...] = ()
    trustworthy_sources: bool = True
    test_mode: bool = True


@dataclass(frozen=True, slots=True)
class XArticleRequest:
    title: str
    content_state: Mapping[str, object]
    cover_media: XMediaRef | None = None


@dataclass(frozen=True, slots=True)
class XBroadcastRequest:
    title: str
    scheduled_start: datetime | None = None
    source: str | None = None
    category: str | None = None
    locale: str | None = None


# --------------------------------------------------------------------------
# Value types: auth, streams, webhooks, compliance, limits
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XAuthorizationStart:
    """Where to send a person to authorize an account, and how long it stays valid."""

    authorize_url: str
    state: str
    attempt_id: XAuthAttemptId
    kind: XAuthKind
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XAuthCallback:
    """What X sent back to the callback URL. Holds codes, never tokens."""

    state: str = ""
    code: str = ""  # OAuth 2.0
    oauth_token: str = ""  # OAuth 1.0a request token
    oauth_verifier: str = ""  # OAuth 1.0a
    error: str = ""
    error_description: str = ""


@dataclass(frozen=True, slots=True)
class XTokenGrant:
    """Tokens X granted, already stored in the vault: only references here."""

    kind: XAuthKind
    access_ref: XSecretRef
    x_user: XUserRef | None = None
    username: str = ""
    refresh_ref: XSecretRef | None = None
    secret_ref: XSecretRef | None = None  # OAuth 1.0a token secret
    scopes: frozenset[str] = frozenset()
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XStreamRule:
    value: str
    tag: str = ""
    id: XStreamRuleRef | None = None


@dataclass(frozen=True, slots=True)
class XStreamRuleChange:
    added: tuple[XStreamRule, ...] = ()
    deleted: tuple[XStreamRuleRef, ...] = ()
    invalid: tuple[tuple[str, str], ...] = ()  # (rule value, X's reason)
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class XStreamEvent:
    kind: XStreamEventKind
    received_at: datetime
    post: XPost | None = None
    matching_rules: tuple[XStreamRule, ...] = ()
    payload: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XStreamConnection:
    id: XStreamConnectionRef
    endpoint: str
    connected_at: datetime | None = None
    disconnected_at: datetime | None = None
    disconnect_reason: str = ""


@dataclass(frozen=True, slots=True)
class XWebhookInfo:
    id: XWebhookRef
    url: str
    valid: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XWebhookEvent:
    """One event from an X webhook, before or after its tenant is known."""

    kind: XActivityEventKind
    for_user: XUserRef | None
    received_at: datetime
    event_id: str = ""
    payload: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XActivitySubscription:
    """An X Activity API subscription (events for a user or a filter)."""

    event_type: str
    filter: Mapping[str, object]
    id: XActivitySubscriptionRef | None = None
    tag: str = ""
    webhook: XWebhookRef | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XComplianceJobInfo:
    id: XComplianceJobRef
    kind: XComplianceKind
    status: XComplianceJobStatus
    name: str = ""
    resumable: bool = False
    upload_url: str = ""
    upload_expires_at: datetime | None = None
    download_url: str = ""
    download_expires_at: datetime | None = None
    created_at: datetime | None = None
    error: str = ""


@dataclass(frozen=True, slots=True)
class XComplianceResult:
    """One post or user X says has changed; KazSocial must honour it."""

    subject: str  # a post id or a user id, by ``kind``
    kind: XComplianceKind
    action: XComplianceAction
    at: datetime | None = None
    reason: str = ""
    payload: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class XRateLimitKey:
    """Whose limit: X counts per app, per user and per endpoint."""

    app_id: XAppId
    operation_id: str
    account_id: XAccountId | None = None  # None for app-only calls


@dataclass(frozen=True, slots=True)
class XBackoff:
    """How long to wait before the next call; zero means go."""

    wait_seconds: float
    reason: str = ""
    refuse: bool = False  # the wait is longer than the policy allows: refuse instead


@dataclass(frozen=True, slots=True)
class XQuotaReservation:
    id: XQuotaEntryId
    account_id: XAccountId
    kind: XPublicationKind
    text_hash: str
    reserved_at: datetime
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XQuotaEntry:
    """One line of the post ledger, x_quota_ledger."""

    id: XQuotaEntryId
    account_id: XAccountId
    kind: XPublicationKind
    text_hash: str
    created_at: datetime
    post: XPostRef | None = None
    publication_id: XPublicationId | None = None
    released: bool = False
    deleted_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XQuotaStatus:
    account_id: XAccountId
    window: timedelta
    used: int
    limit: int | None
    resets_at: datetime | None = None
    monthly_posts_used: int | None = None
    monthly_posts_cap: int | None = None
    reads_used: int | None = None
    reads_cap: int | None = None
    near_limit: bool = False


@dataclass(frozen=True, slots=True)
class XDuplicateMatch:
    """An earlier post with the same folded text, inside the duplicate window."""

    account_id: XAccountId
    created_at: datetime
    post: XPostRef | None = None
    publication_id: XPublicationId | None = None


@dataclass(frozen=True, slots=True)
class XCapabilityReport:
    """What an account may do, measured by probing, never inferred from a plan name."""

    account_id: XAccountId
    measured_at: datetime | None
    plan: XApiPlan = XApiPlan.UNKNOWN
    states: Mapping[XCapability, XCapabilityState] = field(default_factory=dict)
    max_post_length: int = 280
    scopes: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class XTextLength:
    """X's weighted length: links count 23, most CJK and emoji count 2."""

    weighted: int
    maximum: int
    valid: bool

    @property
    def remaining(self) -> int:
        return self.maximum - self.weighted


@dataclass(frozen=True, slots=True)
class XThreadPlan:
    segments: tuple[str, ...]
    lengths: tuple[XTextLength, ...] = ()
    numbering: XThreadNumbering = XThreadNumbering.NONE


@dataclass(frozen=True, slots=True)
class XPolicyDecision:
    """A policy's answer before an outward action. Refusals say why, in both languages."""

    allowed: bool
    policy_id: str = ""
    reason: str = ""
    reason_ar: str = ""
    needs_approval: bool = False


# --------------------------------------------------------------------------
# Policies: setting families kept in tenant and workspace settings
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XConnectionPolicy:
    """How accounts are connected in a workspace."""

    max_accounts: int | None = None
    require_own_app: bool = False
    allowed_auth: frozenset[XAuthKind] = frozenset({XAuthKind.OAUTH2_USER, XAuthKind.OAUTH1_USER})
    scopes: frozenset[str] = frozenset()
    refresh_before: timedelta = timedelta(minutes=15)
    alert_before_expiry: timedelta = timedelta(days=3)
    require_automated_label: bool = True


@dataclass(frozen=True, slots=True)
class XPostingPolicy:
    """Limits on what is published, under X's own limits and the approval policy."""

    max_posts_per_day: int | None = None
    min_interval: timedelta | None = None
    duplicate_window: timedelta = timedelta(days=30)
    max_hashtags: int | None = 2
    max_mentions: int | None = None
    allow_links: bool = True
    allow_polls: bool = True
    allow_quotes: bool = True
    allow_edits: bool = True
    allow_deletes: bool = True
    default_reply_settings: XReplySettings = XReplySettings.EVERYONE
    label_made_with_ai: bool = False
    languages: frozenset[Locale] = frozenset({Locale.EN, Locale.AR})


@dataclass(frozen=True, slots=True)
class XThreadPolicy:
    max_items: int = 25
    numbering: XThreadNumbering = XThreadNumbering.NONE
    pause_between: timedelta = timedelta(seconds=2)
    stop_on_failure: bool = True


@dataclass(frozen=True, slots=True)
class XReplyPolicy:
    """When the agent may answer a mention, and when it must stay quiet."""

    enabled: bool = False
    only_when_addressed: bool = True
    max_replies_per_author_per_day: int = 3
    max_replies_per_conversation: int = 5
    min_author_followers: int | None = None
    max_post_age: timedelta = timedelta(days=2)
    skip_protected_authors: bool = True
    allowed_authors: frozenset[XUserRef] = frozenset()
    blocked_authors: frozenset[XUserRef] = frozenset()


@dataclass(frozen=True, slots=True)
class XEngagementPolicy:
    """Likes, reposts and follows. X's automation rules forbid automated bulk actions."""

    allow_automated_likes: bool = False
    allow_automated_reposts: bool = False
    allow_automated_follows: bool = False
    max_actions_per_day: int = 50
    never_follow_back_automatically: bool = True


@dataclass(frozen=True, slots=True)
class XDirectMessagePolicy:
    auto_reply: bool = False
    only_to_people_who_wrote_first: bool = True
    opt_out_words: frozenset[str] = PRIVATE_OPT_OUT_WORDS
    max_messages_per_person_per_day: int = 5


@dataclass(frozen=True, slots=True)
class XMediaPolicy:
    require_alt_text: bool = True
    alt_text_max_chars: int = 1000
    allowed_categories: frozenset[XMediaCategory] = frozenset(XMediaCategory)
    max_image_bytes: int = 5 * 1024 * 1024
    max_gif_bytes: int = 15 * 1024 * 1024
    max_video_bytes: int = 512 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class XRateLimitPolicy:
    max_wait: timedelta = timedelta(minutes=15)
    headroom: int = 1  # calls kept in reserve per window
    base_backoff: timedelta = timedelta(seconds=2)
    max_backoff: timedelta = timedelta(minutes=15)
    jitter: float = 0.2


@dataclass(frozen=True, slots=True)
class XQuotaPolicy:
    """Local caps under X's quota. A deleted post still counts: X counted it."""

    posts_per_24h: int | None = None
    posts_per_month: int | None = None
    reads_per_month: int | None = None
    near_limit_ratio: float = 0.8
    reservation_ttl: timedelta = timedelta(minutes=10)


@dataclass(frozen=True, slots=True)
class XAutomationRules:
    """X's automation rules, as floors no organisation setting can loosen."""

    no_duplicate_posts_across_accounts: bool = True
    no_unsolicited_mentions: bool = True
    no_automated_likes: bool = True
    no_bulk_follow_or_unfollow: bool = True
    no_trending_topic_hijacking: bool = True
    require_automated_account_label: bool = True
    reply_only_when_engaged: bool = True


# --------------------------------------------------------------------------
# Records: the rows KazSocial keeps about X (tables named in docs/06-architecture.md)
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XAppRecord:
    """An X developer app: the organisation's own, or the shared one."""

    id: XAppId
    kind: XAppKind
    name: str
    client_id: str = ""  # public OAuth 2.0 client id
    x_app_ref: str = ""  # X's numeric app id
    consumer_key_ref: XSecretRef | None = None
    consumer_secret_ref: XSecretRef | None = None
    client_secret_ref: XSecretRef | None = None
    bearer_ref: XSecretRef | None = None
    plan: XApiPlan = XApiPlan.UNKNOWN
    callback_urls: tuple[str, ...] = ()
    webhook: XWebhookRef | None = None


@dataclass(frozen=True, slots=True)
class XAccountRecord:
    """``x_account_details``: what X alone stores about one connected account."""

    id: XAccountId
    x_app_id: XAppId
    network: str = "x.network"
    verified_type: str | None = None
    x_status: XRestriction = XRestriction.NONE
    auth_kind: XSignInKind = XSignInKind.OAUTH2_PKCE
    scopes: frozenset[str] = frozenset()
    sensitive: bool = False
    automated_label: XLabelState = XLabelState.UNKNOWN
    label_checked_at: datetime | None = None
    managing_handle: str | None = None
    protected: bool = False
    connected_by: MemberId | None = None
    disconnected_at: datetime | None = None

    @property
    def restriction(self) -> XRestriction:
        """What the web shows for this account. The column stays ``x_status``."""
        return self.x_status


@dataclass(frozen=True, slots=True)
class XTokenRecord:
    """References to an account's tokens in the vault."""

    id: XTokenId
    account_id: XAccountId
    kind: XAuthKind
    access_ref: XSecretRef
    refresh_ref: XSecretRef | None = None
    secret_ref: XSecretRef | None = None
    scopes: frozenset[str] = frozenset()
    expires_at: datetime | None = None
    refreshed_at: datetime | None = None
    revoked_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XAuthAttemptRecord:
    """A sign-in with X that was started; short-lived.

    The state is kept only as a hash, and the PKCE verifier or OAuth 1.0a request
    token only as vault references.
    """

    id: XAuthAttemptId
    app_id: XAppId
    kind: XAuthKind
    state_hash: bytes
    redirect_uri: str
    expires_at: datetime
    status: XAuthAttemptStatus = XAuthAttemptStatus.PENDING
    workspace_id: WorkspaceId | None = None
    pkce_verifier_ref: XSecretRef | None = None
    request_token_ref: XSecretRef | None = None
    scopes: frozenset[str] = frozenset()
    initiated_by: MemberId | None = None
    account_id: XAccountId | None = None
    completed_at: datetime | None = None
    error_code: str = ""


@dataclass(frozen=True, slots=True)
class XPostRecord:
    """``x_posts``: a quoted post or a thread post that is not itself an interaction."""

    id: XPostRecordId
    x_account_id: XAccountId
    x_post_id: str
    author_x_user_id: str
    body: str
    author_handle: str | None = None
    lang: str | None = None
    x_created_at: datetime | None = None
    conversation_id: str | None = None
    in_reply_to_x_post_id: str | None = None
    quoted_x_post_id: str | None = None
    deleted_on_x_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XPublicationRecord:
    """A post KazSocial published, and so owns."""

    id: XPublicationId
    account_id: XAccountId
    kind: XPublicationKind
    state: XPublicationState
    text: str
    text_hash: str
    effect_id: EffectId | None = None
    post: XPostRef | None = None
    draft_id: XDraftId | None = None
    thread_id: XThreadId | None = None
    reply_to: XPostRef | None = None
    quote_of: XPostRef | None = None
    media: tuple[XMediaId, ...] = ()
    poll_id: XPollId | None = None
    community: XCommunityRef | None = None
    edit_of: XPublicationId | None = None
    published_by: MemberId | None = None
    approval_id: UUID | None = None
    published_at: datetime | None = None
    deleted_at: datetime | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class XDraftRecord:
    """A post or reply being written, before approval."""

    id: XDraftId
    account_id: XAccountId
    kind: XPublicationKind
    state: XDraftState
    source: XDraftSource
    current_version: int = 1
    created_by: MemberId | None = None
    mention_id: InteractionId | None = None
    thread_id: XThreadId | None = None
    scheduled_for: datetime | None = None
    approval_id: UUID | None = None
    campaign_item_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class XDraftContent:
    """What a draft version holds."""

    text: str = ""
    locale: Locale = Locale.EN
    media: tuple[XMediaId, ...] = ()
    poll: XPollSpec | None = None
    reply_settings: XReplySettings | None = None
    reply_to: XPostRef | None = None
    quote_of: XPostRef | None = None
    community: XCommunityRef | None = None
    made_with_ai: bool = False
    paid_partnership: bool = False


@dataclass(frozen=True, slots=True)
class XDraftVersionRecord:
    """Every version of a draft, kept for the audit trail."""

    id: XDraftVersionId
    draft_id: XDraftId
    number: int
    content: XDraftContent
    written_by: MemberId | None = None  # None when the agent wrote it
    agent_run_id: UUID | None = None
    note: str = ""
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XDraftBrief:
    """What a person asks the agent to write about."""

    topic: str
    locale: Locale = Locale.EN
    points: tuple[str, ...] = ()
    links: tuple[str, ...] = ()
    as_thread: bool = False
    persona_id: UUID | None = None
    knowledge_collection_ids: tuple[UUID, ...] = ()


class XThreadStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    PARTIALLY_PUBLISHED = "partially_published"
    FAILED = "failed"


class XThreadItemStatus(StrEnum):
    PENDING = "pending"
    PUBLISHED = "published"
    FAILED = "failed"
    OUTCOME_UNKNOWN = "outcome_unknown"


class XMediaKind(StrEnum):
    PHOTO = "photo"
    ANIMATED_GIF = "animated_gif"
    VIDEO = "video"


class XMediaUpload(StrEnum):
    PENDING = "pending"
    UPLOADING = "uploading"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"


class XDraftExtra(StrEnum):
    """Keys allowed in ``conv_draft_versions.extras`` for an X draft.

    A reply or a quote whose target is an interaction uses ``conv_drafts.in_reply_to_id``.
    These keys are only for a target that is not an interaction, and for the X fields
    a version keeps beside its text.
    """

    REPLY_TO_X_POST_ID = "reply_to_x_post_id"
    QUOTE_X_POST_ID = "quote_x_post_id"
    SENSITIVE = "sensitive"
    WEIGHTED_LENGTH = "weighted_length"
    MODERATION_RESULT_ID = "moderation_result_id"


@dataclass(frozen=True, slots=True)
class XThreadRecord:
    """``x_threads``: the order of an X thread the account publishes."""

    id: XThreadId
    workspace_id: WorkspaceId
    x_account_id: XAccountId
    status: XThreadStatus
    title: str | None = None
    first_x_post_id: str | None = None


@dataclass(frozen=True, slots=True)
class XThreadItemRecord:
    """``x_thread_items``: one position in an X thread. The wording is the draft."""

    id: XThreadItemId
    thread_id: XThreadId
    position: int
    status: XThreadItemStatus
    draft_id: DraftId | None = None
    x_post_id: str | None = None


@dataclass(frozen=True, slots=True)
class XMediaRecord:
    """``x_media``: X upload state for one file. The file itself is a media object."""

    id: XMediaId
    kind: XMediaKind
    upload_status: XMediaUpload = XMediaUpload.PENDING
    media_object_id: UUID | None = None
    x_account_id: XAccountId | None = None
    draft_version_id: UUID | None = None
    x_media_key: str | None = None
    x_media_id: str | None = None
    alt_text: str | None = None
    processing_state: str | None = None
    x_expires_at: datetime | None = None
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None


@dataclass(frozen=True, slots=True)
class XPollRecord:
    """``x_polls``: options, duration and the results X reports."""

    id: XPollId
    options: tuple[str, ...]
    duration_minutes: int
    draft_version_id: UUID | None = None
    x_post_id: str | None = None
    voting_status: str | None = None
    ends_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XChatStateRecord:
    """``x_chat_state``: whether one X Chat thread is encrypted."""

    id: UUID
    thread_id: ConversationId
    encrypted: bool


@dataclass(frozen=True, slots=True)
class XListRecord:
    """One X List."""

    id: XListId
    account_id: XAccountId
    x_list: XListRef
    spec: XListSpec
    owned: bool = True
    pinned: bool = False
    followed: bool = False


@dataclass(frozen=True, slots=True)
class XSpaceRecord:
    """A Space KazSocial watches or announced."""

    id: XSpaceId
    account_id: XAccountId
    info: XSpaceInfo
    announced_by: XPublicationId | None = None


@dataclass(frozen=True, slots=True)
class XCommunityRecord:
    """A Community an account belongs to or watches."""

    id: XCommunityId
    account_id: XAccountId
    info: XCommunityInfo
    member: bool = False


@dataclass(frozen=True, slots=True)
class XBookmarkRecord:
    """One bookmark the account saved."""

    id: XBookmarkId
    account_id: XAccountId
    post: XPostRef
    folder: XBookmarkFolderRef | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XLikeRecord:
    """A like the account gave."""

    id: XLikeId
    account_id: XAccountId
    post: XPostRef
    created_at: datetime | None = None
    effect_id: EffectId | None = None


@dataclass(frozen=True, slots=True)
class XMonitorSpec:
    kind: XMonitorKind
    query: str
    name: str = ""
    account_id: XAccountId | None = None  # whose API access runs it
    languages: frozenset[str] = frozenset()
    via_stream: bool = False
    interval: timedelta = timedelta(minutes=15)
    alert_on_spike: bool = False


@dataclass(frozen=True, slots=True)
class XMonitorRecord:
    """A search, keyword or account watched."""

    id: XMonitorId
    workspace_id: WorkspaceId
    spec: XMonitorSpec
    active: bool = True
    since: XPostRef | None = None
    last_run_at: datetime | None = None
    stream_rule_id: XStreamRuleId | None = None


@dataclass(frozen=True, slots=True)
class XMonitorMatchRecord:
    """A post a monitor found."""

    id: XMonitorMatchId
    monitor_id: XMonitorId
    post: XPostRef
    matched_at: datetime
    post_record_id: XPostRecordId | None = None
    rule_tag: str = ""


@dataclass(frozen=True, slots=True)
class XStreamRuleRecord:
    """A filtered-stream rule KazSocial owns."""

    id: XStreamRuleId
    app_id: XAppId
    rule: XStreamRule
    monitor_id: XMonitorId | None = None
    account_id: XAccountId | None = None


@dataclass(frozen=True, slots=True)
class XWebhookSubscriptionRecord:
    """A webhook and what it is subscribed to."""

    id: XWebhookSubscriptionId
    app_id: XAppId
    webhook: XWebhookRef
    url: str
    mode: XIntakeMode
    account_id: XAccountId | None = None
    activity_subscription: XActivitySubscriptionRef | None = None
    active: bool = True
    last_crc_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XActivityEventRecord:
    """An event received, kept until processed."""

    id: XActivityEventId
    account_id: XAccountId
    event: XWebhookEvent
    processed_at: datetime | None = None
    duplicate_of: XActivityEventId | None = None


@dataclass(frozen=True, slots=True)
class XUsageSnapshotRecord:
    """X's usage numbers at one moment."""

    id: XUsageSnapshotId
    app_id: XAppId
    taken_at: datetime
    usage: XUsage
    credits: XUsageCredits | None = None


@dataclass(frozen=True, slots=True)
class XComplianceJobRecord:
    """A batch compliance job and whether it was applied."""

    id: XComplianceJobId
    app_id: XAppId
    job: XComplianceJobInfo
    ids_submitted: int = 0
    results_found: int = 0
    applied_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XPostMetricsRecord:
    """A post's numbers at one moment."""

    id: XPostMetricsId
    account_id: XAccountId
    post: XPostRef
    taken_at: datetime
    kind: XMetricsKind
    metrics: Mapping[str, int] = field(default_factory=dict)
    publication_id: XPublicationId | None = None


@dataclass(frozen=True, slots=True)
class XUserMetricsRecord:
    """An account's numbers at one moment."""

    id: XUserMetricsId
    x_user: XUserRef
    taken_at: datetime
    followers: int | None = None
    following: int | None = None
    posts: int | None = None
    listed: int | None = None
    likes: int | None = None
    account_id: XAccountId | None = None


@dataclass(frozen=True, slots=True)
class XTrendsSnapshotRecord:
    """Trends at one moment."""

    id: XTrendsSnapshotId
    taken_at: datetime
    scope: XTrendScope
    trends: tuple[XTrend, ...]
    woeid: XWoeid | None = None
    account_id: XAccountId | None = None


@dataclass(frozen=True, slots=True)
class XCommunityNoteRecord:
    """A note on a post KazSocial cares about, or one it wrote."""

    id: XCommunityNoteId
    account_id: XAccountId
    note: XNoteInfo
    on_own_post: bool = False
    written_by_account: bool = False
    observed_at: datetime | None = None


# --------------------------------------------------------------------------
# Views the services return
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class XAccountHealth:
    account_id: XAccountId
    status: XAccountStatus
    token_expires_at: datetime | None = None
    last_successful_call_at: datetime | None = None
    intake_lag_seconds: float | None = None
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class XPlanView:
    """What the plan allows and how much of it is used, for one account."""

    account_id: XAccountId
    plan: XApiPlan
    capabilities: XCapabilityReport | None
    quota: XQuotaStatus | None
    usage: XUsage | None = None
    credits: XUsageCredits | None = None


@dataclass(frozen=True, slots=True)
class XPreparedPublication:
    """A publication that passed every check and holds a quota reservation."""

    publication_id: XPublicationId
    account_id: XAccountId
    request: XPostRequest
    length: XTextLength
    reservation: XQuotaReservation | None = None


@dataclass(frozen=True, slots=True)
class XPostPreview:
    """How a post will look, for an approval card."""

    text: str
    length: XTextLength
    media: tuple[XMediaRecord, ...] = ()
    link_cards: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class XConversation:
    """A mention's conversation, read from X. Every post in it is outside text."""

    root: XPostRef
    posts: tuple[XPost, ...]
    users: tuple[XUser, ...] = ()
    truncated: bool = False


@dataclass(frozen=True, slots=True)
class XShareOfVoice:
    """Inputs for share of voice: volumes per monitor over one period."""

    start: datetime
    end: datetime
    volumes: Mapping[XMonitorId, int] = field(default_factory=dict)


# ==========================================================================
# Ports
# ==========================================================================


class XApiPort(Port):
    """The official X API v2: every operation, and typed methods for every workflow.

    ``call`` reaches any of the operations in ``operations.json``; the typed
    methods are the ones KazSocial's workflows use. Writes take the effect
    journal's ``effect_id`` and return ``EffectResult``.
    """

    # -- generic ------------------------------------------------------------

    @abstractmethod
    async def call(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, body: Mapping[str, object] | None = None,
        *, auth: XAuthKind | None = None, effect_id: EffectId | None = None,
    ) -> XApiResponse:
        """Call one operation of the catalogue, checked against X's spec before it is sent."""

    @abstractmethod
    async def call_pages(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
        params: Mapping[str, object] | None = None, *, max_pages: int = 1,
        auth: XAuthKind | None = None,
    ) -> tuple[XApiResponse, ...]:
        """Call a paged read operation, following ``next_token`` up to *max_pages*."""

    @abstractmethod
    async def download(
        self, ctx: Context, account_id: XAccountId, operation_id: str, params: Mapping[str, object],
    ) -> bytes:
        """Download a binary answer (DM or chat media), bounded in size."""

    @abstractmethod
    async def developer_account(self, ctx: Context, account_id: XAccountId) -> XDeveloperAccount:
        """The developer account behind the account's app (getDeveloperAccount)."""

    @tenantless
    @abstractmethod
    async def openapi_spec(self) -> Mapping[str, object]:
        """X's live OpenAPI document (getOpenApiSpec), to refresh operations.json."""

    # -- posts --------------------------------------------------------------

    @abstractmethod
    async def create_post(
        self, ctx: Context, account_id: XAccountId, post: XPostRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        """Create a post: text, media, poll, reply, quote or community (createPosts)."""

    @abstractmethod
    async def reply_to_post(
        self, ctx: Context, account_id: XAccountId, in_reply_to: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Reply to *in_reply_to* (createPosts with ``reply``)."""

    @abstractmethod
    async def quote_post(
        self, ctx: Context, account_id: XAccountId, quoted: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Quote *quoted* (createPosts with ``quote_tweet_id``)."""

    @abstractmethod
    async def create_poll(
        self, ctx: Context, account_id: XAccountId, text: str, poll: XPollSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        """Post a poll (createPosts with ``poll``)."""

    @abstractmethod
    async def edit_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, post: XPostRequest,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Edit a post, inside X's edit window (createPosts with ``edit_options``)."""

    @abstractmethod
    async def delete_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a post (deletePosts). It cannot be undone."""

    @abstractmethod
    async def get_post(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, fields: XFieldSet | None = None,
    ) -> XPost | None:
        """One post, or None when X has no such post (getPostsById)."""

    @abstractmethod
    async def get_posts(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XPost, ...]:
        """Up to 100 posts by id (getPostsByIds)."""

    @abstractmethod
    async def get_poll(self, ctx: Context, account_id: XAccountId, post_ref: XPostRef) -> XPollInfo | None:
        """The poll of a post and its votes (getPostsById with the poll expansion)."""

    @abstractmethod
    async def hide_reply(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, hidden: bool, *, effect_id: EffectId,
    ) -> EffectResult:
        """Hide or unhide a reply under one of the account's posts (hidePostsReply)."""

    @abstractmethod
    async def repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Repost (repostPost)."""

    @abstractmethod
    async def undo_repost(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Undo a repost (unrepostPost)."""

    @abstractmethod
    async def like(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Like a post (likePost)."""

    @abstractmethod
    async def unlike(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Remove a like (unlikePost)."""

    @abstractmethod
    async def bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Bookmark a post (createUsersBookmark). OAuth 2.0 only."""

    @abstractmethod
    async def remove_bookmark(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Remove a bookmark (deleteUsersBookmark)."""

    @abstractmethod
    async def bookmarks(
        self, ctx: Context, account_id: XAccountId, *, folder: XBookmarkFolderRef | None = None,
        opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """The account's bookmarks, or one folder (getUsersBookmarks, getUsersBookmarksByFolderId)."""

    @abstractmethod
    async def bookmark_folders(self, ctx: Context, account_id: XAccountId) -> tuple[XBookmarkFolder, ...]:
        """Bookmark folders (getUsersBookmarkFolders)."""

    @abstractmethod
    async def create_bookmark_folder(
        self, ctx: Context, account_id: XAccountId, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        """Create a bookmark folder (createUsersBookmarkFolder)."""

    @abstractmethod
    async def liking_users(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Who liked a post (getPostsLikingUsers)."""

    @abstractmethod
    async def reposted_by(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Who reposted a post (getPostsRepostedBy)."""

    @abstractmethod
    async def quotes_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts quoting a post (getPostsQuotedPosts)."""

    @abstractmethod
    async def reposts_of(
        self, ctx: Context, account_id: XAccountId, post_ref: XPostRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Reposts of a post (getPostsReposts)."""

    @abstractmethod
    async def reposts_of_me(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Reposts of the account's own posts (getUsersRepostsOfMe)."""

    @abstractmethod
    async def user_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """A user's posts, newest first (getUsersPosts)."""

    @abstractmethod
    async def mentions(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts mentioning a user (getUsersMentions)."""

    @abstractmethod
    async def home_timeline(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """The account's home timeline (getUsersTimeline)."""

    @abstractmethod
    async def liked_posts(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts a user liked (getUsersLikedPosts)."""

    @abstractmethod
    async def search_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Search the last seven days (searchPostsRecent)."""

    @abstractmethod
    async def search_all(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Search the full archive, where the plan allows it (searchPostsAll)."""

    @abstractmethod
    async def count_recent(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.HOUR, opts: XReadOptions | None = None,
    ) -> XCounts:
        """Post volume for a query over seven days (getPostsCountsRecent)."""

    @abstractmethod
    async def count_all(
        self, ctx: Context, account_id: XAccountId, query: str, *,
        granularity: XCountGranularity = XCountGranularity.DAY, opts: XReadOptions | None = None,
    ) -> XCounts:
        """Post volume over the full archive (getPostsCountsAll)."""

    @abstractmethod
    async def post_analytics(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XPostRef], *,
        start: datetime, end: datetime, granularity: XCountGranularity = XCountGranularity.DAY,
    ) -> tuple[XPostAnalytics, ...]:
        """Analytics of the account's own posts (getPostsAnalytics)."""

    @abstractmethod
    async def native_drafts(self, ctx: Context, account_id: XAccountId) -> tuple[XNativeDraft, ...]:
        """Drafts kept by X itself (getPostDrafts)."""

    @abstractmethod
    async def create_native_draft(
        self, ctx: Context, account_id: XAccountId, text: str, *, effect_id: EffectId,
    ) -> EffectResult:
        """Save a draft on X (createPostDraft)."""

    @abstractmethod
    async def delete_native_draft(
        self, ctx: Context, account_id: XAccountId, draft: XNativeDraftRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a draft kept on X (deletePostDraft)."""

    @abstractmethod
    async def create_article_draft(
        self, ctx: Context, account_id: XAccountId, article: XArticleRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        """Create a long-form article draft (articleCreateDraft)."""

    @abstractmethod
    async def publish_article(
        self, ctx: Context, account_id: XAccountId, article: XArticleRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Publish an article draft (articlePublish)."""

    # -- media --------------------------------------------------------------

    @abstractmethod
    async def upload_media(
        self, ctx: Context, account_id: XAccountId, data: bytes, *, media_type: str,
        category: XMediaCategory,
    ) -> XUploadSession:
        """Upload a small file in one request (mediaUpload)."""

    @abstractmethod
    async def media_upload_init(
        self, ctx: Context, account_id: XAccountId, *, total_bytes: int, media_type: str,
        category: XMediaCategory, additional_owners: Sequence[XUserRef] = (),
    ) -> XUploadSession:
        """Start a chunked upload (initializeMediaUpload: INIT)."""

    @abstractmethod
    async def media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        """Send one chunk (appendMediaUpload: APPEND)."""

    @abstractmethod
    async def media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        """Finish a chunked upload (finalizeMediaUpload: FINALIZE)."""

    @abstractmethod
    async def media_upload_status(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        """Processing state of an upload (getMediaUploadStatus: STATUS)."""

    @abstractmethod
    async def set_alt_text(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, alt_text: str,
    ) -> None:
        """Set a picture's description for people using screen readers (createMediaMetadata)."""

    @abstractmethod
    async def set_media_metadata(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, metadata: XMediaMetadata,
    ) -> None:
        """Set alt text and content warnings together (createMediaMetadata)."""

    @abstractmethod
    async def add_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, subtitles: XMediaRef,
        language: str, display_name: str = "",
    ) -> None:
        """Attach a subtitles file to a video (createMediaSubtitles)."""

    @abstractmethod
    async def remove_subtitles(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, language: str,
    ) -> None:
        """Remove a video's subtitles (deleteMediaSubtitles)."""

    @abstractmethod
    async def get_media(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey],
    ) -> tuple[XMediaInfo, ...]:
        """Media by key (getMediaByMediaKeys)."""

    @abstractmethod
    async def media_analytics(
        self, ctx: Context, account_id: XAccountId, keys: Sequence[XMediaKey], *,
        start: datetime, end: datetime,
    ) -> tuple[Mapping[str, object], ...]:
        """Video and picture analytics (getMediaAnalytics)."""

    @abstractmethod
    async def add_to_media_library(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, name: str, *, effect_id: EffectId,
    ) -> EffectResult:
        """Keep media in the account's media library (addMediaToLibrary)."""

    @abstractmethod
    async def remove_from_media_library(
        self, ctx: Context, account_id: XAccountId, key: XMediaKey, *, effect_id: EffectId,
    ) -> EffectResult:
        """Remove an item from the media library (removeMediaFromLibrary)."""

    @abstractmethod
    async def chat_media_upload_init(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        total_bytes: int, media_type: str,
    ) -> XUploadSession:
        """Start an X Chat media upload (chatMediaUploadInitialize)."""

    @abstractmethod
    async def chat_media_upload_append(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, segment_index: int, chunk: bytes,
    ) -> None:
        """Send one X Chat media chunk (chatMediaUploadAppend)."""

    @abstractmethod
    async def chat_media_upload_finalize(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef,
    ) -> XUploadSession:
        """Finish an X Chat media upload (chatMediaUploadFinalize)."""

    @abstractmethod
    async def chat_media_download(
        self, ctx: Context, account_id: XAccountId, media: XMediaRef, media_hash_key: str,
    ) -> bytes:
        """Download X Chat media (chatMediaDownload)."""

    @abstractmethod
    async def dm_media_download(
        self, ctx: Context, account_id: XAccountId, dm_event: XDmEventRef, media: XMediaRef,
        resource: str,
    ) -> bytes:
        """Download a DM's media (dmConversationsMediaDownload)."""

    # -- users and relationships --------------------------------------------

    @abstractmethod
    async def me(self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None) -> XUser:
        """The connected account itself (getUsersMe); also proves the token works."""

    @abstractmethod
    async def get_user(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        """One user by id (getUsersById)."""

    @abstractmethod
    async def get_users(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XUserRef],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        """Up to 100 users by id (getUsersByIds)."""

    @abstractmethod
    async def get_user_by_username(
        self, ctx: Context, account_id: XAccountId, username: str, *, fields: XFieldSet | None = None,
    ) -> XUser | None:
        """One user by handle (getUsersByUsername)."""

    @abstractmethod
    async def get_users_by_usernames(
        self, ctx: Context, account_id: XAccountId, usernames: Sequence[str],
        *, fields: XFieldSet | None = None,
    ) -> tuple[XUser, ...]:
        """Up to 100 users by handle (getUsersByUsernames)."""

    @abstractmethod
    async def search_users(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Search users (searchUsers)."""

    @abstractmethod
    async def followers(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """A user's followers (getUsersFollowers)."""

    @abstractmethod
    async def following(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Who a user follows (getUsersFollowing)."""

    @abstractmethod
    async def follow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Follow a user (followUser)."""

    @abstractmethod
    async def unfollow(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Unfollow a user (unfollowUser)."""

    @abstractmethod
    async def muted(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Users the account mutes (getUsersMuting)."""

    @abstractmethod
    async def mute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Mute a user (muteUser)."""

    @abstractmethod
    async def unmute(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Unmute a user (unmuteUser)."""

    @abstractmethod
    async def blocked(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Users the account blocks (getUsersBlocking)."""

    @abstractmethod
    async def block(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Block a user (usersIdBlock)."""

    @abstractmethod
    async def unblock(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Unblock a user (usersIdUnblock)."""

    @abstractmethod
    async def block_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Stop a user sending DMs to the account (blockUsersDms)."""

    @abstractmethod
    async def unblock_dms(
        self, ctx: Context, account_id: XAccountId, target: XUserRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Allow a user's DMs again (unblockUsersDms)."""

    @abstractmethod
    async def affiliates(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Accounts affiliated with an organisation's account (getUsersAffiliates)."""

    # -- lists --------------------------------------------------------------

    @abstractmethod
    async def create_list(
        self, ctx: Context, account_id: XAccountId, spec: XListSpec, *, effect_id: EffectId,
    ) -> EffectResult:
        """Create a list (createLists)."""

    @abstractmethod
    async def update_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, spec: XListSpec,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Rename or re-describe a list (updateLists)."""

    @abstractmethod
    async def delete_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a list (deleteLists)."""

    @abstractmethod
    async def get_list(self, ctx: Context, account_id: XAccountId, list_ref: XListRef) -> XListInfo | None:
        """One list (getListsById)."""

    @abstractmethod
    async def list_members(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """A list's members (getListsMembers)."""

    @abstractmethod
    async def add_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Add a member (addListsMember)."""

    @abstractmethod
    async def remove_list_member(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, user: XUserRef,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Remove a member (removeListsMemberByUserId)."""

    @abstractmethod
    async def list_followers(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """A list's followers (getListsFollowers)."""

    @abstractmethod
    async def list_posts(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts from a list's members (getListsPosts)."""

    @abstractmethod
    async def owned_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        """Lists a user owns (getUsersOwnedLists)."""

    @abstractmethod
    async def followed_lists(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        """Lists a user follows (getUsersFollowedLists)."""

    @abstractmethod
    async def list_memberships(
        self, ctx: Context, account_id: XAccountId, user: XUserRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XListInfo]:
        """Lists a user is a member of (getUsersListMemberships)."""

    @abstractmethod
    async def pinned_lists(self, ctx: Context, account_id: XAccountId) -> tuple[XListInfo, ...]:
        """Lists the account pinned (getUsersPinnedLists)."""

    @abstractmethod
    async def follow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Follow a list (followList)."""

    @abstractmethod
    async def unfollow_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Unfollow a list (unfollowList)."""

    @abstractmethod
    async def pin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Pin a list (pinList)."""

    @abstractmethod
    async def unpin_list(
        self, ctx: Context, account_id: XAccountId, list_ref: XListRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Unpin a list (unpinList)."""

    # -- direct messages ----------------------------------------------------

    @abstractmethod
    async def dm_events(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        """Recent DM events of every conversation (getDirectMessagesEvents)."""

    @abstractmethod
    async def dm_events_with(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        """DM events with one person (getDirectMessagesEventsByParticipantId)."""

    @abstractmethod
    async def dm_conversation_events(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XDmEvent]:
        """DM events of one conversation (getDirectMessagesEventsByConversationId)."""

    @abstractmethod
    async def dm_event(self, ctx: Context, account_id: XAccountId, event: XDmEventRef) -> XDmEvent | None:
        """One DM event (getDirectMessagesEventsById)."""

    @abstractmethod
    async def send_dm(
        self, ctx: Context, account_id: XAccountId, participant: XUserRef, message: XDmMessage,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Send a DM to one person (createDirectMessagesByParticipantId)."""

    @abstractmethod
    async def send_dm_to_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XDmConversationRef,
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        """Send a DM into a conversation (createDirectMessagesByConversationId)."""

    @abstractmethod
    async def create_dm_group(
        self, ctx: Context, account_id: XAccountId, participants: Sequence[XUserRef],
        message: XDmMessage, *, effect_id: EffectId,
    ) -> EffectResult:
        """Start a group DM (createDirectMessagesConversation)."""

    @abstractmethod
    async def delete_dm(
        self, ctx: Context, account_id: XAccountId, event: XDmEventRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a DM the account sent (deleteDirectMessagesEvents)."""

    # -- X Chat -------------------------------------------------------------

    @abstractmethod
    async def chat_conversations(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        """X Chat conversations (getChatConversations)."""

    @abstractmethod
    async def chat_conversation(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> XChatConversationInfo | None:
        """One X Chat conversation (getChatConversation)."""

    @abstractmethod
    async def chat_events(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, *,
        opts: XReadOptions | None = None,
    ) -> XPage[XChatEvent]:
        """Events of an X Chat conversation, still encrypted (getChatConversationEvents)."""

    @abstractmethod
    async def send_chat_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        encrypted: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        """Send an encrypted X Chat message (sendChatMessage)."""

    @abstractmethod
    async def delete_chat_messages(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        messages: Sequence[XChatMessageRef], *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete X Chat messages (deleteChatMessages)."""

    @abstractmethod
    async def create_chat_group(
        self, ctx: Context, account_id: XAccountId, members: Sequence[XUserRef], title: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Create an X Chat group (initializeChatGroup, createChatConversation)."""

    @abstractmethod
    async def add_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        """Add members to an X Chat group (addChatGroupMembers)."""

    @abstractmethod
    async def remove_chat_members(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        members: Sequence[XUserRef], *, effect_id: EffectId,
    ) -> EffectResult:
        """Remove members from an X Chat group (removeChatGroupMembers)."""

    @abstractmethod
    async def mark_chat_read(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        """Mark a conversation read (markChatConversationRead)."""

    @abstractmethod
    async def mark_chat_unread(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        """Mark a conversation unread (markChatConversationUnread)."""

    @abstractmethod
    async def send_typing_indicator(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        """Show that the account is writing (sendChatTypingIndicator)."""

    @abstractmethod
    async def mute_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, muted: bool,
    ) -> None:
        """Mute or unmute a conversation (muteChatConversation, unmuteChatConversation)."""

    @abstractmethod
    async def archive_chat(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef, archived: bool,
    ) -> None:
        """Archive or unarchive a conversation (archiveChatConversation, unarchiveChatConversation)."""

    @abstractmethod
    async def chat_message_requests(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XChatConversationInfo]:
        """Message requests from people the account does not follow (getChatMessageRequests)."""

    @abstractmethod
    async def accept_chat_message_request(
        self, ctx: Context, account_id: XAccountId, request: XChatRequestRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Accept a message request (acceptChatMessageRequest)."""

    @abstractmethod
    async def chat_settings(self, ctx: Context, account_id: XAccountId) -> Mapping[str, object]:
        """Who may message the account (getChatSettings)."""

    @abstractmethod
    async def update_chat_settings(
        self, ctx: Context, account_id: XAccountId, settings: Mapping[str, object], *, effect_id: EffectId,
    ) -> EffectResult:
        """Change who may message the account (updateChatSettings)."""

    @abstractmethod
    async def chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> Mapping[str, object]:
        """The conversation's encrypted keys (getChatConversationKeys)."""

    @abstractmethod
    async def add_chat_conversation_keys(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        keys: Mapping[str, object],
    ) -> None:
        """Publish a new conversation key version (addConversationKeys)."""

    @abstractmethod
    async def user_public_keys(
        self, ctx: Context, account_id: XAccountId, users: Sequence[XUserRef],
    ) -> Mapping[XUserRef, tuple[str, ...]]:
        """Users' public keys for X Chat (getUsersPublicKeys)."""

    @abstractmethod
    async def add_user_public_key(self, ctx: Context, account_id: XAccountId, public_key: str) -> None:
        """Register the account's public key for X Chat (addUserPublicKey)."""

    # -- Spaces and Communities ---------------------------------------------

    @abstractmethod
    async def get_space(self, ctx: Context, account_id: XAccountId, space: XSpaceRef) -> XSpaceInfo | None:
        """One Space (getSpacesById)."""

    @abstractmethod
    async def get_spaces(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XSpaceRef],
    ) -> tuple[XSpaceInfo, ...]:
        """Spaces by id (getSpacesByIds)."""

    @abstractmethod
    async def spaces_by_creators(
        self, ctx: Context, account_id: XAccountId, creators: Sequence[XUserRef],
    ) -> tuple[XSpaceInfo, ...]:
        """Live and scheduled Spaces of some hosts (getSpacesByCreatorIds)."""

    @abstractmethod
    async def search_spaces(
        self, ctx: Context, account_id: XAccountId, query: str, *, state: str = "all",
    ) -> tuple[XSpaceInfo, ...]:
        """Search Spaces by title (searchSpaces)."""

    @abstractmethod
    async def space_posts(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts shared in a Space (getSpacesPosts)."""

    @abstractmethod
    async def space_buyers(
        self, ctx: Context, account_id: XAccountId, space: XSpaceRef, *, opts: XReadOptions | None = None,
    ) -> XPage[XUser]:
        """Who bought tickets to a Space (getSpacesBuyers)."""

    @abstractmethod
    async def get_community(
        self, ctx: Context, account_id: XAccountId, community: XCommunityRef,
    ) -> XCommunityInfo | None:
        """One Community (getCommunitiesById)."""

    @abstractmethod
    async def search_communities(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XCommunityInfo]:
        """Search Communities (searchCommunities)."""

    # -- Community Notes ----------------------------------------------------

    @abstractmethod
    async def create_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        """Write a Community Note (createCommunityNotes)."""

    @abstractmethod
    async def evaluate_note(
        self, ctx: Context, account_id: XAccountId, post: XPostRef, text: str,
    ) -> Mapping[str, object]:
        """X's evaluation of a note before it is written (evaluateCommunityNotes)."""

    @abstractmethod
    async def notes_written(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XNoteInfo]:
        """Notes the account wrote (searchCommunityNotesWritten)."""

    @abstractmethod
    async def posts_eligible_for_notes(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XPost]:
        """Posts that may receive a note (searchEligiblePosts)."""

    @abstractmethod
    async def delete_note(
        self, ctx: Context, account_id: XAccountId, note: XNoteRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a note the account wrote (deleteCommunityNotes)."""

    # -- trends, news, usage ------------------------------------------------

    @abstractmethod
    async def trends(self, ctx: Context, account_id: XAccountId, woeid: XWoeid) -> tuple[XTrend, ...]:
        """Trends of a place (getTrendsByWoeid)."""

    @abstractmethod
    async def trend_locations(self, ctx: Context, account_id: XAccountId) -> tuple[XTrendLocation, ...]:
        """Places X has trends for (getTrendsLocations)."""

    @abstractmethod
    async def personalized_trends(self, ctx: Context, account_id: XAccountId) -> tuple[XTrend, ...]:
        """Trends chosen for the account (getTrendsPersonalizedTrends)."""

    @abstractmethod
    async def search_news(
        self, ctx: Context, account_id: XAccountId, query: str, *, opts: XReadOptions | None = None,
    ) -> XPage[XNewsStory]:
        """Search X's news stories (searchNews)."""

    @abstractmethod
    async def get_news(self, ctx: Context, account_id: XAccountId, story: XNewsRef) -> XNewsStory | None:
        """One news story (getNews)."""

    @abstractmethod
    async def usage(self, ctx: Context, account_id: XAccountId, *, days: int = 30) -> XUsage:
        """Posts read by the app this cycle, by X's count (getUsage)."""

    @abstractmethod
    async def usage_credits(self, ctx: Context, account_id: XAccountId) -> XUsageCredits:
        """Pay-per-use credit balance (getUsageCredits)."""

    # -- live video ---------------------------------------------------------

    @abstractmethod
    async def broadcasts(
        self, ctx: Context, account_id: XAccountId, *, opts: XReadOptions | None = None,
    ) -> XPage[XBroadcastInfo]:
        """The account's broadcasts (listUserBroadcasts)."""

    @abstractmethod
    async def schedule_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRequest, *, effect_id: EffectId,
    ) -> EffectResult:
        """Schedule a live broadcast (createScheduledBroadcast)."""

    @abstractmethod
    async def go_live(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Start a scheduled broadcast (goLiveScheduledBroadcast)."""

    @abstractmethod
    async def end_broadcast(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """End a live broadcast (updateBroadcastState)."""

    @abstractmethod
    async def send_broadcast_chat(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, text: str,
        *, effect_id: EffectId,
    ) -> EffectResult:
        """Write in a live broadcast's chat (sendBroadcastChat)."""

    @abstractmethod
    async def mute_broadcast_chat_user(
        self, ctx: Context, account_id: XAccountId, broadcast: XBroadcastRef, user: XUserRef,
        *, duration: timedelta | None = None, effect_id: EffectId,
    ) -> EffectResult:
        """Mute or time out a viewer in a broadcast's chat (muteBroadcastChatUser)."""

    # -- bots ---------------------------------------------------------------

    @abstractmethod
    async def bots(self, ctx: Context, account_id: XAccountId) -> tuple[XBotInfo, ...]:
        """Bot accounts of the developer account (getBots)."""

    @abstractmethod
    async def create_bot(
        self, ctx: Context, account_id: XAccountId, handle: str, display_name: str, *,
        org_only: bool = False, effect_id: EffectId,
    ) -> XTokenGrant:
        """Create a bot account; its token goes straight to the vault (createBot)."""

    @abstractmethod
    async def rotate_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> XTokenGrant:
        """Rotate a bot's token into the vault (rotateBotToken)."""

    @abstractmethod
    async def revoke_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> None:
        """Revoke a bot's token (revokeBotToken)."""

    @abstractmethod
    async def delete_bot(
        self, ctx: Context, account_id: XAccountId, bot: XBotRef, *, effect_id: EffectId,
    ) -> EffectResult:
        """Delete a bot account (deleteBot)."""


class XAuthPort(Port):
    """Signing in with X and keeping tokens fresh. Tokens go to the vault, never further.

    OAuth 1.0a three-legged, OAuth 2.0 with PKCE (the only way to bookmarks,
    X Chat and a few more), and the app-only bearer token.
    """

    @tenantless
    @abstractmethod
    async def parse_callback(self, query: Mapping[str, str]) -> XAuthCallback:
        """Read X's redirect to the callback URL, before the organisation is known."""

    @tenantless
    @abstractmethod
    async def attempt_tenant(self, state: str) -> TenantId | None:
        """The organisation that started the authorization with *state*, if it is still valid."""

    @abstractmethod
    async def oauth1_request_token(
        self, ctx: Context, app_id: XAppId, callback_url: str,
    ) -> XAuthorizationStart:
        """OAuth 1.0a step one: a request token and the authorize URL."""

    @abstractmethod
    async def oauth1_access_token(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        """OAuth 1.0a step three: trade the verifier for the account's tokens."""

    @abstractmethod
    async def oauth1_sign(
        self, ctx: Context, account_id: XAccountId, method: str, url: str, params: Mapping[str, str],
    ) -> str:
        """An OAuth 1.0a ``Authorization`` header for one request (HMAC-SHA1)."""

    @abstractmethod
    async def oauth2_authorize(
        self, ctx: Context, app_id: XAppId, redirect_uri: str, scopes: frozenset[str],
    ) -> XAuthorizationStart:
        """OAuth 2.0 with PKCE: the authorize URL; the verifier is kept server-side."""

    @abstractmethod
    async def oauth2_exchange(self, ctx: Context, callback: XAuthCallback) -> XTokenGrant:
        """Trade the authorization code and verifier for tokens."""

    @abstractmethod
    async def oauth2_refresh(self, ctx: Context, account_id: XAccountId) -> XTokenGrant:
        """Refresh an OAuth 2.0 token before it runs out (needs ``offline.access``)."""

    @abstractmethod
    async def oauth2_revoke(self, ctx: Context, account_id: XAccountId) -> None:
        """Revoke the account's OAuth 2.0 tokens at X."""

    @abstractmethod
    async def app_bearer(self, ctx: Context, app_id: XAppId) -> XSecretRef:
        """The app-only bearer token (client credentials), kept in the vault."""

    @abstractmethod
    async def app_bearer_invalidate(self, ctx: Context, app_id: XAppId) -> None:
        """Invalidate the app's bearer token at X."""

    @abstractmethod
    async def authorization_header(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind, method: str, url: str,
        params: Mapping[str, str],
    ) -> str:
        """The one place a request's ``Authorization`` header is built."""

    @abstractmethod
    async def verify_credentials(self, ctx: Context, account_id: XAccountId) -> XUser:
        """Prove the stored tokens still act as the same X user."""


class XStreamPort(Port):
    """X's streams: the filtered stream and its rules, sampled streams, firehoses, activity."""

    @abstractmethod
    async def stream_rules(self, ctx: Context, account_id: XAccountId) -> tuple[XStreamRule, ...]:
        """The app's filtered-stream rules (getRules)."""

    @abstractmethod
    async def add_stream_rules(
        self, ctx: Context, account_id: XAccountId, rules: Sequence[XStreamRule], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        """Add rules, or check them with *dry_run* (updateRules)."""

    @abstractmethod
    async def delete_stream_rules(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XStreamRuleRef], *, dry_run: bool = False,
    ) -> XStreamRuleChange:
        """Delete rules (updateRules)."""

    @abstractmethod
    async def stream_rule_counts(self, ctx: Context, account_id: XAccountId) -> Mapping[str, int]:
        """How many rules the app has and may have (getRuleCounts)."""

    @abstractmethod
    async def connect_filtered(
        self, ctx: Context, account_id: XAccountId, *, fields: XFieldSet | None = None,
        backfill_minutes: int = 0, partition: int | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        """Open the filtered stream (streamPosts); iterating reads it, stopping closes it."""

    @abstractmethod
    async def connect_sample(
        self, ctx: Context, account_id: XAccountId, *, ten_percent: bool = False,
        fields: XFieldSet | None = None,
    ) -> AsyncIterator[XStreamEvent]:
        """Open the 1% or 10% sample stream (streamPostsSample, streamPostsSample10)."""

    @abstractmethod
    async def connect_firehose(
        self, ctx: Context, account_id: XAccountId, *, language: str | None = None,
        partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        """Open the full firehose, or one language's (streamPostsFirehose, ...En/Ja/Ko/Pt)."""

    @abstractmethod
    async def connect_likes(
        self, ctx: Context, account_id: XAccountId, *, firehose: bool = False, partition: int = 1,
    ) -> AsyncIterator[XStreamEvent]:
        """Open a likes stream (streamLikesSample10, streamLikesFirehose)."""

    @abstractmethod
    async def connect_activity(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XStreamEvent]:
        """Open the X Activity stream for the app's subscriptions (activityStream)."""

    @abstractmethod
    async def stream_connections(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XStreamConnection, ...]:
        """The app's open and recent stream connections (getConnectionHistory)."""

    @abstractmethod
    async def terminate_connections(
        self, ctx: Context, account_id: XAccountId, *, refs: Sequence[XStreamConnectionRef] = (),
        endpoint: str | None = None,
    ) -> int:
        """Close connections: some, those of one endpoint, or all when neither is given."""

    @abstractmethod
    async def stream_webhook_links(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookRef, ...]:
        """Webhooks the filtered stream is delivered to (getWebhooksStreamLinks)."""

    @abstractmethod
    async def link_stream_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        """Deliver the filtered stream to a webhook (createWebhooksStreamLink)."""

    @abstractmethod
    async def unlink_stream_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> None:
        """Stop delivering to a webhook (deleteWebhooksStreamLink)."""


class XWebhookPort(Port):
    """Webhooks: registration, CRC, Account Activity and X Activity subscriptions.

    X calls the webhook before KazSocial knows the organisation, so receiving is
    tenantless: answer the CRC, check the signature, parse the events. The
    events are then routed to the account's organisation by its X user id.
    """

    @tenantless
    @abstractmethod
    async def answer_crc(self, app_id: XAppId, crc_token: str) -> str:
        """The ``sha256=`` response token for X's challenge, signed with the app's secret."""

    @tenantless
    @abstractmethod
    async def verify_signature(self, app_id: XAppId, headers: Mapping[str, str], body: bytes) -> bool:
        """Whether ``x-twitter-webhooks-signature`` matches the body."""

    @tenantless
    @abstractmethod
    async def parse_events(
        self, app_id: XAppId, headers: Mapping[str, str], body: bytes,
    ) -> tuple[XWebhookEvent, ...]:
        """The events in one delivery, each with the X user it is for."""

    @abstractmethod
    async def register_webhook(self, ctx: Context, account_id: XAccountId, url: str) -> XWebhookInfo:
        """Register the app's webhook URL (createWebhooks)."""

    @abstractmethod
    async def webhooks(self, ctx: Context, account_id: XAccountId) -> tuple[XWebhookInfo, ...]:
        """The app's webhooks (getWebhooks)."""

    @abstractmethod
    async def revalidate_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> bool:
        """Ask X to send a new CRC challenge (validateWebhooks)."""

    @abstractmethod
    async def delete_webhook(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        """Delete a webhook (deleteWebhooks)."""

    @abstractmethod
    async def replay_webhook(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, start: datetime, end: datetime,
    ) -> str:
        """Ask X to send missed events again, after downtime (createWebhookReplayJob)."""

    @abstractmethod
    async def subscribe_account(self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef) -> None:
        """Subscribe the account to Account Activity (createAccountActivitySubscription)."""

    @abstractmethod
    async def account_subscribed(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> bool:
        """Whether the account is subscribed (validateAccountActivitySubscription)."""

    @abstractmethod
    async def subscribed_accounts(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef,
    ) -> tuple[XUserRef, ...]:
        """X users subscribed to a webhook (getAccountActivitySubscriptions)."""

    @abstractmethod
    async def subscription_count(self, ctx: Context, account_id: XAccountId) -> int:
        """How many subscriptions the app uses (getAccountActivitySubscriptionCount)."""

    @abstractmethod
    async def unsubscribe_account(
        self, ctx: Context, account_id: XAccountId, webhook: XWebhookRef, user: XUserRef,
    ) -> None:
        """Remove a subscription (deleteAccountActivitySubscription)."""

    @abstractmethod
    async def activity_subscriptions(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XActivitySubscription, ...]:
        """X Activity subscriptions (getActivitySubscriptions)."""

    @abstractmethod
    async def create_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        """Subscribe to X Activity events (createActivitySubscription)."""

    @abstractmethod
    async def update_activity_subscription(
        self, ctx: Context, account_id: XAccountId, subscription: XActivitySubscription,
    ) -> XActivitySubscription:
        """Change an X Activity subscription (updateActivitySubscription)."""

    @abstractmethod
    async def delete_activity_subscriptions(
        self, ctx: Context, account_id: XAccountId, refs: Sequence[XActivitySubscriptionRef],
    ) -> None:
        """Delete X Activity subscriptions (deleteActivitySubscription, ...ByIds)."""


class XCompliancePort(Port):
    """X's compliance: batch jobs and streams that say which posts and users changed.

    What they report (deleted, protected, suspended) is applied to KazSocial's
    copies, and to memory through the forget path.
    """

    @abstractmethod
    async def create_compliance_job(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *, name: str = "",
        resumable: bool = False,
    ) -> XComplianceJobInfo:
        """Create a batch job (createComplianceJobs)."""

    @abstractmethod
    async def upload_compliance_ids(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo, ids: Sequence[str],
    ) -> None:
        """Upload the ids to check to the job's upload URL (uploadComplianceJobSubmission)."""

    @abstractmethod
    async def compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> XComplianceJobInfo:
        """One job's state (getComplianceJobsById)."""

    @abstractmethod
    async def compliance_jobs(
        self, ctx: Context, account_id: XAccountId, kind: XComplianceKind, *,
        status: XComplianceJobStatus | None = None,
    ) -> tuple[XComplianceJobInfo, ...]:
        """The app's jobs (getComplianceJobs)."""

    @abstractmethod
    async def cancel_compliance_job(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobRef,
    ) -> None:
        """Cancel a job (deleteComplianceJobsById)."""

    @abstractmethod
    async def compliance_results(
        self, ctx: Context, account_id: XAccountId, job: XComplianceJobInfo,
    ) -> tuple[XComplianceResult, ...]:
        """A finished job's results (downloadComplianceJobResults)."""

    @abstractmethod
    async def connect_posts_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        """Stream post deletions and changes (streamPostsCompliance)."""

    @abstractmethod
    async def connect_users_compliance(
        self, ctx: Context, account_id: XAccountId, *, partition: int = 1, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        """Stream user deletions, suspensions and protections (streamUsersCompliance)."""

    @abstractmethod
    async def connect_likes_compliance(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        """Stream likes compliance events (streamLikesCompliance)."""

    @abstractmethod
    async def connect_labels(
        self, ctx: Context, account_id: XAccountId, *, backfill_minutes: int = 0,
    ) -> AsyncIterator[XComplianceResult]:
        """Stream labels X applies to posts (streamLabelsCompliance)."""


class XQuotaPort(Port):
    """The post ledger: local quota counting and duplicate detection. It never talks to X.

    X counts every post it created, so a deleted post still counts here.
    Duplicate detection compares text folded by ``kazsocial.kernel.text.fold``.
    """

    @abstractmethod
    async def reserve(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, text: str, *, at: datetime,
    ) -> XQuotaReservation:
        """Hold one slot before sending; raises ``QuotaExceeded`` when none is left."""

    @abstractmethod
    async def confirm(
        self, ctx: Context, reservation_id: XQuotaEntryId, post: XPostRef,
        publication_id: XPublicationId | None = None,
    ) -> None:
        """X accepted the post: the slot is used."""

    @abstractmethod
    async def release(self, ctx: Context, reservation_id: XQuotaEntryId, reason: str) -> None:
        """Nothing was sent: give the slot back. Never after an unknown outcome."""

    @abstractmethod
    async def record_external(
        self, ctx: Context, account_id: XAccountId, kind: XPublicationKind, post: XPostRef, text: str,
        *, at: datetime,
    ) -> None:
        """Count a post found on X by reconciliation, which no reservation covered."""

    @abstractmethod
    async def mark_post_deleted(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> bool:
        """Note a deletion. The post still counts against the quota."""

    @abstractmethod
    async def count_since(
        self, ctx: Context, account_id: XAccountId, since: datetime,
        kinds: frozenset[XPublicationKind] = frozenset(),
    ) -> int:
        """Posts created since *since*, deleted ones included."""

    @abstractmethod
    async def find_duplicate(
        self, ctx: Context, account_id: XAccountId, text: str, window: timedelta,
    ) -> XDuplicateMatch | None:
        """An earlier post with the same folded text inside *window*."""

    @abstractmethod
    async def quota_status(self, ctx: Context, account_id: XAccountId) -> XQuotaStatus:
        """Used, limit and reset, for the plan page and before each post."""

    @abstractmethod
    async def set_quota_policy(self, ctx: Context, account_id: XAccountId, policy: XQuotaPolicy) -> None:
        """Change the account's local caps."""

    @abstractmethod
    async def quota_history(
        self, ctx: Context, account_id: XAccountId, page: PageRequest,
    ) -> PageOf[XQuotaEntry]:
        """Ledger lines, newest first."""

    @abstractmethod
    async def record_read(
        self, ctx: Context, account_id: XAccountId, operation_id: str, units: int,
    ) -> None:
        """Count posts read, for plans that bill or cap reads."""

    @abstractmethod
    async def reads_since(self, ctx: Context, account_id: XAccountId, since: datetime) -> int:
        """Posts read since *since*, by KazSocial's own count."""


class XRateLimitPort(Port):
    """X's rate limits, from its ``x-rate-limit-*`` headers, with backoff per endpoint."""

    @abstractmethod
    async def before_call(self, ctx: Context, key: XRateLimitKey) -> XBackoff:
        """How long to wait before calling; refuse when the wait exceeds the policy."""

    @abstractmethod
    async def observe(
        self, ctx: Context, key: XRateLimitKey, status: int, headers: Mapping[str, str],
    ) -> XRateLimitState:
        """Record what X's answer said about the limit."""

    @abstractmethod
    async def rate_limit_state(self, ctx: Context, key: XRateLimitKey) -> XRateLimitState | None:
        """The last known state of one limit."""

    @abstractmethod
    async def backoff(self, ctx: Context, key: XRateLimitKey, *, status: int, attempt: int) -> XBackoff:
        """The wait after a 429 or 5xx, with jitter, honouring X's reset time."""

    @abstractmethod
    async def rate_limit_states(
        self, ctx: Context, account_id: XAccountId,
    ) -> tuple[XRateLimitState, ...]:
        """Every known limit of an account, for the plan page."""

    @abstractmethod
    async def set_rate_limit_policy(self, ctx: Context, app_id: XAppId, policy: XRateLimitPolicy) -> None:
        """Change how long KazSocial is willing to wait, and the headroom it keeps."""


class XCapabilityPort(Port):
    """What an account's API plan allows, measured by cheap probes, not guessed."""

    @abstractmethod
    async def probe(self, ctx: Context, account_id: XAccountId) -> XCapabilityReport:
        """Probe every capability with the cheapest call that proves it."""

    @abstractmethod
    async def probe_operation(
        self, ctx: Context, account_id: XAccountId, operation_id: str,
    ) -> XCapabilityState:
        """Probe one operation."""

    @abstractmethod
    async def capability_report(
        self, ctx: Context, account_id: XAccountId,
    ) -> XCapabilityReport | None:
        """The last probe's report, without calling X."""

    @abstractmethod
    async def allows(
        self, ctx: Context, account_id: XAccountId, capability: XCapability,
    ) -> XCapabilityState:
        """Whether the account may use *capability*, from the last report."""

    @abstractmethod
    async def declare_plan(self, ctx: Context, app_id: XAppId, plan: XApiPlan) -> None:
        """Record the plan the organisation says its app has."""

    @abstractmethod
    async def api_plan(self, ctx: Context, app_id: XAppId) -> XApiPlan:
        """The app's plan, declared or found."""

    @abstractmethod
    async def max_post_length(self, ctx: Context, account_id: XAccountId) -> int:
        """280, or more once long posts are verified for the account."""


class XChatCryptoPort(Port):
    """End-to-end encryption for X Chat: keys stay in the vault, plain text stays local."""

    @abstractmethod
    async def ensure_identity_key(self, ctx: Context, account_id: XAccountId) -> str:
        """The account's public key, creating the key pair (private half in the vault)."""

    @abstractmethod
    async def encrypt_message(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
        message: XChatMessage,
    ) -> Mapping[str, object]:
        """Encrypt a message for every member of the conversation."""

    @abstractmethod
    async def decrypt_event(
        self, ctx: Context, account_id: XAccountId, event: XChatEvent,
    ) -> XChatEvent:
        """The event with its ``text`` filled in."""

    @abstractmethod
    async def rotate_conversation_key(
        self, ctx: Context, account_id: XAccountId, conversation: XChatConversationRef,
    ) -> None:
        """Make and publish a new conversation key version (after a member leaves)."""


@dataclass(frozen=True, slots=True)
class XAppRow:
    """``x_apps``: one organisation X developer app."""

    id: UUID
    name: str
    environment: str
    api_plan: str
    status: str


@dataclass(frozen=True, slots=True)
class XTokenRow:
    """``x_tokens``: a vault reference for one X token."""

    id: UUID
    x_account_id: UUID
    kind: str
    secret_ref_id: UUID


@dataclass(frozen=True, slots=True)
class XAuthAttemptRow:
    """``x_auth_attempts``: one short-lived X sign-in."""

    id: UUID
    x_app_id: UUID
    kind: str
    state_hash: bytes
    redirect_uri: str
    status: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class XMonitorRow:
    """``x_monitors``: a search, keyword or account watch."""

    id: UUID
    workspace_id: UUID
    kind: str
    fetch_via: str
    name: str
    query: str
    active: bool
    person_id: UUID | None = None
    consent_record_id: UUID | None = None
    confirmed_by: UUID | None = None
    confirmed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XStreamRuleRow:
    """``x_stream_rules``: one filtered-stream rule registered with X."""

    id: UUID
    x_app_id: UUID
    value: str
    status: str
    monitor_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class XWebhookSubscriptionRow:
    """``x_webhook_subscriptions``: one webhook X assigned."""

    id: UUID
    x_app_id: UUID
    url: str
    status: str


@dataclass(frozen=True, slots=True)
class XQuotaLedgerRow:
    """``x_quota_ledger``: one window of X quota use."""

    id: UUID
    endpoint: str
    kind: str
    window_start: datetime
    window_end: datetime
    used: int


@dataclass(frozen=True, slots=True)
class XQuotaEntryRow:
    """``x_quota_entries``: one reserved or counted post."""

    id: UUID
    x_account_id: UUID
    kind: str
    text_hash: str
    state: str
    created_at: datetime
    reserved_at: datetime | None = None
    expires_at: datetime | None = None
    confirmed_at: datetime | None = None
    released_at: datetime | None = None
    post: str | None = None
    publication_id: UUID | None = None
    deleted_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class XQuotaReadRow:
    """``x_quota_reads``: posts read, for a plan that bills reads."""

    id: UUID
    x_account_id: UUID
    operation_id: str
    units: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class XQuotaPolicyRow:
    """``x_quota_policies``: an account's local quota caps."""

    id: UUID
    x_account_id: UUID
    near_limit_ratio: float
    created_at: datetime
    posts_per_24h: int | None = None
    posts_per_month: int | None = None
    reads_per_month: int | None = None


@dataclass(frozen=True, slots=True)
class XUsageSnapshotRow:
    """``x_usage_snapshots``: the project's X API use at one time."""

    id: UUID
    x_app_id: UUID
    taken_at: datetime


@dataclass(frozen=True, slots=True)
class XComplianceJobRow:
    """``x_compliance_jobs``: one X compliance job."""

    id: UUID
    x_app_id: UUID
    job_id: str
    kind: str
    status: str


@dataclass(frozen=True, slots=True)
class XListRow:
    """``x_lists``: an X List the account owns. Members are not stored."""

    id: UUID
    x_account_id: UUID
    x_list_id: str
    name: str
    private: bool


@dataclass(frozen=True, slots=True)
class XSpaceRow:
    """``x_spaces``: an X Space. Hosts are not stored."""

    id: UUID
    x_space_id: str
    state: str | None = None
    x_account_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class XCommunityRow:
    """``x_communities``: an X Community the account joined."""

    id: UUID
    x_community_id: str
    joined: bool
    name: str | None = None


@dataclass(frozen=True, slots=True)
class XBookmarkRow:
    """``x_bookmarks``: a post the connected account bookmarked."""

    id: UUID
    x_account_id: UUID
    x_post_id: str


@dataclass(frozen=True, slots=True)
class XLikeRow:
    """``x_likes``: a like the connected account gave."""

    id: UUID
    x_account_id: UUID
    x_post_id: str


@dataclass(frozen=True, slots=True)
class XAccountActivityEventRow:
    """``x_account_activity_events``: one raw activity delivery."""

    id: UUID
    x_account_id: UUID
    event_type: str
    dedupe_key: str


@dataclass(frozen=True, slots=True)
class XPostMetricsRow:
    """``x_post_metrics``: counts X reports for one post."""

    id: UUID
    x_post_id: str
    taken_at: datetime
    metric_scope: str


@dataclass(frozen=True, slots=True)
class XUserMetricsRow:
    """``x_user_metrics``: counts of the connected account only."""

    id: UUID
    x_user_id: str
    taken_at: datetime
    x_account_id: UUID | None = None
    followers: int | None = None


@dataclass(frozen=True, slots=True)
class XTrendsSnapshotRow:
    """``x_trends_snapshots``: trends for one place at one time."""

    id: UUID
    taken_at: datetime
    trends: str


@dataclass(frozen=True, slots=True)
class XCommunityNoteRow:
    """``x_community_notes``: one Community Note on a post."""

    id: UUID
    x_post_id: str
    note_id: str


@dataclass(frozen=True, slots=True)
class XMonitorMatchRow:
    """``x_monitor_matches``: one post a monitor stored."""

    id: UUID
    monitor_id: UUID
    x_post_id: str
    post_id: UUID | None = None


class XAccountRecordsPort(Port):
    """The X developer apps, accounts and token references KazSocial keeps."""

    @tenantless
    @abstractmethod
    async def route_x_user(self, x_user: XUserRef) -> tuple[TenantId, XAccountId] | None:
        """The organisation and account a webhook event for *x_user* belongs to."""

    @tenantless
    @abstractmethod
    async def auth_attempt_by_state(self, state_hash: bytes) -> tuple[TenantId, XAuthAttemptRecord] | None:
        """The sign-in attempt behind X's callback, and its organisation, while it is pending."""

    @abstractmethod
    async def save_auth_attempt(self, ctx: Context, attempt: XAuthAttemptRecord) -> None:
        """Insert or update a sign-in attempt (``x_auth_attempts``)."""

    @abstractmethod
    async def finish_auth_attempt(
        self, ctx: Context, attempt_id: XAuthAttemptId, status: XAuthAttemptStatus, *,
        account_id: XAccountId | None = None, error_code: str = "",
    ) -> None:
        """Close an attempt: completed with its account, failed with a code, or expired."""

    @abstractmethod
    async def expire_auth_attempts(self, ctx: Context, before: datetime) -> int:
        """Mark pending attempts older than *before* expired, erasing their vault entries."""

    @abstractmethod
    async def save_app(self, ctx: Context, app: XAppRecord) -> None:
        """Insert or update a developer app (``x_apps``)."""

    @abstractmethod
    async def get_app(self, ctx: Context, app_id: XAppId) -> XAppRecord | None:
        """One developer app."""

    @abstractmethod
    async def list_apps(self, ctx: Context) -> tuple[XAppRecord, ...]:
        """The organisation's apps, and the shared app when it may use it."""

    @abstractmethod
    async def delete_app(self, ctx: Context, app_id: XAppId) -> None:
        """Remove an app with no account left on it."""

    @abstractmethod
    async def save_account(self, ctx: Context, account: XAccountRecord) -> None:
        """Insert or update ``x_account_details``. The shared account is ``conv_accounts``."""

    @abstractmethod
    async def get_account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord | None:
        """One account."""

    @abstractmethod
    async def account_by_x_user(self, ctx: Context, x_user: XUserRef) -> XAccountRecord | None:
        """The connected account for an X user id, in this organisation."""

    @abstractmethod
    async def list_accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
        statuses: frozenset[XAccountStatus] = frozenset(),
    ) -> tuple[XAccountRecord, ...]:
        """Accounts of a workspace, or of the whole organisation."""

    @abstractmethod
    async def set_account_status(
        self, ctx: Context, account_id: XAccountId, status: XAccountStatus, detail: str = "",
    ) -> None:
        """Write ``conv_accounts.status`` and ``x_status`` in one transaction.

        ``token_failed`` goes with ``needs_reauth``. ``suspended`` and ``locked``
        go with ``restricted``. The governor reads only ``conv_accounts.status``.
        """

    @abstractmethod
    async def delete_account(self, ctx: Context, account_id: XAccountId) -> None:
        """Remove a disconnected account and its token references."""

    @abstractmethod
    async def save_token(self, ctx: Context, token: XTokenRecord) -> None:
        """Insert or update a token reference (``x_tokens``)."""

    @abstractmethod
    async def current_token(
        self, ctx: Context, account_id: XAccountId, kind: XAuthKind,
    ) -> XTokenRecord | None:
        """The account's live token reference of *kind*."""

    @abstractmethod
    async def tokens_expiring(self, ctx: Context, before: datetime) -> tuple[XTokenRecord, ...]:
        """Tokens that run out before *before*, to refresh or to alert on."""

    @abstractmethod
    async def revoke_tokens(self, ctx: Context, account_id: XAccountId) -> int:
        """Mark every token of the account revoked; the vault entries are erased too."""


class XContentRecordsPort(Port):
    """The posts, drafts, publications, conversations and observations KazSocial keeps."""

    # -- posts seen and publications ----------------------------------------

    @abstractmethod
    async def save_post(self, ctx: Context, post: XPostRecord) -> None:
        """Store a quoted post or a thread post that is not an interaction (``x_posts``).

        This is the only writer of ``x_posts``. It refuses a post that is already
        an interaction for the same account. It does not query by author.
        """

    @abstractmethod
    async def post_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> XPostRecord | None:
        """A post seen earlier."""

    # -- threads ------------------------------------------------------------

    @abstractmethod
    async def save_thread(self, ctx: Context, thread: XThreadRecord) -> None:
        """Insert or update a thread (``x_threads``)."""

    @abstractmethod
    async def thread(self, ctx: Context, thread_id: XThreadId) -> XThreadRecord | None:
        """One thread."""

    @abstractmethod
    async def save_thread_item(self, ctx: Context, item: XThreadItemRecord) -> None:
        """Insert or update a thread item (``x_thread_items``)."""

    @abstractmethod
    async def thread_items(self, ctx: Context, thread_id: XThreadId) -> tuple[XThreadItemRecord, ...]:
        """A thread's items, in order."""

    # -- media and polls ----------------------------------------------------

    @abstractmethod
    async def save_media(self, ctx: Context, media: XMediaRecord) -> None:
        """Insert or update media (``x_media``)."""

    @abstractmethod
    async def media(self, ctx: Context, media_id: XMediaId) -> XMediaRecord | None:
        """One media record."""

    @abstractmethod
    async def save_poll(self, ctx: Context, poll: XPollRecord) -> None:
        """Insert or update a poll (``x_polls``)."""

    @abstractmethod
    async def poll(self, ctx: Context, poll_id: XPollId) -> XPollRecord | None:
        """One poll."""

    # -- X Chat encryption --------------------------------------------------

    @abstractmethod
    async def save_chat_state(self, ctx: Context, state: XChatStateRecord) -> None:
        """Insert or update whether one thread is encrypted (``x_chat_state``)."""

    @abstractmethod
    async def chat_state(
        self, ctx: Context, thread_id: ConversationId,
    ) -> XChatStateRecord | None:
        """The encryption flag of one thread."""

    # -- lists, Spaces, Communities, bookmarks, likes -----------------------

    @abstractmethod
    async def save_list(self, ctx: Context, record: XListRecord) -> None:
        """Insert or update a list (``x_lists``)."""

    @abstractmethod
    async def list_records(self, ctx: Context, account_id: XAccountId) -> tuple[XListRecord, ...]:
        """An account's lists."""

    @abstractmethod
    async def save_space(self, ctx: Context, space: XSpaceRecord) -> None:
        """Insert or update a Space (``x_spaces``)."""

    @abstractmethod
    async def space_records(self, ctx: Context, account_id: XAccountId) -> tuple[XSpaceRecord, ...]:
        """Spaces watched or announced by an account."""

    @abstractmethod
    async def save_community(self, ctx: Context, community: XCommunityRecord) -> None:
        """Insert or update a Community (``x_communities``)."""

    @abstractmethod
    async def community_records(self, ctx: Context, account_id: XAccountId) -> tuple[XCommunityRecord, ...]:
        """Communities of an account."""

    @abstractmethod
    async def save_bookmark(self, ctx: Context, bookmark: XBookmarkRecord) -> None:
        """Insert a bookmark (``x_bookmarks``)."""

    @abstractmethod
    async def delete_bookmark_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        """Remove a bookmark."""

    @abstractmethod
    async def save_like(self, ctx: Context, like: XLikeRecord) -> None:
        """Insert a like the account gave (``x_likes``)."""

    @abstractmethod
    async def delete_like_record(self, ctx: Context, account_id: XAccountId, post: XPostRef) -> None:
        """Remove a like."""

    # -- monitors and observations ------------------------------------------

    @abstractmethod
    async def save_monitor(self, ctx: Context, monitor: XMonitorRecord) -> None:
        """Insert or update a monitor (``x_monitors``)."""

    @abstractmethod
    async def monitor(self, ctx: Context, monitor_id: XMonitorId) -> XMonitorRecord | None:
        """One monitor."""

    @abstractmethod
    async def monitors(
        self, ctx: Context, workspace_id: WorkspaceId | None = None, *, active_only: bool = True,
    ) -> tuple[XMonitorRecord, ...]:
        """Monitors of a workspace, or of the organisation."""

    @abstractmethod
    async def delete_monitor(self, ctx: Context, monitor_id: XMonitorId) -> None:
        """Remove a monitor."""

    @abstractmethod
    async def save_monitor_match(self, ctx: Context, match: XMonitorMatchRecord) -> bool:
        """Keep a post a monitor found; False when it was already there."""

    @abstractmethod
    async def monitor_matches(
        self, ctx: Context, monitor_id: XMonitorId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XMonitorMatchRecord]:
        """Posts a monitor found, newest first."""

    @abstractmethod
    async def save_post_metrics(self, ctx: Context, metrics: XPostMetricsRecord) -> None:
        """Add a post metrics snapshot (``x_post_metrics``)."""

    @abstractmethod
    async def post_metrics(
        self, ctx: Context, account_id: XAccountId, post: XPostRef,
    ) -> tuple[XPostMetricsRecord, ...]:
        """A post's snapshots, oldest first."""

    @abstractmethod
    async def save_user_metrics(self, ctx: Context, metrics: XUserMetricsRecord) -> None:
        """Add a user metrics snapshot (``x_user_metrics``)."""

    @abstractmethod
    async def user_metrics(
        self, ctx: Context, x_user: XUserRef, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUserMetricsRecord]:
        """A user's snapshots, oldest first."""

    @abstractmethod
    async def save_trends_snapshot(self, ctx: Context, snapshot: XTrendsSnapshotRecord) -> None:
        """Add a trends snapshot (``x_trends_snapshots``)."""

    @abstractmethod
    async def trends_snapshots(
        self, ctx: Context, page: PageRequest, *, woeid: XWoeid | None = None, since: datetime | None = None,
    ) -> PageOf[XTrendsSnapshotRecord]:
        """Trends snapshots, newest first."""

    @abstractmethod
    async def save_community_note(self, ctx: Context, note: XCommunityNoteRecord) -> None:
        """Insert or update a Community Note (``x_community_notes``)."""

    @abstractmethod
    async def community_notes(
        self, ctx: Context, account_id: XAccountId, *, on_own_posts: bool | None = None,
    ) -> tuple[XCommunityNoteRecord, ...]:
        """Notes kept for an account."""

    # -- what X says is gone ------------------------------------------------

    @abstractmethod
    async def erase_post_everywhere(self, ctx: Context, post: XPostRef) -> int:
        """Erase a post deleted on X from every X table; the number of rows removed."""

    @abstractmethod
    async def erase_x_user_everywhere(self, ctx: Context, x_user: XUserRef) -> int:
        """Erase a deleted X user's posts, messages and snapshots from every X table."""


class XIntegrationRecordsPort(Port):
    """Stream rules, webhook subscriptions, received events, usage and compliance jobs."""

    @abstractmethod
    async def save_stream_rule(self, ctx: Context, rule: XStreamRuleRecord) -> None:
        """Insert or update a stream rule (``x_stream_rules``)."""

    @abstractmethod
    async def stream_rule_records(self, ctx: Context, app_id: XAppId) -> tuple[XStreamRuleRecord, ...]:
        """The organisation's rules on an app."""

    @abstractmethod
    async def delete_stream_rule_record(self, ctx: Context, rule_id: XStreamRuleId) -> None:
        """Remove a stream rule."""

    @abstractmethod
    async def save_webhook_subscription(
        self, ctx: Context, subscription: XWebhookSubscriptionRecord,
    ) -> None:
        """Insert or update a webhook subscription (``x_webhook_subscriptions``)."""

    @abstractmethod
    async def webhook_subscriptions(
        self, ctx: Context, app_id: XAppId | None = None,
    ) -> tuple[XWebhookSubscriptionRecord, ...]:
        """The organisation's webhook subscriptions."""

    @abstractmethod
    async def save_activity_event(self, ctx: Context, event: XActivityEventRecord) -> bool:
        """Keep a received event (``x_account_activity_events``); False for a repeat."""

    @abstractmethod
    async def unprocessed_activity_events(
        self, ctx: Context, *, limit: int = 100,
    ) -> tuple[XActivityEventRecord, ...]:
        """Events received but not yet processed, oldest first."""

    @abstractmethod
    async def mark_activity_event_processed(self, ctx: Context, event_id: XActivityEventId) -> None:
        """Mark an event processed."""

    @abstractmethod
    async def save_usage_snapshot(self, ctx: Context, snapshot: XUsageSnapshotRecord) -> None:
        """Add a usage snapshot (``x_usage_snapshots``)."""

    @abstractmethod
    async def usage_snapshots(
        self, ctx: Context, app_id: XAppId, page: PageRequest, *, since: datetime | None = None,
    ) -> PageOf[XUsageSnapshotRecord]:
        """Usage snapshots, newest first."""

    @abstractmethod
    async def save_compliance_job(self, ctx: Context, job: XComplianceJobRecord) -> None:
        """Insert or update a compliance job (``x_compliance_jobs``)."""

    @abstractmethod
    async def compliance_job_records(
        self, ctx: Context, page: PageRequest, *, unapplied_only: bool = False,
    ) -> PageOf[XComplianceJobRecord]:
        """Compliance jobs, newest first."""


class XSimulatorPort(Port):
    """Control of the fake X used in development and tests. Never wired in production."""

    @abstractmethod
    async def sim_seed_account(
        self, ctx: Context, username: str, *, plan: XApiPlan = XApiPlan.BASIC,
    ) -> XUser:
        """Create a fake X user that KazSocial can connect."""

    @abstractmethod
    async def sim_inject_mention(
        self, ctx: Context, account_id: XAccountId, author: str, text: str, *,
        in_reply_to: XPostRef | None = None,
    ) -> XPost:
        """Have *author* mention the account."""

    @abstractmethod
    async def sim_inject_post(self, ctx: Context, author: str, text: str) -> XPost:
        """Have someone post, for searches, monitors and streams."""

    @abstractmethod
    async def sim_inject_dm(self, ctx: Context, account_id: XAccountId, sender: str, text: str) -> XDmEvent:
        """Have *sender* send the account a DM."""

    @abstractmethod
    async def sim_inject_chat_message(
        self, ctx: Context, account_id: XAccountId, sender: str, text: str,
    ) -> XChatEvent:
        """Have *sender* send the account an X Chat message."""

    @abstractmethod
    async def sim_inject_activity(
        self, ctx: Context, account_id: XAccountId, kind: XActivityEventKind,
        payload: Mapping[str, object],
    ) -> XWebhookEvent:
        """Deliver an Account Activity event to the registered webhook."""

    @abstractmethod
    async def sim_delete_on_x(self, ctx: Context, post: XPostRef) -> None:
        """Delete a post as if its author did, so compliance reports it."""

    @abstractmethod
    async def sim_set_account_status(self, ctx: Context, x_user: XUserRef, status: XAccountStatus) -> None:
        """Suspend, lock or restore a fake user."""

    @abstractmethod
    async def sim_set_plan(self, ctx: Context, plan: XApiPlan) -> None:
        """Change what the fake developer app is allowed."""

    @abstractmethod
    async def sim_set_rate_limit(
        self, ctx: Context, operation_id: str, *, limit: int, remaining: int, reset_in: timedelta,
    ) -> None:
        """Set the limit headers the fake X sends for one operation."""

    @abstractmethod
    async def sim_fail_next(
        self, ctx: Context, operation_id: str, fault: XSimFault, *, times: int = 1,
    ) -> None:
        """Make the next call(s) to *operation_id* fail with *fault*."""

    @abstractmethod
    async def sim_advance_clock(self, ctx: Context, by: timedelta) -> None:
        """Move the fake X's clock (rate-limit resets, token expiry, edit windows)."""

    @abstractmethod
    async def sim_published(self, ctx: Context, account_id: XAccountId) -> tuple[XPost, ...]:
        """Everything the account has posted on the fake X."""

    @abstractmethod
    async def sim_reset(self, ctx: Context) -> None:
        """Forget every fake user, post and fault."""

    @abstractmethod
    async def sim_load_cassette(self, ctx: Context, name: str) -> None:
        """Load recorded X answers for replay."""

    @abstractmethod
    async def sim_save_cassette(self, ctx: Context, name: str) -> None:
        """Save the recorded X answers, with every token and secret removed."""


async def end_activity_subscriptions(activity, ctx, account_id) -> tuple[str, bool]:
    """End this account's Activity subscriptions once, before a token is revoked.

    The word is ``removed`` or ``not_removed``. The second value is true when
    X's answer is unknown. A refusal is ``not_removed`` and not unknown.
    Nothing is tried again, and the caller is not stopped.
    """
    if activity is None:
        return "not_removed", False
    try:
        held = await activity.activity_subscriptions(ctx, XAccountId(account_id))
        refs = tuple(item.id for item in held if getattr(item, "id", None) is not None)
        if refs:
            await activity.delete_activity_subscriptions(ctx, XAccountId(account_id), refs)
    except DeliveryUnknown:
        return "not_removed", True
    except (DeliveryNotStarted, RefusedBeforeEffect):
        return "not_removed", False
    except Exception:
        return "not_removed", True
    return "removed", False
