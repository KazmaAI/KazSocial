"""The second half of the staff screens: accounts, chat apps, models, knowledge, voice,
rules, the organisation, privacy and the audit record.

No browser and no socket: the files are read, and the routes are compared with the API's.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from kazsocial.api.routes import ROUTES
from kazsocial.ui.pages import Pages

WEB = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "ui" / "web"
MINE = ("accounts", "chat", "models", "knowledge", "voice", "rules", "organisation", "privacy")
SCREENS = {
    "/network-accounts": "network_accounts",
    "/channels": "channels",
    "/models": "models",
    "/knowledge": "knowledge",
    "/behaviour/personas": "personas",
    "/behaviour/rules": "behaviour_rules",
    "/members": "members",
    "/members/invitations": "invitations",
    "/workspaces": "workspaces",
    "/settings": "settings",
    "/settings/api-keys": "api_keys",
    "/privacy": "privacy",
    "/governance/audit-log": "audit_log",
}


def source(name: str) -> str:
    return (WEB / "pages" / f"{name}.js").read_text(encoding="utf-8")


def sources() -> str:
    return "".join(source(name) for name in (*MINE, "more"))


def patterns() -> list[tuple[str, re.Pattern]]:
    return [(r.method.value, re.compile(re.sub(r"\{\w+\}", "[^/]+", r.path) + r"\Z"))
            for r in ROUTES]


def test_every_screen_has_an_address_that_the_catalogue_names() -> None:
    routes = (WEB / "routes.js").read_text(encoding="utf-8")
    found = dict(re.findall(r"""\bpath:\s*"([^"]+)",\s*page:\s*"(\w+)\"""", routes))
    for path, page in SCREENS.items():
        assert found.get(path) == page, path
        assert getattr(Pages, page).path == path


def test_every_address_the_screens_use_is_a_route_of_the_api() -> None:
    known = patterns()
    addresses = re.findall(r"""["`](/v1/[^"`?]*)""", sources())
    assert len(addresses) >= 40
    for address in addresses:
        sample = re.sub(r"\$\{[^}]+\}", "x", address).rstrip("/")
        assert any(p.match(sample) for _, p in known), address
    for method, address in re.findall(
            r"""request\(\s*"(\w+)",\s*[`"](/v1/[^`"?]*)""", sources()):
        sample = re.sub(r"\$\{[^}]+\}", "x", address)
        assert any(m == method and p.match(sample) for m, p in known), (method, address)


def test_a_change_of_a_record_carries_the_version_that_was_read() -> None:
    for call in re.findall(r"""request\(\s*"PATCH",[^;]*?\);""", sources(), re.DOTALL):
        assert "ifMatch" in call, call


def test_a_write_the_server_cannot_do_yet_is_not_offered() -> None:
    from kazsocial.api.handlers import HANDLERS

    listed = re.findall(r'"(POST|PATCH|PUT|DELETE) (/v1/[^"]+)"',
                        source("more").split("const LATER")[1].split("]);")[0])
    assert listed
    routes = {(r.method.value, r.path) for r in ROUTES}
    for method, path in listed:
        assert (method, path) in routes, path
        # When a handler arrives, take its line out of LATER: the screen then offers it.
        assert (method, path) not in HANDLERS, path


def test_a_key_is_typed_as_a_password_and_never_put_back() -> None:
    for name, field in (("chat", "token"), ("models", "api_key")):
        found = re.search(rf"""\{{\s*name:\s*"{field}"[^}}]*\}}""", source(name))
        assert found and 'type: "password"' in found.group(0), name
        assert "value:" not in found.group(0), name


def test_the_x_sign_in_address_is_shown_as_text() -> None:
    text = source("accounts")
    assert "secret([data.url]" in text and not re.search(r"link\(\s*data\.url|href:\s*data", text)


def test_words_from_outside_are_marked() -> None:
    for name in ("knowledge", "voice", "rules", "privacy"):
        assert re.search(r"\b(said|name)\(", source(name)), name


ENUMS = [
    ("know.state", "kazsocial.modules.knowledge.ports", "DocumentState"),
    ("know.audience", "kazsocial.modules.knowledge.ports", "KnowledgeAudience"),
    ("voice.formality", "kazsocial.modules.behaviour.ports", "Formality"),
    ("voice.reply", "kazsocial.modules.behaviour.ports", "ReplyLanguagePolicy"),
    ("voice.dialect", "kazsocial.modules.behaviour.ports", "DialectReplyPolicy"),
    ("voice.disclosure", "kazsocial.modules.behaviour.ports", "StanceDisclosure"),
    ("rules.use", "kazsocial.modules.governor.ports", "UseKind"),
    ("rules.circuit", "kazsocial.modules.governor.ports", "CircuitMode"),
    ("rules.trust", "kazsocial.modules.governor.ports", "TrustLevel"),
    ("rules.quiet", "kazsocial.modules.governor.ports", "QuietAction"),
    ("rules.approval", "kazsocial.modules.governor.ports", "ApprovalMode"),
    ("rules.crisis", "kazsocial.modules.governor.ports", "CrisisLevel"),
    ("rules.action", "kazsocial.modules.moderation.ports", "ModerationAction"),
    ("rules.list", "kazsocial.modules.moderation.ports", "BlocklistKind"),
    ("models.role", "kazsocial.modules.models.ports", "ModelRole"),
    ("priv.kind", "kazsocial.modules.privacy.ports", "DsrKind"),
    ("priv.status", "kazsocial.modules.privacy.ports", "DsrStatus"),
    ("priv.subject", "kazsocial.modules.privacy.ports", "SubjectKind"),
    ("priv.data", "kazsocial.modules.privacy.ports", "DataClass"),
    ("priv.action", "kazsocial.modules.privacy.ports", "RetentionAction"),
]


@pytest.mark.parametrize(("prefix", "module", "enum"), ENUMS)
def test_every_choice_has_words_in_both_languages(prefix: str, module: str, enum: str) -> None:
    from importlib import import_module

    values = [member.value for member in getattr(import_module(module), enum)]
    for language in ("en", "ar"):
        words = json.loads((WEB / "lang" / f"{language}.json").read_text(encoding="utf-8"))
        assert [v for v in values if f"{prefix}.{v}" not in words] == [], (language, prefix)


def test_the_built_in_roles_have_words() -> None:
    from kazsocial.modules.tenancy.services.roles import BUILTIN_ROLES

    words = json.loads((WEB / "lang" / "en.json").read_text(encoding="utf-8"))
    for role in BUILTIN_ROLES:
        if role.key != "operator":
            assert f"org.role.{role.key}" in words, role.key
