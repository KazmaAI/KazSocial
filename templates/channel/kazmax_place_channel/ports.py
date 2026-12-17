"""A staff chat row. Staff messages are not interactions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PlaceChat:
    """``place_chats``: one staff chat row."""

    id: str
    tenant_id: str
    body: str
