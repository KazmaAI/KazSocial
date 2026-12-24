"""The organisation's tree (ministries, departments, teams) and its workspaces."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import OrgUnitId, WorkspaceId
from kazsocial.modules.tenancy.ports import OrgStore, OrgUnit, OrgUnitKind, SettingsStore, Workspace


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
        not_wired("tenancy.workspaces.create")

    async def clone_workspace(self, ctx: Context, source_id: WorkspaceId, name: str) -> Workspace:
        """Create a workspace from another one's settings, policies and templates (no data, no accounts)."""
        not_wired("tenancy.workspaces.clone")

    async def archive_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        """Archive a workspace: it stays readable and nothing in it posts."""
        not_wired("tenancy.workspaces.archive")

    async def restore_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> Workspace:
        """Bring an archived workspace back."""
        not_wired("tenancy.workspaces.restore")

    async def delete_workspace(self, ctx: Context, workspace_id: WorkspaceId) -> None:
        """Delete an archived workspace under the retention rules."""
        not_wired("tenancy.workspaces.delete")
