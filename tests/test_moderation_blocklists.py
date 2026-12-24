"""Blocklist matching: every match kind the table allows, in both languages.

The table (``blocklist_entries.match_kind``) allows ``exact`` and
``whole_word`` only. A row with any other kind must refuse (the governor
then denies), never silently match nothing. Stored text is data: it is
never run as a regular expression.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId
from kazsocial.modules.moderation.adapters.store import PostgresModerationStore


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="blocklists",
    )


class _Session:
    def __init__(self, rows) -> None:
        self._rows = rows

    async def fetch_all(self, sql, args=()):
        del sql, args
        return self._rows


class _Database:
    """Answers the store's one read with fixed rows."""

    def __init__(self, rows) -> None:
        self._rows = rows

    async def transaction(self, ctx, work):
        del ctx
        return await work(_Session(self._rows))


def _row(kind: str, value: str, match_kind: str) -> dict:
    return {"id": uuid4(), "kind": kind, "value_folded": value, "match_kind": match_kind}


def _match(rows, text: str, user: str | None = None, domains: tuple[str, ...] = ()):
    store = PostgresModerationStore({"database": _Database(rows)})
    return asyncio.run(store.match_blocklists(_ctx(), text, user, domains))


@pytest.mark.parametrize("text", ["hello world", "مرحبا بالعالم"])
def test_exact_matches_the_whole_text_in_each_language(text: str) -> None:
    rows = [_row("words", text, "exact")]
    hits = _match(rows, text)
    assert [(hit.value, hit.span) for hit in hits] == [(text, (0, len(text)))]
    assert _match(rows, text + "!") == ()


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("please stop spam now", "spam"),
        ("توقف عن هذه الكلمة الآن", "الكلمة"),
    ],
)
def test_whole_word_matches_a_word_in_each_language(text: str, value: str) -> None:
    hits = _match([_row("words", value, "whole_word")], text)
    assert [hit.value for hit in hits] == [value]
    start = text.index(value)
    assert hits[0].span == (start, start + len(value))


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("spammer", "spam"),
        ("بالكلمة", "كلمة"),
    ],
)
def test_whole_word_never_matches_a_part_of_a_word(text: str, value: str) -> None:
    assert _match([_row("words", value, "whole_word")], text) == ()


@pytest.mark.parametrize("match_kind", ["regex", "prefix", ""])
def test_an_unknown_match_kind_refuses_instead_of_matching_nothing(match_kind: str) -> None:
    """A kind this code cannot apply must fail closed, not skip the block."""
    with pytest.raises(ConfigError):
        _match([_row("words", "spam", match_kind)], "this is spam")


def test_stored_text_is_matched_literally_not_as_a_pattern() -> None:
    rows = [_row("words", "a.*b", "whole_word")]
    assert _match(rows, "a XX b") == ()
    hits = _match(rows, "say a.*b now")
    assert [hit.span for hit in hits] == [(4, 8)]


def test_user_and_domain_entries_still_match_their_own_values() -> None:
    rows = [_row("users", "12345", "whole_word"), _row("domains", "example.com", "exact")]
    hits = _match(rows, "any text", "12345", ("EXAMPLE.com".lower(),))
    assert [hit.value for hit in hits] == ["12345", "example.com"]
