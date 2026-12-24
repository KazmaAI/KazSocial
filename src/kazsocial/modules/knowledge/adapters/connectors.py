"""Places documents are synced from.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.knowledge.ports import (
    ConnectorPage, FetchedItem, KnowledgeConnectorPort, KnowledgeSource,
)
from kazsocial.modules.models.ports import ProviderHealth


class SharePointConnector(Adapter, KnowledgeConnectorPort):
    """SharePoint and OneDrive. Stub: every method raises NotWired.

    Microsoft Graph drives and delta queries.
    """

    option_id = "knowledge.connector.sharepoint"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class GoogleDriveConnector(Adapter, KnowledgeConnectorPort):
    """Google Drive. Stub: every method raises NotWired.

    The Google Drive API v3 changes feed; Docs exported as DOCX.
    """

    option_id = "knowledge.connector.google_drive"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class ConfluenceConnector(Adapter, KnowledgeConnectorPort):
    """Confluence. Stub: every method raises NotWired.

    The Confluence Cloud REST API v2 or Data Center REST API.
    """

    option_id = "knowledge.connector.confluence"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class NotionConnector(Adapter, KnowledgeConnectorPort):
    """Notion. Stub: every method raises NotWired.

    The Notion API (pages and databases shared with the integration).
    """

    option_id = "knowledge.connector.notion"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class S3Connector(Adapter, KnowledgeConnectorPort):
    """S3 folder. Stub: every method raises NotWired.

    Any S3-compatible bucket and prefix (AWS, MinIO, Ceph).
    """

    option_id = "knowledge.connector.s3"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class AzureBlobConnector(Adapter, KnowledgeConnectorPort):
    """Azure Blob Storage. Stub: every method raises NotWired.

    Azure Blob Storage containers.
    """

    option_id = "knowledge.connector.azure_blob"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class GcsConnector(Adapter, KnowledgeConnectorPort):
    """Google Cloud Storage. Stub: every method raises NotWired.

    Google Cloud Storage buckets.
    """

    option_id = "knowledge.connector.google_cloud_storage"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class DropboxConnector(Adapter, KnowledgeConnectorPort):
    """Dropbox. Stub: every method raises NotWired.

    The Dropbox API v2 list_folder and its cursor.
    """

    option_id = "knowledge.connector.dropbox"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class BoxConnector(Adapter, KnowledgeConnectorPort):
    """Box. Stub: every method raises NotWired.

    The Box API events and folders.
    """

    option_id = "knowledge.connector.box"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class ZendeskGuideConnector(Adapter, KnowledgeConnectorPort):
    """Zendesk help centre. Stub: every method raises NotWired.

    The Zendesk Help Center API (articles in every locale).
    """

    option_id = "knowledge.connector.zendesk_guide"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class FreshdeskSolutionsConnector(Adapter, KnowledgeConnectorPort):
    """Freshdesk solutions. Stub: every method raises NotWired.

    The Freshdesk solutions API.
    """

    option_id = "knowledge.connector.freshdesk_solutions"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class ServiceNowKbConnector(Adapter, KnowledgeConnectorPort):
    """ServiceNow knowledge base. Stub: every method raises NotWired.

    The ServiceNow Knowledge Management API.
    """

    option_id = "knowledge.connector.servicenow_kb"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class GitHubConnector(Adapter, KnowledgeConnectorPort):
    """GitHub repository. Stub: every method raises NotWired.

    The GitHub REST API contents and commits of a repository's docs.
    """

    option_id = "knowledge.connector.github"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class FolderConnector(Adapter, KnowledgeConnectorPort):
    """Server folder. Stub: every method raises NotWired.

    A folder mounted into the container, for offline installs; read only, inside the allowed roots.
    """

    option_id = "knowledge.connector.folder"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()


class RssConnector(Adapter, KnowledgeConnectorPort):
    """News feed. Stub: every method raises NotWired.

    RSS and Atom feeds (the organisation's press releases), through the pinned fetch.
    """

    option_id = "knowledge.connector.rss"

    async def check_access(self, ctx: Context, source: KnowledgeSource) -> ProviderHealth:
        self._not_wired()

    async def list_changes(self, ctx: Context, source: KnowledgeSource, cursor: str | None) -> ConnectorPage:
        self._not_wired()

    async def fetch_item(self, ctx: Context, source: KnowledgeSource, item_id: str) -> FetchedItem:
        self._not_wired()
