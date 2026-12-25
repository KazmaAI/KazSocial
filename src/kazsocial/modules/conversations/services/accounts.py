"""Connect, renew, list and disconnect an organisation's accounts on any network.

Each network's adapter does the platform's part and keeps the secrets in the
vault. This service checks the member's right, writes the audit line and opens
the webhook address. It names no platform.

A right is checked, and a line written, before an adapter changes anything, and
again after. The adapter stores the account in its own transaction.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused
from kazsocial.kernel.ids import MemberId, WorkspaceId
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    ConversationStorePort,
    NetworkId,
    NetworkOffer,
    require_open,
)

logger = logging.getLogger(__name__)

_CONNECT = "network_account.connect"
_MANAGE = "network_account.manage"
_CLAIM = {
    "unknown": (
        "The connect request is unknown or over. طلب الربط غير معروف أو منتهٍ.", "unknown"),
    "other_member": (
        "Another member started this sign-in. بدأ عضو آخر تسجيل الدخول هذا.", "other_member"),
    "other_session": (
        "Finish this sign-in in the browser session that started it. "
        "أتمم تسجيل الدخول في جلسة المتصفح التي بدأته.",
        "other_session"),
    "used": (
        "This sign-in was already used. استُخدم تسجيل الدخول هذا من قبل.", "used"),
    "expired": (
        "This sign-in has expired. انتهت صلاحية تسجيل الدخول هذا.", "expired"),
}


@dataclass(frozen=True, slots=True)
class Connected:
    """What the member is shown once. Neither is stored readable or shown again."""

    account: ConnectedAccount
    webhook_address: str = field(default="", repr=False)
    #: The word to type beside the address, when this connection made one.
    verify_word: str = field(default="", repr=False)


class AccountConnectService:
    """``networks`` answers ``network(id)`` and ``intake(id)``; ``open_webhook``
    is the runtime's, ``(ctx, account_id) -> address``."""

    def __init__(
        self,
        networks,
        store: ConversationStorePort,
        open_webhook: Callable[[Context, ConnectedAccountId], Awaitable[str]],
        connected: Callable[[Context, ConnectedAccountId], Awaitable[None]] | None = None,
        attempts=None,
    ) -> None:
        self.networks = networks
        self.store = store
        self.open_webhook = open_webhook
        #: Told of each account that connects; composition makes its first flows there.
        self.connected = connected
        #: Binds a sign-in state to the member and the browser session. None: no browser.
        self.attempts = attempts

    async def offered(self, ctx: Context) -> tuple[NetworkOffer, ...]:
        """The networks the organisation can use, from what each module declares."""
        return tuple([
            NetworkOffer(network, title, form)
            for network, module, title, form in self.networks.offered()
            if await self.store.network_open(ctx, module)
        ])

    async def start(
        self, ctx: Context, network_id: NetworkId, workspace_id: WorkspaceId, redirect_uri: str,
        *, session_id=None,
    ) -> ConnectStart:
        """The platform's sign-in page, for a network that has one."""
        adapter = self.networks.network(network_id)
        await self._note(ctx, _CONNECT, workspace_id, None, "account.connect_started")
        begun = await adapter.start_connect(ctx, workspace_id, redirect_uri)
        await self._remember(ctx, begun, session_id)
        return begun

    async def finish(
        self, ctx: Context, network_id: NetworkId, workspace_id: WorkspaceId, state: str, code: str,
        *, session_id=None,
    ) -> Connected:
        """After the sign-in page. A new account gets its webhook address.

        From a browser, only the member and the session that began it, once,
        before it expires. Anything else stores nothing.
        """
        if session_id is not None:
            await self._claimed(ctx, state, session_id)
        adapter = self.networks.network(network_id)
        await self._note(ctx, _CONNECT, workspace_id, None, "account.connect_finishing")
        before = {a.id for a in await self.store.accounts(ctx, None, network_id)}
        account = await adapter.finish_connect(ctx, state, code)
        new = account.id not in before
        if account.workspace_id != workspace_id:
            # Started for another workspace, where this member's right was not checked.
            if new:
                await adapter.disconnect(ctx, account.id)
            raise PolicyRefused(
                "That sign-in was started for another workspace. بدأ هذا الدخول لمساحة أخرى.",
                policy_id="conversations.account.workspace")
        address = await self._address(ctx, adapter, network_id, account.id) if new else ""
        await self._note(ctx, _CONNECT, workspace_id, account.id, "account.connected")
        await self._tell(ctx, account.id)
        return Connected(account, address)

    async def connect_with_keys(
        self, ctx: Context, network_id: NetworkId, workspace_id: WorkspaceId,
        keys: Mapping[str, str],
    ) -> Connected:
        """For a network with no sign-in page. The verify word is made here."""
        adapter = self.networks.network(network_id)
        await self._note(ctx, _CONNECT, workspace_id, None, "account.connect_started")
        number = str(keys.get("external_id") or "").strip()
        if any(a.external_id == number and not a.closed
               and a.status is not AccountStatus.DISCONNECTED
               for a in await self.store.accounts(ctx, None, network_id)):
            raise ConfigError(
                "That account is connected already. هذا الحساب مربوط بالفعل.")
        word = secrets.token_urlsafe(24)
        account = await adapter.connect_with_keys(
            ctx, workspace_id, {**keys, "verify_token": word})
        address = await self._address(ctx, adapter, network_id, account.id)
        await self._note(ctx, _CONNECT, workspace_id, account.id, "account.connected")
        await self._tell(ctx, account.id)
        return Connected(account, address, word if address else "")

    async def _tell(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        if self.connected is not None:
            await self.connected(ctx, account_id)

    async def _remember(self, ctx: Context, begun: ConnectStart, session_id) -> None:
        """Keep who began this sign-in. No browser: nothing extra is kept."""
        if session_id is None:
            return
        if self.attempts is None or ctx.actor.kind is not ActorKind.MEMBER or not begun.state:
            raise ConfigError(
                "This sign-in cannot be finished from the browser. "
                "لا يمكن إتمام تسجيل الدخول هذا من المتصفح.")
        await self.attempts.begin(
            ctx, begun.state, ctx.actor.id, session_id, begun.expires_at)

    async def _claimed(self, ctx: Context, state: str, session_id) -> None:
        if self.attempts is None or ctx.actor.kind is not ActorKind.MEMBER:
            raise ConfigError(
                "This sign-in cannot be finished from the browser. "
                "لا يمكن إتمام تسجيل الدخول هذا من المتصفح.")
        word = await self.attempts.claim(
            ctx, state, ctx.actor.id, session_id, datetime.now(timezone.utc))
        if word != "ok":
            message, name = _CLAIM.get(word, _CLAIM["unknown"])
            raise PolicyRefused(message, policy_id=f"conversations.connect.{name}")

    async def renew(
        self, ctx: Context, account_id: ConnectedAccountId, *, token: str = "",
        redirect_uri: str = "", session_id=None,
    ) -> ConnectStart | None:
        """A new token: given, or through the sign-in page again. Not for a
        connection closed by withdrawn consent, which is connected afresh."""
        account = await self.store.get_account(ctx, account_id)
        require_open(account)
        adapter = self.networks.network(account.network)
        await self._note(ctx, _MANAGE, account.workspace_id, account_id, "account.renewal_started")
        if not token:
            begun = await adapter.start_connect(ctx, account.workspace_id, redirect_uri)
            await self._remember(ctx, begun, session_id)
            return begun
        await adapter.renew_token(ctx, account_id, token)
        await self._note(ctx, _MANAGE, account.workspace_id, account_id, "account.renewed")
        return None

    async def list_accounts(
        self, ctx: Context, workspace_id: WorkspaceId | None = None
    ) -> tuple[ConnectedAccount, ...]:
        """The connected accounts the actor may see; they hold no token. The install's
        own work sees all of them; a key or a program is refused here."""
        if ctx.actor.kind is ActorKind.SYSTEM:
            return await self.store.accounts(ctx, workspace_id, None)
        if ctx.actor.kind is not ActorKind.MEMBER:
            raise NotPermitted("network_account.view")
        return await self.store.accounts(ctx, workspace_id, None, MemberId(ctx.actor.id))

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        """Stop the account and destroy its token."""
        account = await self.store.get_account(ctx, account_id)
        adapter = self.networks.network(account.network)
        where = account.workspace_id
        await self._note(ctx, _MANAGE, where, account_id, "account.disconnect_started")
        await adapter.disconnect(ctx, account_id)
        await self._note(ctx, _MANAGE, where, account_id, "account.disconnected")

    async def _address(self, ctx, adapter, network_id, account_id) -> str:
        """The webhook address of a new account. Without one, nothing is kept."""
        if self.networks.intake(network_id) != "webhook":
            return ""
        try:
            return await self.open_webhook(ctx, account_id)
        except Exception:
            try:
                await adapter.disconnect(ctx, account_id)
            except Exception:
                logger.warning("An account without a webhook address could not be disconnected.")
            raise

    async def _note(self, ctx, permission, workspace_id, account_id, action) -> None:
        await self.store.note_account_action(ctx, permission, workspace_id, account_id, action)
