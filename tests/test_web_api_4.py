"""The desk, health and the bounds of a request: fakes only, no socket, no database."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from kazsocial.api.reads import Reads
from kazsocial.api.setting_words import ABOUT
from kazsocial.kernel.registry import RegistryKind, registries_at_start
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
    class Drafts:
        async def get(self, ctx, draft_id):
            return SimpleNamespace(id=draft_id)

        async def versions(self, ctx, draft_id):
            return ("from the service",)

    async def scenario() -> None:
        _, versions = await Reads(None, drafts=Drafts()).draft(CTX, uuid4())
        assert versions == ("from the service",)

    run(scenario())


def test_the_desks_services_arrive_together() -> None:
    service = object()
    app = _app(inbox={"items": service, "threads": service, "drafts": service})
    assert app.deps.inbox is service and app.deps.drafts is service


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


def test_a_sign_in_returns_only_to_this_site() -> None:
    started: list = []

    class Connect:
        async def start(self, ctx, network_id, workspace_id, redirect_uri):
            started.append(redirect_uri)

    async def scenario() -> None:
        status, _, body = await _call(
            _app(account_connect=Connect()), "POST", "/v1/networks/made-up/accounts/start",
            {"workspace_id": str(uuid4()), "redirect_uri": "https://elsewhere.example.test/x"},
            headers=_key(3))
        assert (status, body["code"]) == (400, "field.redirect_uri") and started == []

    run(scenario())


def test_x_keys_are_never_taken_by_the_generic_route() -> None:
    async def scenario() -> None:
        status, _, body = await _call(
            _app(account_connect=object()), "POST", "/v1/networks/x.network/accounts/keys",
            {"workspace_id": str(uuid4()), "keys": {"token": "made up"}}, headers=_key(4))
        assert (status, body["code"]) == (409, "use_sign_in")

    run(scenario())


def test_a_key_is_changed_from_the_version_that_was_read() -> None:
    seen: list = []

    class Admin:
        async def change_provider(self, ctx, provider_id, version, **given):
            seen.append((version, given["key"]))

    async def scenario() -> None:
        app = _app(model_admin=Admin())
        path = f"/v1/models/providers/{uuid4()}"
        status, _, _ = await _call(app, "PATCH", path, {"key": "made up"})
        assert status == 412 and seen == []
        status, _, body = await _call(
            app, "PATCH", path, {"key": "made up"}, headers=[("if-match", f'"{SEEN.isoformat()}"')])
        assert seen == [(SEEN, "made up")] and "made up" not in str(body)

    run(scenario())


def test_a_blocked_word_is_not_put_in_an_address() -> None:
    removed: list = []

    class Lists:
        async def entries(self, ctx, list_id):
            return ("a made up word",)

        async def remove(self, ctx, list_id, values):
            removed.append(values)

    async def scenario() -> None:
        app = _app(blocklists=Lists())
        path = f"/v1/blocklists/{uuid4()}/entries"
        _, _, body = await _call(app, "GET", path)
        status, _, _ = await _call(app, "DELETE", f"{path}/{body['items'][0]['id']}")
        assert removed == [("a made up word",)]

    run(scenario())


def test_every_setting_has_words_in_both_languages() -> None:
    declared = {entry.id for entry in registries_at_start().entries
                if entry.kind is RegistryKind.SETTINGS}
    assert declared == set(ABOUT)


def test_setting_up_shows_unknown_where_a_part_is_missing() -> None:
    async def scenario() -> None:
        status, _, body = await _call(_app(), "GET", "/v1/setup")
        assert status == 200 and {step["done"] for step in body["items"]} == {None}

    run(scenario())


def test_x_is_x_under_the_id_its_accounts_carry() -> None:
    async def scenario() -> None:
        status, _, body = await _call(
            _app(account_connect=object()), "POST", "/v1/networks/x.network/accounts/keys",
            {"workspace_id": str(uuid4()), "keys": {"token": "made up"}}, headers=_key(5))
        assert (status, body["code"]) == (409, "use_sign_in")

    run(scenario())


def test_an_x_app_is_registered_on_the_web_with_its_secret_in_the_vault() -> None:
    kept, registered = [], []

    class Vault:
        async def put(self, ctx, name, value, *, purpose=""):
            kept.append((name, purpose))
            return SimpleNamespace(uri=lambda: "vault://made-up")

    class Accounts:
        async def register_own_app(self, ctx, app):
            registered.append(app)
            return app.id

    async def scenario() -> None:
        app = _app(network_services={"x.network": {"accounts": Accounts()}}, secrets=Vault())
        status, _, body = await _call(app, "POST", "/v1/x-apps", {
            "name": "Ours", "client_id": "made-up-client", "client_secret": "made-up-secret",
            "plan": "basic"}, headers=_key(6))
        assert status == 201 and "made-up-secret" not in str(body)
        [record] = registered
        assert record.client_secret_ref == "vault://made-up" and record.client_id == "made-up-client"
        assert record.callback_urls == (body["callback_url"],)
        assert kept == [(f"x.app.{record.id}", "x.app.client_secret")]
        status, _, body = await _call(app, "POST", "/v1/x-apps", {
            "name": "Ours", "client_id": "made-up-client", "client_secret": "s",
            "plan": "unknown"}, headers=_key(7))
        assert (status, body["code"]) == (400, "field.plan") and len(registered) == 1

    run(scenario())
