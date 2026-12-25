"""The people an account knows, for staff: what is routed, shown and left out."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from kazsocial.api import handlers, library
from kazsocial.kernel.ids import new_id
from kazsocial.modules.memory.ports import Fact, FactTopic, Provenance, Speaker


def _fact(provenance: Provenance) -> Fact:
    return Fact(
        id=new_id(), person_id=new_id(), topic=FactTopic.OTHER, subject="person",
        predicate="said", value="made up", provenance=provenance, speaker=Speaker.THE_PERSON,
        recorded_at=datetime.now(timezone.utc), source_ref="made-up-1", quote="made-up words")


def test_the_screens_have_their_routes() -> None:
    for key in (("GET", "/v1/audience"), ("GET", "/v1/audience/{id}"),
                ("POST", "/v1/memory/facts/{id}/end")):
        assert key in handlers.HANDLERS, key


def test_memory_does_not_show_a_private_messages_words() -> None:
    hidden = library._without_private_words(_fact(Provenance.PRIVATE_MESSAGE))
    assert (hidden.quote, hidden.source_ref, hidden.value) == ("", None, "made up")
    public = library._without_private_words(_fact(Provenance.NETWORK_MENTION))
    assert public.quote == "made-up words"
