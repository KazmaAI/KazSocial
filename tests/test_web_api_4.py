"""The desk, health and the bounds of a request: fakes only, no socket, no database."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.api.reads import Reads
from test_start import run
from test_web_api import _app, _call
from test_web_api_2 import CTX

SEEN = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _key(number: int = 0):
    return [("idempotency-key", f"made-up-key-{number}")]


def test_a_write_to_the_inbox_names_what_was_read() -> None:
    seen: list = []

    class Inbox:
        async def set_status(self, ctx, item_id, status, at):
            seen.append(at)
            return SimpleNamespace(updated_at=at)

    async def scenario() -> None:
        app = _app(inbox=Inbox())
        path = f"/v1/inbox/{uuid4()}/close"
        status, _, _ = await _call(app, "POST", path, {}, headers=_key(1))
        assert status == 412 and seen == []
        status, _, _ = await _call(
            app, "POST", path, {}, headers=[*_key(2), ("if-match", f'"{SEEN.isoformat()}"')])
        assert seen == [SEEN]

    run(scenario())


def test_the_words_of_a_draft_come_only_from_its_service() -> None:
    async def may(ctx, member_id, permission, workspace_id):
        return True

    class Conversations:
        async def get_draft(self, ctx, draft_id):
            return SimpleNamespace(id=draft_id, account_id=uuid4())

        async def get_account(self, ctx, account_id):
            return SimpleNamespace(workspace_id=uuid4())

        async def versions(self, ctx, draft_id):
            raise AssertionError("the store gives no words to the web")

    class Drafts:
        async def versions(self, ctx, draft_id):
            return ("from the service",)

    async def scenario() -> None:
        reads = Reads(may, conversations=Conversations(), drafts=Drafts())
        _, versions = await reads.draft(CTX, uuid4())
        assert versions == ("from the service",)

    run(scenario())


def test_readiness_is_one_word_for_anyone() -> None:
    class Health:
        async def open_answer(self):
            return {"status": "failing"}

    async def scenario() -> None:
        status, _, body = await _call(_app(health=Health()), "GET", "/v1/health/ready", cookie=False)
        assert status == 503 and body == {"status": "failing"}

    run(scenario())


def test_a_refusal_speaks_the_callers_language() -> None:
    async def scenario() -> None:
        for language, word in (("ar", "لا تملك"), ("en", "You do not have permission")):
            status, _, body = await _call(
                _app(allowed=False), "GET", "/v1/members", headers=[("accept-language", language)])
            assert status == 403 and word in body["detail"]

    run(scenario())


def test_a_long_query_is_refused() -> None:
    sent: list = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    async def scenario() -> None:
        await _app()({"type": "http", "method": "GET", "path": "/v1/members",
                      "query_string": b"cursor=" + b"x" * 9000, "headers": [],
                      "client": ("192.0.2.9", 1)}, receive, send)
        assert sent[0]["status"] == 413

    run(scenario())
