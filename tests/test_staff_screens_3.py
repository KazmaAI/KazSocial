"""The first-use page, accounts on any network, the forms whose changes now have a route,
and the privacy files.

No browser and no socket: the files are read, and the routes are compared with the API's.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from kazsocial.api.routes import ROUTES
from kazsocial.ui.pages import Pages

WEB = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "ui" / "web"
STEPS = ("model", "account", "chat_app", "documents", "voice", "approvers")


def source(name: str) -> str:
    return (WEB / "pages" / f"{name}.js").read_text(encoding="utf-8")


def words(language: str) -> dict[str, str]:
    return json.loads((WEB / "lang" / f"{language}.json").read_text(encoding="utf-8"))


def test_the_first_use_page_has_an_address_that_the_catalogue_names() -> None:
    routes = (WEB / "routes.js").read_text(encoding="utf-8")
    assert re.search(r'path:\s*"/onboarding",\s*page:\s*"onboarding"', routes)
    assert Pages.onboarding.path == "/onboarding"


def test_every_step_is_read_from_the_server_and_has_one_link() -> None:
    text = source("setup")
    assert '"/v1/setup"' in text
    for step in STEPS:
        assert re.search(rf'\b{step}:\s*"/', text), step
        for language in ("en", "ar"):
            assert words(language)[f"setup.step.{step}"], (language, step)


def test_opening_the_first_use_page_changes_nothing() -> None:
    """Holding, starting and trying each wait for a press. Opening the page does not."""
    text = source("setup")
    page = text.split("export function setup", 1)[1].split("\nfunction ", 1)[0]
    assert 'request("POST"' not in page
    for address in ('"/v1/kill-switches/engage"', "/release`", '"/v1/moderation/try"',
                    '"/v1/agent/try"'):
        assert address in text, address


def test_an_account_of_any_network_is_connected_renewed_and_disconnected() -> None:
    text = source("networks")
    for part in ("/accounts/start`", "/accounts/keys`", "/accounts/finish`", "/renew`",
                 "/disconnect`", '"/v1/network-accounts"'):
        assert part in text, part
    # The code the platform sent back leaves the address bar as soon as it is read.
    assert "history.replaceState" in text
    # The webhook address and word are shown once.
    assert re.search(r"secret\(\[[^\]]*verify_word", text)
    # Key fields come from the server's list. A secret is a password field.
    assert "network.keys.map" in text
    assert 'key.secret ? "password"' in text


def test_a_model_provider_is_sent_as_the_route_reads_it() -> None:
    text = source("models")
    for name in ("option_id", "kind", "key"):
        assert re.search(rf"\b{name}\b", text), name
    assert '"day", "week", "month"' in text
    assert '"warn", "fallback_cheaper", "stop"' in text


def test_a_persons_consents_are_asked_in_a_body() -> None:
    text = source("privacy")
    assert '"/v1/privacy/consents/lookup"' in text
    assert "privacy/consents?" not in text


def test_settings_are_named_from_the_server() -> None:
    assert '"/v1/settings/definitions"' in source("organisation")


def test_a_file_is_downloaded_once_and_nothing_is_kept() -> None:
    text = (WEB / "api.js").read_text(encoding="utf-8")
    body = text.split("export async function download")[1]
    assert len(re.findall(r"\bfetch\(", body)) == 1
    assert "Storage" not in body
    known = [(r.method.value, re.compile(re.sub(r"\{\w+\}", "[^/]+", r.path) + r"\Z"))
             for r in ROUTES]
    used = re.findall(r"download\(\s*[\"`](/v1/[^\"`?]*)", source("privacy"))
    assert used
    for address in used:
        path = re.sub(r"\$\{[^}]+\}", "x", address)
        assert any(m == "POST" and pattern.match(path) for m, pattern in known), address


def test_settings_go_out_and_come_back_as_a_file() -> None:
    text = source("organisation")
    assert '"/v1/settings/export"' in text and '"/v1/settings/import"' in text
    # The organisation's own export has no handler yet, so its button waits.
    assert '"POST /v1/tenant/export"' in source("more")


def test_a_sign_in_return_while_signed_out_is_said() -> None:
    assert "cameBack" in (WEB / "state.js").read_text(encoding="utf-8")
    assert "cameBack" in (WEB / "app.js").read_text(encoding="utf-8")
    for language in ("en", "ar"):
        assert words(language)["net.waiting_sign_in"] and words(language)["net.waiting"]
