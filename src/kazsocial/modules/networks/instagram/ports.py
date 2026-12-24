"""What Instagram alone adds. Publish, reply and delete go through NetworkPort.

``NetworkPort.publish`` carries an :class:`InstagramPublish` in
``OutgoingContent.extras`` under :data:`PUBLISH`. ``NetworkPort.reply`` carries
an :class:`InstagramReply` under :data:`REPLY` when the reply is to a mention;
a comment reply uses ``in_reply_to_external_id`` and no extra.
``NetworkPort.delete`` takes the comment id as ``external_id``. Hide, the
publishing limit and insights are :class:`InstagramPort`, because NetworkPort
has no method for them.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import ConnectedAccountId

InstagramMediaId = NewType("InstagramMediaId", str)
InstagramCommentId = NewType("InstagramCommentId", str)

#: Key of an :class:`InstagramPublish` in ``OutgoingContent.extras``.
PUBLISH = "instagram_publish"
#: Key of an :class:`InstagramReply` in ``OutgoingContent.extras``.
REPLY = "instagram_reply"


class MediaKind(StrEnum):
    """The file a story or a carousel child is. A reel is a video."""

    IMAGE = "IMAGE"
    VIDEO = "VIDEO"


class PublishKind(StrEnum):
    """Which publish NetworkPort.publish performs."""

    IMAGE = "image"
    CAROUSEL = "carousel"
    REEL = "reel"
    STORY = "story"


@dataclass(frozen=True, slots=True)
class CarouselChild:
    """One image or video in a carousel. At most 20, and the carousel is one post."""

    url: str
    kind: MediaKind


@dataclass(frozen=True, slots=True)
class InstagramPublish:
    """The extra on NetworkPort.publish. A carousel uses children. A story sets media_kind."""

    kind: PublishKind
    media_url: str = ""
    caption: str = ""
    children: tuple[CarouselChild, ...] = ()
    media_kind: MediaKind = MediaKind.IMAGE


@dataclass(frozen=True, slots=True)
class InstagramReply:
    """The extra on NetworkPort.reply for a mention. comment_id is set for a comment mention."""

    media_id: InstagramMediaId
    comment_id: InstagramCommentId | None = None


@dataclass(frozen=True, slots=True)
class PublishingLimit:
    """What GET content_publishing_limit reports. A send reads it. It does not publish."""

    quota_usage: int
    quota_total: int


@dataclass(frozen=True, slots=True)
class Insight:
    """One value from a media or account insights read."""

    name: str
    value: int
    period: str = ""


class InstagramPort(Port):
    """Instagram actions NetworkPort does not already name."""

    @abstractmethod
    async def hide_comment(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId,
        comment_id: InstagramCommentId, hidden: bool,
    ) -> EffectResult:
        """Hide or unhide a comment."""

    @abstractmethod
    async def publishing_limit(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> PublishingLimit:
        """Read the account's content_publishing_limit."""

    @abstractmethod
    async def read_media_insights(
        self, ctx: Context, account_id: ConnectedAccountId, media_id: InstagramMediaId,
    ) -> tuple[Insight, ...]:
        """Read insights for one media object. Story metrics last about 24 hours."""

    @abstractmethod
    async def read_account_insights(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[Insight, ...]:
        """Read insights for the professional account."""
