"""Connected X accounts: sign-in, tokens, apps, and noticing when X restricts an account."""

from __future__ import annotations

from datetime import timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.observability.ports import AlertPort
from kazsocial.modules.security.ports import SecretStorePort
from kazsocial.modules.networks.x.ports import (
    XAccountHealth, XAccountId, XAccountRecord, XAccountRecordsPort, XAccountStatus, XApiPort, XAppId,
    XAppRecord, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort, XBotInfo, XBotRef, XCapabilityPort,
    XCapabilityReport, XLabelState, XSecretRef, XTokenRecord,
)


class XAccountService:
    """Connects X accounts to workspaces and keeps them usable.

    A workspace may hold several accounts. Each signs its requests through an X developer
    app: the organisation's own, or the installation's shared one.
    """

    def __init__(
        self, auth: XAuthPort, api: XApiPort, records: XAccountRecordsPort, capabilities: XCapabilityPort,
        secrets: SecretStorePort, outbox: OutboxPort, alerts: AlertPort,
    ) -> None:
        self._auth = auth
        self._api = api
        self._records = records
        self._capabilities = capabilities
        self._secrets = secrets
        self._outbox = outbox
        self._alerts = alerts

    async def start_connection(
        self, ctx: Context, workspace_id: WorkspaceId, *, kind: XAuthKind = XAuthKind.OAUTH2_USER,
        app_id: XAppId | None = None, scopes: frozenset[str] = frozenset(),
    ) -> XAuthorizationStart:
        """Start signing in with X for a workspace; the person is sent to X to approve."""
        not_wired("x.account.connect")

    async def complete_connection(self, ctx: Context, callback: XAuthCallback) -> XAccountRecord:
        """Trade X's callback for tokens, store them in the vault and record the account."""
        not_wired("x.account.connect_complete")

    async def connect_with_keys(
        self, ctx: Context, workspace_id: WorkspaceId, app_id: XAppId, access_ref: XSecretRef,
        secret_ref: XSecretRef,
    ) -> XAccountRecord:
        """Use OAuth 1.0a keys from the developer portal, already placed in the vault."""
        not_wired("x.account.connect_keys")

    async def expire_sign_ins(self, ctx: Context) -> int:
        """Close sign-in attempts past their time and erase their vault entries; the number closed."""
        not_wired("x.account.connect_expire")

    async def disconnect(self, ctx: Context, account_id: XAccountId, *, revoke: bool = True) -> None:
        """Stop all work for the account, revoke its tokens at X and erase them from the vault."""
        not_wired("x.account.disconnect")

    async def refresh_tokens(self, ctx: Context, account_id: XAccountId) -> XTokenRecord:
        """Refresh the account's OAuth 2.0 token now."""
        not_wired("x.account.refresh")

    async def refresh_due(self, ctx: Context, *, within: timedelta = timedelta(minutes=15)) -> int:
        """Refresh every token that runs out within *within*; the number refreshed."""
        not_wired("x.account.refresh_due")

    async def accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
    ) -> tuple[XAccountRecord, ...]:
        """Accounts of a workspace, or of the whole organisation."""
        not_wired("x.account.list")

    async def account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord:
        """One account."""
        not_wired("x.account.get")

    async def move_to_workspace(
        self, ctx: Context, account_id: XAccountId, workspace_id: WorkspaceId,
    ) -> None:
        """Move an account, its drafts and its schedule to another workspace."""
        not_wired("x.account.move")

    async def set_default(self, ctx: Context, workspace_id: WorkspaceId, account_id: XAccountId) -> None:
        """The account a chat command uses when it names none."""
        not_wired("x.account.default")

    async def register_own_app(self, ctx: Context, app: XAppRecord) -> XAppId:
        """Record the organisation's own app; its keys are vault references."""
        not_wired("x.account.app.own")

    async def use_shared_app(self, ctx: Context, workspace_id: WorkspaceId) -> XAppId:
        """Let the workspace sign in through the installation's shared app."""
        not_wired("x.account.app.shared")

    async def rotate_app_credentials(
        self, ctx: Context, app_id: XAppId, *, consumer_key_ref: XSecretRef | None = None,
        consumer_secret_ref: XSecretRef | None = None, client_secret_ref: XSecretRef | None = None,
    ) -> None:
        """Point the app at new keys in the vault, then prove them with a cheap call."""
        not_wired("x.account.app.rotate")

    async def remove_app(self, ctx: Context, app_id: XAppId) -> None:
        """Remove an app that no account uses any more."""
        not_wired("x.account.app.remove")

    async def alert_expiring_tokens(self, ctx: Context) -> tuple[XAccountId, ...]:
        """Alert the account's owners about tokens that cannot be refreshed and will expire."""
        not_wired("x.account.token_expiry_alert")

    async def detect_restrictions(self, ctx: Context, account_id: XAccountId) -> XAccountStatus:
        """Read X's errors and the account's state, and stop work when X has restricted it."""
        not_wired("x.account.restriction_detection")

    async def check_automated_label(self, ctx: Context, account_id: XAccountId) -> XLabelState:
        """Whether X shows the account as automated, as X's rules require of an automated account."""
        not_wired("x.account.automated_label_check")

    async def verify_identity(self, ctx: Context, account_id: XAccountId) -> bool:
        """Refuse to post when the tokens now belong to another X user than the one connected."""
        not_wired("x.account.identity_check")

    async def health(self, ctx: Context, account_id: XAccountId) -> XAccountHealth:
        """Token expiry, the last good call, intake lag and open problems."""
        not_wired("x.account.health")

    async def probe_capabilities(self, ctx: Context, account_id: XAccountId) -> XCapabilityReport:
        """Probe the account's plan and keep the report."""
        not_wired("x.account.probe")

    async def on_access_revoked(self, ctx: Context, account_id: XAccountId) -> None:
        """The user revoked the app on X: mark the account, stop its work and alert its owners."""
        not_wired("x.account.revoked_by_user")

    async def bots(self, ctx: Context, account_id: XAccountId) -> tuple[XBotInfo, ...]:
        """Bot accounts of the developer account."""
        not_wired("x.account.bots.list")

    async def create_bot(
        self, ctx: Context, account_id: XAccountId, handle: str, display_name: str,
    ) -> XAccountRecord:
        """Create a bot account through X's Bots API and connect it."""
        not_wired("x.account.bots.create")

    async def rotate_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> None:
        """Rotate a bot's token into the vault."""
        not_wired("x.account.bots.rotate_token")

    async def revoke_bot_token(self, ctx: Context, account_id: XAccountId, bot: XBotRef) -> None:
        """Revoke a bot's token at X."""
        not_wired("x.account.bots.revoke_token")
