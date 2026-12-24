"""Listing in pages: the one shape every port's list methods use."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PageRequest:
    """One page of a listing: an opaque cursor and a size."""

    cursor: str | None = None
    limit: int = 50


@dataclass(frozen=True, slots=True)
class PageOf[T]:
    """One page of results, and the cursor of the next page when there is one."""

    items: tuple[T, ...]
    next_cursor: str | None = None
