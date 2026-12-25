"""The organisation's tree (ministries, departments, teams) and its workspaces."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, RefusedBeforeEffect, not_wired
from kazsocial.kernel.ids import MemberId, OrgUnitId, WorkspaceId
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.modules.tenancy.ports import (
    OrgStore,
    OrgUnit,
    OrgUnitKind,
    SettingsStore,
    Workspace,
    WorkspaceContent,
)


_CHANGEABLE = frozenset({"name", "name_ar", "default_locale", "timezone"})


def _viewer(ctx: Context, permission: str) -> MemberId | None:
    """The member whose sight limits a list. The install's own work sees all of it;
    a key or a program is refused here."""
    if ctx.actor.kind is ActorKind.SYSTEM:
        return None
    if ctx.actor.kind is not ActorKind.MEMBER:
        raise NotPermitted(permission)
    return MemberId(ctx.actor.id)


class OrgService:
    """Shapes the organisation's tree and its workspaces."""

    def __init__(self, orgs: OrgStore, settings: SettingsStore) -> None:
        self.orgs = orgs
        self.settings = settings

    async def add_unit(
        self,
        ctx: Context,
        name: str,
        kind: OrgUnitKind,
        parent_id: OrgUnitId | None = None,
        name_ar: str = "",
    ) -> OrgUnit:
        """Add a unit (a ministry, a department, a team) to the tree."""
        not_wired("tenancy.org_units.create")

    async def update_unit(self, ctx: Context, unit_id: OrgUnitId, changes: Mapping[str, object]) -> OrgUnit:
        """Rename a unit or change its kind or code."""
        not_wired("tenancy.org_units.update")

    async def move_unit(self, ctx: Context, unit_id: OrgUnitId, parent_id: OrgUnitId | None) -> OrgUnit:
        """Move a unit and everything under it; grants at the unit move with it."""
        not_wired("tenancy.org_units.move")

    async def remove_unit(self, ctx: Context, unit_id: OrgUnitId) -> None:
        """Remove an empty unit."""
        not_wired("tenancy.org_units.delete")

    async def tree(self, ctx: Context) -> tuple[OrgUnit, ...]:
        """The whole tree, parents first."""
        not_wired("tenancy.org_units.tree")

    async def import_tree(self, ctx: Context, rows: tuple[Mapping[str, str], ...]) -> int:
        """Import an organisation chart (a spreadsheet, or the directory's units)."""
        not_wired("tenancy.org_units.import")

    async def create_workspace(
        self, ctx: Context, name: str, org_unit_id: OrgUnitId | None = None, name_ar: str = ""
    ) -> Workspace:
        """Create a workspace."""
        return await self.orgs.create_workspace(
            ctx, name, org_unit_id=org_unit_id, name_ar=name_ar)

    async def update_workspace(
        self, ctx: Context, workspace_id: WorkspaceId, version: datetime,
        changes: Mapping[str, object],
    ) -> Workspace:
        """Change a workspace's names, language or time zone."""
        if version is None:
            raise RefusedBeforeEffect(
                "Name the version you are changing. حدّد الإصدار الذي تغيّره.", reason="version")
        if not changes or set(changes) - _CHANGEABLE:
            raise RefusedBeforeEffect(
                "That cannot be changed here. لا يمكن تغيير ذلك هنا.", reason="workspace_field")
        return await self.orgs.update_workspace(ctx, workspace_id, changes, version)

    async def workspace_version(self, ctx: Context, workspace_id: WorkspaceId) -> datetime:
        """The version a change of this workspace names."""
        return await self.orgs.workspace_version(ctx, workspace_id)

    async def clone_workspace(self, ctx: Context, source_id: WorkspaceId, name: str) -> Workspace:
        """Create a workspace from another one's settings, policies and templates (no data, no accounts)."""
        not_wired("tenancy.workspaces.clone")

    async def archive_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        """Make a workspace read-only and hide it from the list."""
        return await self.orgs.set_archived(ctx, workspace_id, True)

    async def restore_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        """Bring an archived workspace back."""
        return await self.orgs.set_archived(ctx, workspace_id, False)

    async def delete_workspace(self, ctx: Context, workspace_id: WorkspaceId, name: str) -> None:
        """Delete an archived workspace. *name* is its own name, typed again."""
        await self.orgs.delete_workspace(ctx, workspace_id, name)

    async def workspace_contents(
        self, ctx: Context, workspace_id: WorkspaceId
    ) -> tuple[WorkspaceContent, ...]:
        """What to show before deleting: what goes with it, and what stops it."""
        return await self.orgs.workspace_contents(ctx, workspace_id)

    async def list_workspaces(
        self, ctx: Context, page: PageRequest, archived: bool = False
    ) -> PageOf[Workspace]:
        """The workspaces the actor may see; *archived* includes the archived ones."""
        return await self.orgs.list_workspaces(
            ctx, page, archived=archived, viewer=_viewer(ctx, "workspace.view"))
