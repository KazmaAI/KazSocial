"""Records for the Discord staff channel.

A staff channel registers no interaction kind. These rows are the channel's
own: a one-time link code, a linked member, and an approval card.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DiscordLinkCode:
    """``discord_link_codes``: one one-time code for one staff member."""

    id: str
    tenant_id: str
    code_hash: str
    discord_user_id: str
    redeemed_at: str | None = None


@dataclass(frozen=True, slots=True)
class DiscordLink:
    """``discord_links``: one linked staff member."""

    id: str
    tenant_id: str
    discord_user_id: str
    member_ref: str
    linked_at: str | None = None


@dataclass(frozen=True, slots=True)
class DiscordCard:
    """``discord_cards``: one approval card and the decision on it."""

    id: str
    tenant_id: str
    chat_id: str
    draft_id: str
    draft_version: str
    external_id: str = ""
    decision: str = ""
    decided_by: str = ""
    decided_at: str | None = None


@dataclass(frozen=True, slots=True)
class DiscordDecision:
    """A component decision read from a verified interaction.

    It is not a stored row: the governor owns the decision. The adapter only
    reads the id the button carries.
    """

    interaction_id: str
    discord_user_id: str
    channel_id: str
    custom_id: str
    draft_id: str
    draft_version: str
    decision: str
