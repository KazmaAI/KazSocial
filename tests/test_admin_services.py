"""The services behind the staff screens: models, knowledge, roles, subjects, settings.

Fakes only: no database, no network. Names and keys are made up.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from kazsocial.modules.security.ports import SecretRef, SecretRefId
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, RefusedBeforeEffect
from kazsocial.modules.governor.services.subjects import SubjectPolicyService
from kazsocial.modules.identity.services.access import AuthzService
from kazsocial.modules.knowledge.ports import DocumentFormat, DocumentRef, DocumentState, SourceKind
from kazsocial.modules.knowledge.services.admin import KnowledgeAdminService
from kazsocial.modules.models.ports import ModelProviderConfig, ProviderKind
from kazsocial.modules.models.services.admin import ModelAdminService
from kazsocial.modules.tenancy.services.org import OrgService
from kazsocial.modules.tenancy.services.settings import SettingsService

STAMP = datetime(2026, 4, 1, tzinfo=timezone.utc)
KEY = "made-up-key-000"


def run(coro):
    return asyncio.run(coro)


def _ctx(*permissions, kind=ActorKind.MEMBER) -> Context:
    return Context(tenant_id=uuid4(), actor=Actor(kind, uuid4()), trace_id="t",
                   permissions=frozenset(permissions))


class _Store:
    def __init__(self) -> None:
        self.saved: list = []
        self.removed: list = []

    async def providers(self, ctx):
        return tuple(self.saved[-1:])

    async def save_provider(self, ctx, provider, version=None):
        self.saved.append(provider)
        return provider.id

    async def remove_provider(self, ctx, provider_id, version=None, *, confirm=False):
        self.removed.append((provider_id, version, confirm))
        return ("drafting",)


class _Vault:
    def __init__(self) -> None:
        self.held: list = []

    async def put(self, ctx, name, value, *, purpose):
        self.held.append(value.reveal())
        return SecretRef(SecretRefId(UUID(int=len(self.held))))

    async def delete(self, ctx, ref):
        self.held.append(("deleted", ref))


def test_a_key_goes_to_the_vault_once_and_is_nowhere_else() -> None:
    store, vault = _Store(), _Vault()
    service = ModelAdminService(store, vault)
    run(service.add_provider(_ctx("model.manage"), "model.provider.openai_compatible", "made up",
                             kind=ProviderKind.HOSTED, key=KEY))
    assert vault.held == [KEY]
    assert KEY not in repr(store.saved[0])
    assert store.saved[0].secret_ref == SecretRef(SecretRefId(UUID(int=1)))


def test_model_changes_need_the_right_and_a_version() -> None:
    store = _Store()
    service = ModelAdminService(store, _Vault())
    with pytest.raises(NotPermitted):
        run(service.add_provider(_ctx("model.view"), "model.provider.openai", "x",
                                 kind=ProviderKind.HOSTED))
    with pytest.raises(RefusedBeforeEffect):
        run(service.remove_provider(_ctx("model.manage"), uuid4(), None))
    assert store.removed == []


def test_removing_a_provider_passes_the_confirmation_on() -> None:
    store = _Store()
    store.saved.append(ModelProviderConfig(id=uuid4(), option_id="model.provider.openai", name="a",
                                           kind=ProviderKind.HOSTED))
    service = ModelAdminService(store, _Vault())
    provider = store.saved[0].id
    assert run(service.remove_provider(_ctx("model.manage"), provider, STAMP, confirm=True)) == (
        "drafting",)
    assert store.removed == [(provider, STAMP, True)]


class _Documents:
    def __init__(self, document) -> None:
        self.found, self.gone = document, []

    async def document(self, ctx, document_id):
        return self.found

    async def document_stamp(self, ctx, document_id):
        return STAMP

    async def delete_document(self, ctx, document_id, version=None):
        self.gone.append((document_id, version))


class _Ingest:
    def __init__(self) -> None:
        self.asked: list = []

    async def import_page(self, ctx, collection_id, url):
        self.asked.append(("page", url))
        return "d"

    async def reindex(self, ctx, document_id):
        self.asked.append(("index", document_id))


def _document(kind, uri=None) -> DocumentRef:
    return DocumentRef(uuid4(), uuid4(), "Made up", DocumentFormat.TXT, kind, DocumentState.INDEXED,
                       source_uri=uri)


def test_refresh_reads_a_page_again_and_indexes_a_file_again() -> None:
    ingest = _Ingest()
    page = _document(SourceKind.WEB_PAGE, "https://site.test/a")
    run(KnowledgeAdminService(_Documents(page), ingest, None).refresh(
        _ctx("knowledge.manage"), page.id, STAMP))
    held = _document(SourceKind.UPLOAD)
    run(KnowledgeAdminService(_Documents(held), ingest, None).refresh(
        _ctx("knowledge.manage"), held.id, STAMP))
    assert ingest.asked == [("page", "https://site.test/a"), ("index", held.id)]


def test_a_document_is_not_refreshed_from_an_old_copy() -> None:
    held = _document(SourceKind.UPLOAD)
    service = KnowledgeAdminService(_Documents(held), _Ingest(), None)
    with pytest.raises(RefusedBeforeEffect):
        run(service.refresh(_ctx("knowledge.manage"), held.id, STAMP.replace(year=2025)))


class _Roles:
    def __init__(self) -> None:
        self.asked: list = []

    async def update_role(self, ctx, role_id, *, title=None, permissions=None, description=None,
                          version=None):
        self.asked.append(("update", role_id, version))

    async def delete_role(self, ctx, role_id, version=None):
        self.asked.append(("delete", role_id, version))


def test_a_role_is_changed_and_deleted_only_with_its_version() -> None:
    roles = _Roles()
    service = AuthzService(roles, None, None)
    role = uuid4()
    with pytest.raises(RefusedBeforeEffect):
        run(service.delete_custom_role(_ctx(), role, None))
    run(service.update_custom_role(_ctx(), role, STAMP, permissions=frozenset({"role.view"})))
    run(service.delete_custom_role(_ctx(), role, STAMP))
    assert roles.asked == [("update", role, STAMP), ("delete", role, STAMP)]


class _Settings:
    def __init__(self) -> None:
        self.kept = {"locale.default": "ar", "made.up.api_key": "not for export"}

    async def get_settings(self, ctx, scope, scope_id=None):
        return dict(self.kept)


class _Changer:
    def __init__(self, settings) -> None:
        self.settings, self.changed = settings, []

    async def change(self, ctx, key, value, **where):
        self.changed.append(key)
        self.settings.kept[key] = value

    async def change_many(self, ctx, changes):
        for key, value in changes.items():
            await self.change(ctx, key, value)


def test_settings_leave_without_secrets_and_come_back_against_their_version() -> None:
    settings = _Settings()
    changer = _Changer(settings)
    service = SettingsService(settings, None, changer)
    ctx = _ctx("settings.manage", "settings.view")
    exported = run(service.export_settings(ctx))
    assert exported["organisation"] == {"locale.default": "ar"}
    with pytest.raises(RefusedBeforeEffect):
        run(service.import_settings(ctx, {"organisation": {"locale.default": "en"}}, "stale"))
    with pytest.raises(RefusedBeforeEffect):
        run(service.import_settings(ctx, {"organisation": {"made.up.token": "x"}}, exported["version"]))
    assert run(service.import_settings(
        ctx, {"organisation": {"locale.default": "en"}}, exported["version"])) == 1
    assert changer.changed == ["locale.default"]


class _Orgs:
    def __init__(self) -> None:
        self.asked: list = []

    async def update_workspace(self, ctx, workspace_id, changes, version=None):
        self.asked.append((dict(changes), version))


def test_a_workspace_change_names_its_version_and_only_known_fields() -> None:
    orgs = _Orgs()
    service = OrgService(orgs, None)
    ctx = _ctx("workspace.manage")
    with pytest.raises(RefusedBeforeEffect):
        run(service.update_workspace(ctx, uuid4(), STAMP, {"status": "active"}))
    with pytest.raises(RefusedBeforeEffect):
        run(service.update_workspace(ctx, uuid4(), None, {"name": "A"}))
    run(service.update_workspace(ctx, uuid4(), STAMP, {"name": "A"}))
    assert orgs.asked == [({"name": "A"}, STAMP)]


def test_a_subject_policy_needs_the_right_and_a_workspace() -> None:
    service = SubjectPolicyService(None, None)
    with pytest.raises(NotPermitted):
        run(service.save_policy(_ctx(), None))
    with pytest.raises(RefusedBeforeEffect):
        run(service.save_policy(_ctx("moderation.manage"), None))
