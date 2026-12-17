"""Staff rows. Staff messages are not interactions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SlackChat:
    """``slack_chats``: one staff chat row."""

    id: str
    tenant_id: str
    body: str


@dataclass(frozen=True, slots=True)
class SlackInstall:
    """``slack_installs``: the signing secret's vault reference, never the secret."""

    id: str
    tenant_id: str
    signing_secret_ref: str
