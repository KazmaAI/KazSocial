"""One approval and its edits stay in one thread, where an app has threads under a message."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.kernel.errors import NotWired
from kazsocial.modules.channels.services.desk import ApprovalDesk

run = asyncio.run
CONNECTION = SimpleNamespace(id=uuid4(), adapter="madeup.channel", default_locale="en")


class _App:
    def __init__(self, threads: bool, fails: Exception | None = None) -> None:
        self.THREADS_UNDER_MESSAGES = threads
        self.fails = fails
        self.started: list[tuple[str, str]] = []

    async def start_thread(self, ctx, connection, chat_id, external_id, title):
        self.started.append((chat_id, external_id))
        if self.fails is not None:
            raise self.fails
        return "t-" + external_id


def _desk(app) -> ApprovalDesk:
    return ApprovalDesk(None, app, None, None, links=object())


def test_an_app_without_threads_is_never_asked_for_one() -> None:
    app = _App(False)
    assert run(_desk(app)._thread_of(None, CONNECTION, "c", "m1", "m1")) is None
    assert app.started == []


def test_the_thread_is_the_one_the_words_are_in_or_is_opened_under_the_first_card() -> None:
    app = _App(True)
    assert run(_desk(app)._thread_of(None, CONNECTION, "c", "m1", "t9")) == "t9"
    assert app.started == []
    assert run(_desk(app)._thread_of(None, CONNECTION, "c", "m1,m2", None)) == "t-m1"
    assert app.started == [("c", "m1")]
    assert run(_desk(app)._thread_of(None, CONNECTION, "c", None, None)) is None


def test_a_thread_that_cannot_be_opened_keeps_no_message_back() -> None:
    for fails in (NotWired("madeup.channel"), RuntimeError("down")):
        assert run(_desk(_App(True, fails))._thread_of(None, CONNECTION, "c", "m1", None)) is None
