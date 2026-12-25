"""Connected X accounts: sign-in, tokens, apps, and noticing when X restricts an account."""

from __future__ import annotations

import logging
from datetime import timedelta

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import NotWired, PolicyRefused, RefusedBeforeEffect, not_wired
from kazsocial.kernel.ids import WorkspaceId
from kazsocial.modules.conversations.ports import ConnectedAccountId, ConversationStorePort
from kazsocial.modules.events.ports import OutboxPort
from kazsocial.modules.observability.ports import AlertPort
from kazsocial.modules.security.ports import SecretStorePort
from kazsocial.modules.networks.x.ports import (
    XAccountHealth, XAccountId, XAccountRecord, XAccountRecordsPort, XAccountStatus, XApiPort, XAppId,
    XAppKind, XAppRecord, XAuthCallback, XAuthKind, XAuthorizationStart, XAuthPort, XBotInfo,
    XBotRef, XCapabilityPort,
    XCapabilityReport, XLabelState, XSecretRef, XTokenRecord, XWebhookPort,
)

logger = logging.getLogger(__name__)

_NO_ACCOUNT = "No such account. لا يوجد هذا الحساب."
_ANSWERING = frozenset({"tweet.write", "dm.read", "dm.write"})


class XAccountService:
    """Connects X accounts to workspaces and keeps them usable.

    A workspace may hold several accounts. Each signs its requests through an X developer
    app: the organisation's own, or the installation's shared one.
    """

    def __init__(
        self, auth: XAuthPort, api: XApiPort, records: XAccountRecordsPort, capabilities: XCapabilityPort,
        secrets: SecretStorePort, outbox: OutboxPort, alerts: AlertPort,
        webhooks: XWebhookPort | None = None, conversations: ConversationStorePort | None = None,
    ) -> None:
        self._auth = auth
        self._api = api
        self._records = records
        self._capabilities = capabilities
        self._secrets = secrets
        #: Told of each account that signs in; composition makes its first flows there.
        self.connected = None
        self._outbox = outbox
        self._alerts = alerts
        self._webhooks = webhooks
        self._conversations = conversations

    async def start_connection(
        self, ctx: Context, workspace_id: WorkspaceId, *, kind: XAuthKind = XAuthKind.OAUTH2_USER,
        app_id: XAppId | None = None, scopes: frozenset[str] = frozenset(), redirect_uri: str = "",
    ) -> XAuthorizationStart:
        """Start signing in with X for a workspace; the person is sent to X to approve."""
        if self._auth is None:
            raise NotWired("x.account.connect")
        if kind is not XAuthKind.OAUTH2_USER or app_id is None or not redirect_uri:
            raise PolicyRefused(
                "Name the app and the return address of an OAuth 2.0 sign-in. "
                "حدّد التطبيق وعنوان العودة لتسجيل دخول OAuth 2.0.",
                policy_id="x.account.connect",
            )
        # Without names asked for: reply, and read and answer private messages.
        return await self._auth.oauth2_authorize(
            ctx.in_workspace(workspace_id), app_id, redirect_uri, scopes or _ANSWERING)

    async def complete_connection(self, ctx: Context, callback: XAuthCallback) -> XAccountRecord:
        """Trade X's callback for tokens, store them in the vault and record the account."""
        if self._auth is None or self._records is None:
            raise NotWired("x.account.connect_complete")
        grant = await self._auth.oauth2_exchange(ctx, callback)
        found = await self._records.account_by_x_user(ctx, grant.x_user)
        if found is None:
            raise PolicyRefused(_NO_ACCOUNT, policy_id="x.account.not_found")
        if self.connected is not None:
            await self.connected(ctx, found.id)
        return found

    async def connect_with_keys(
        self, ctx: Context, workspace_id: WorkspaceId, app_id: XAppId, access_ref: XSecretRef,
        secret_ref: XSecretRef,
    ) -> XAccountRecord:
        """Use OAuth 1.0a keys from the developer portal, already placed in the vault."""
        not_wired("x.account.connect_keys")

    async def expire_sign_ins(self, ctx: Context) -> int:
        """Close sign-in attempts past their time and erase their vault entries; the number closed."""
        not_wired("x.account.connect_expire")

    async def disconnect(
        self, ctx: Context, account_id: XAccountId, revoke: bool = True,
    ) -> dict[str, str]:
        """Close the account here, remove its subscription and its route, revoke at X.

        It is closed before X is asked and again after, so nothing waiting can
        be sent whatever X answers. ``revocation`` is ``revoked``, ``refused``,
        ``unknown``, ``nothing_to_revoke`` or ``not_asked``; ``subscription`` is
        ``removed`` or ``not_removed``. An unknown revocation is not tried again
        here: the tokens stay in the vault so that a person can ask once more.
        """
        if self._auth is None or self._records is None:
            raise NotWired("x.account.disconnect")
        if await self._records.get_account(ctx, account_id) is None:
            raise PolicyRefused(_NO_ACCOUNT, policy_id="x.account.not_found")
        subscription = await self._unsubscribe(ctx, account_id)
        await self._records.set_account_status(ctx, account_id, XAccountStatus.DISCONNECTED)
        revocation = "not_asked"
        if revoke and await self._records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER) is None:
            revocation = "nothing_to_revoke"
        elif revoke:
            try:
                await self._auth.oauth2_revoke(ctx, account_id)
                revocation = "revoked"
            except RefusedBeforeEffect:
                revocation = "refused"
            except Exception as exc:  # the account is closed here all the same
                logger.warning("A revocation at X was not confirmed: %s", type(exc).__name__)
                revocation = "unknown"
            finally:
                # The revocation marks "sign in again": closed stays closed.
                await self._records.set_account_status(
                    ctx, account_id, XAccountStatus.DISCONNECTED)
        return {"revocation": revocation, "subscription": subscription}

    async def _unsubscribe(self, ctx: Context, account_id: XAccountId) -> str:
        if self._webhooks is None or self._conversations is None:
            return "not_removed"
        try:
            shared = await self._conversations.get_account(ctx, ConnectedAccountId(account_id))
            for hook in await self._webhooks.webhooks(ctx, account_id):
                await self._webhooks.unsubscribe_account(ctx, account_id, hook.id, shared.external_id)
        except Exception as exc:  # disconnecting goes on
            logger.warning("A subscription was not removed: %s", type(exc).__name__)
            return "not_removed"
        return "removed"

    async def refresh_tokens(self, ctx: Context, account_id: XAccountId) -> XTokenRecord:
        """Refresh the account's OAuth 2.0 token now.

        The sign-in adapter sends the refresh token once: an unknown outcome asks
        for a new sign-in and is not tried again.
        """
        if self._auth is None or self._records is None:
            raise NotWired("x.account.refresh")
        if await self._records.get_account(ctx, account_id) is None:
            raise PolicyRefused(_NO_ACCOUNT, policy_id="x.account.not_found")
        await self._auth.oauth2_refresh(ctx, account_id)
        return await self._records.current_token(ctx, account_id, XAuthKind.OAUTH2_USER)

    async def refresh_due(self, ctx: Context, *, within: timedelta = timedelta(minutes=15)) -> int:
        """Refresh every token that runs out within *within*; the number refreshed."""
        not_wired("x.account.refresh_due")

    async def accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None,
    ) -> tuple[XAccountRecord, ...]:
        """Accounts of a workspace, or of the whole organisation."""
        if self._records is None:
            raise NotWired("x.account.list")
        return await self._records.list_accounts(ctx, workspace_id)

    async def account(self, ctx: Context, account_id: XAccountId) -> XAccountRecord:
        """One account."""
        if self._records is None:
            raise NotWired("x.account.get")
        found = await self._records.get_account(ctx, account_id)
        if found is None:
            raise PolicyRefused(_NO_ACCOUNT, policy_id="x.account.not_found")
        return found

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
        if self._records is None:
            raise NotWired("x.account.app.own")
        if app.kind is not XAppKind.OWN or not app.client_id or not app.callback_urls:
            raise PolicyRefused(
                "Name the app's client id and return address. حدّد معرّف عميل التطبيق وعنوان العودة.",
                policy_id="x.account.app.own")
        await self._records.save_app(ctx, app)
        return app.id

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
