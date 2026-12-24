"""People part: the permission catalogue, roles, REST routes, pages and commands are whole and consistent.

* every permission id is dotted lowercase, with a title in English and Arabic;
* every route, page and chat command names a permission that exists, or says why it needs none;
* every table of the data model has a REST resource, or a stated reason why not;
* every route and page belongs to a declared option;
* the built-in roles hold only catalogue permissions, and none holds an operator's.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

from kazsocial.api.contract import HttpMethod, RouteAuth, scope_allows
from kazsocial.api.groups import GROUPS
from kazsocial.api.resources import INTERNAL_TABLES, RESOURCES
from kazsocial.api.routes import ROUTES
from kazsocial.modules.tenancy.services.permissions import OPERATOR_PERMISSIONS, PERMISSION_AREAS, PERMISSIONS
from kazsocial.modules.tenancy.services.roles import BUILTIN_ROLES, ROLES_BY_KEY
from kazsocial.kernel.i18n import Bilingual
from conftest import people_options
from kazsocial.options.areas.people import OPTIONS
from kazsocial.modules.channels.ports import CAPABILITIES, ChannelKind
from kazsocial.modules.channels.services.commands import COMMANDS
from kazsocial.ui.pages import PAGES, PageAccess

DOCS = Path(__file__).resolve().parents[1] / "docs" / "06-architecture.md"
ID = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")
OPTION_IDS = {opt.id for opt in people_options()}


def data_model_tables(text: str) -> set[str]:
    """Every table named in the data model section of the architecture document."""
    section = text.split("## Data model", 1)[1].split("\n## ", 1)[0]
    tables: set[str] = set()
    for paragraph in section.split("\n\n"):
        if paragraph.strip().startswith("**Global tables**"):
            tables |= set(re.findall(r"`([a-z_][a-z0-9_]*)`", paragraph.split("):", 1)[1]))
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("| Group") and not line.startswith("|---"):
            cells = line.split("|")
            if len(cells) > 2:
                tables |= set(re.findall(r"`([a-z_][a-z0-9_]*)`", cells[2]))
    return tables


TABLES = data_model_tables(DOCS.read_text(encoding="utf-8"))


# --- permissions and roles -----------------------------------------------------------------------


def test_permissions_are_well_formed() -> None:
    assert len(PERMISSIONS) >= 150
    for pid, title in PERMISSIONS.items():
        assert ID.fullmatch(pid), pid
        assert isinstance(title, Bilingual)
        assert pid in PERMISSION_AREAS


def test_required_permissions_exist() -> None:
    for pid in ("post.publish", "reply.publish", "dm.send", "approval.decide", "kill_switch.engage",
                "member.invite", "role.assign", "audit.view", "memory.forget", "legal_hold.place"):
        assert pid in PERMISSIONS


def test_builtin_roles() -> None:
    required = {"owner", "admin", "drafter", "reviewer", "publisher", "analyst", "auditor", "viewer"}
    assert required <= set(ROLES_BY_KEY)
    assert len(ROLES_BY_KEY) == len(BUILTIN_ROLES)
    for role in BUILTIN_ROLES:
        assert role.permissions <= set(PERMISSIONS), role.key
        assert isinstance(role.title, Bilingual) and isinstance(role.description, Bilingual)
        if role.key != "operator":
            assert not (role.permissions & OPERATOR_PERMISSIONS), role.key
    owner = ROLES_BY_KEY["owner"].permissions
    assert owner == frozenset(PERMISSIONS) - OPERATOR_PERMISSIONS
    assert "tenant.delete" not in ROLES_BY_KEY["admin"].permissions
    assert ROLES_BY_KEY["viewer"].permissions <= ROLES_BY_KEY["drafter"].permissions
    assert "post.publish" not in ROLES_BY_KEY["drafter"].permissions
    assert "approval.decide" in ROLES_BY_KEY["reviewer"].permissions
    assert "post.publish" in ROLES_BY_KEY["publisher"].permissions


def test_auditor_changes_nothing() -> None:
    writes = {p for p in ROLES_BY_KEY["auditor"].permissions if not p.endswith(".view")}
    assert writes <= {"audit.export", "profile.self"}


# --- routes --------------------------------------------------------------------------------------


def route_problems(routes: tuple) -> list[str]:
    out: list[str] = []
    for r in routes:
        where = f"{r.method} {r.path}"
        if not (r.path == "/v1" or r.path.startswith("/v1/")):
            out.append(f"{where}: not under /v1")
        if r.permission is None and r.auth is RouteAuth.MEMBER:
            out.append(f"{where}: a member route with no permission")
        if r.permission is not None and r.permission not in PERMISSIONS:
            out.append(f"{where}: unknown permission {r.permission}")
        if r.option_id not in OPTION_IDS:
            out.append(f"{where}: unknown option {r.option_id}")
        if not isinstance(r.summary, Bilingual):
            out.append(f"{where}: summary is not bilingual")
    return out


def test_routes_are_well_formed() -> None:
    assert len(ROUTES) >= 700
    assert route_problems(ROUTES) == []


def test_route_check_negative_control() -> None:
    from kazsocial.api.contract import Route

    broken = (
        Route(HttpMethod.GET, "/v2/x", None, "api.nowhere", Bilingual("x", "س")),
        Route(HttpMethod.GET, "/v1/x", "no.such_permission", "api.v1.meta", Bilingual("x", "س")),
    )
    assert len(route_problems(broken)) == 4


def test_routes_are_unique() -> None:
    by_route = Counter((r.method, r.path) for r in ROUTES)
    assert [k for k, n in by_route.items() if n > 1] == []
    by_operation = Counter(r.operation_id for r in ROUTES)
    assert [k for k, n in by_operation.items() if n > 1] == []


def test_every_group_has_routes() -> None:
    used = {r.option_id for r in ROUTES}
    assert [g.key for g in GROUPS if g.option_id not in used] == []


def test_resources_that_change_name_a_permission() -> None:
    for res in RESOURCES:
        if set(res.ops) & set("CUD"):
            assert res.write or res.create or res.delete, res.path
        assert res.table in TABLES, f"{res.path}: {res.table} is not in the data model"


def test_every_table_has_a_resource_or_a_reason() -> None:
    assert len(TABLES) >= 150
    covered = {res.table for res in RESOURCES} | set(INTERNAL_TABLES)
    assert sorted(TABLES - covered) == []
    assert sorted(set(INTERNAL_TABLES) - TABLES) == []


def test_data_model_parser_negative_control() -> None:
    sample = (
        "## Data model\n**Global tables** (no `tenant_id`): `tenants`, `users`.\n\n"
        "| Group | Tables |\n|---|---|\n| Tenancy | `org_units` (a tree), `members` |\n\n## Events\n"
    )
    assert data_model_tables(sample) == {"tenants", "users", "org_units", "members"}


def test_scope_allows() -> None:
    assert scope_allows(frozenset({"post.publish"}), "post.publish")
    assert scope_allows(frozenset({"post.*"}), "post.delete")
    assert scope_allows(frozenset({"*"}), "dm.send")
    assert not scope_allows(frozenset({"post.*"}), "dm.send")
    assert not scope_allows(frozenset(), "post.publish")


# --- pages, commands, channels -------------------------------------------------------------------


def test_pages_are_well_formed() -> None:
    assert len(PAGES) >= 80
    assert len({p.id for p in PAGES}) == len(PAGES)
    assert len({p.path for p in PAGES}) == len(PAGES)
    for page in PAGES:
        assert isinstance(page.title, Bilingual)
        assert page.option_id in OPTION_IDS, page.id
        if page.access is PageAccess.MEMBER:
            assert page.permission in PERMISSIONS, page.id
        else:
            assert page.permission is None, page.id


@pytest.mark.parametrize(
    "page_id",
    ["dashboard", "compose", "calendar", "approvals", "inbox", "audience", "person", "memory", "knowledge",
     "campaigns", "analytics", "reports", "monitors", "network_accounts", "channels", "members", "roles",
     "settings", "audit_log", "privacy", "retention", "legal_holds", "models", "budgets", "webhooks",
     "api_keys", "plugins",
     "health", "alerts", "onboarding", "stop_all"],
)
def test_required_page_exists(page_id: str) -> None:
    assert page_id in {p.id for p in PAGES}


def test_commands_are_well_formed() -> None:
    assert len({c.name for c in COMMANDS}) == len(COMMANDS)
    for command in COMMANDS:
        assert isinstance(command.description, Bilingual)
        assert command.permission is None or command.permission in PERMISSIONS, command.name
        assert f"channel.command.{command.name}" in OPTION_IDS


def test_every_chat_app_has_its_capabilities() -> None:
    assert set(CAPABILITIES) == set(ChannelKind)
