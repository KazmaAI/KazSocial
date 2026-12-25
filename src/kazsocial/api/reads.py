"""What the web API reads from stores, each read behind its own right check."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import NotPermitted, NotWired


@dataclass(frozen=True)
class Reads:
    #: ``(ctx, member_id, permission, workspace_id) -> bool``
    may: object
    members: object = None
    channel_store: object = None
    conversations: object = None
    #: ``DraftService``: the only way the words of a draft are read.
    drafts: object = None

    async def _require(self, ctx: Context, permission: str, workspace_id=None) -> None:
        if ctx.actor.kind is not ActorKind.MEMBER or not await self.may(
            ctx, ctx.actor.id, permission, workspace_id,
        ):
            raise NotPermitted(permission)

    async def of(self, ctx: Context, permission: str, ask, *args, **kwargs):
        """``await ask(ctx, ...)`` for a member who holds *permission*."""
        await self._require(ctx, permission)
        return await ask(ctx, *args, **kwargs)

    async def members_page(self, ctx: Context, page):
        await self._require(ctx, "member.view")
        return await self.members.list_members(ctx, page)

    async def member(self, ctx: Context, member_id):
        await self._require(ctx, "member.view")
        return await self.members.get_member(ctx, member_id)

    async def invitations_page(self, ctx: Context, page):
        await self._require(ctx, "member.view")
        return await self.members.list_invitations(ctx, page)

    async def connections(self, ctx: Context):
        await self._require(ctx, "channel.view")
        return await self.channel_store.list_connections(ctx)

    async def connection(self, ctx: Context, connection_id):
        await self._require(ctx, "channel.view")
        return await self.channel_store.get_connection(ctx, connection_id)

    async def draft_head(self, ctx: Context, draft_id):
        """The draft without words, by the right over its account's workspace."""
        found = await self.conversations.get_draft(ctx, draft_id)
        account = await self.conversations.get_account(ctx, found.account_id)
        await self._require(ctx, "draft.view", account.workspace_id)
        return found

    async def draft(self, ctx: Context, draft_id):
        """The draft and its versions. The service asks ``dm.view`` of a private one
        and writes the audit line of its reading."""
        found = await self.draft_head(ctx, draft_id)
        if self.drafts is None:
            raise NotWired("conversations.draft.versions")
        return found, await self.drafts.versions(ctx, found.id)

    async def account(self, ctx: Context, account_id):
        """The account as every network's list shows it: its handle, name and state."""
        await self._require(ctx, "network_account.view")
        return await self.conversations.get_account(ctx, account_id)
