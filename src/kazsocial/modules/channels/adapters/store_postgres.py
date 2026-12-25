"""Postgres stores of the channels area: connections, the message log, members' links and the outbox."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import MemberId, TenantId, new_id
from kazsocial.kernel.paging import PageOf, PageRequest
from kazsocial.kernel.base import Adapter
from kazsocial.modules.storage.ports import RouteKind
from kazsocial.modules.channels.ports import (
    ChannelConnection,
    ChannelConnectionId,
    ChannelKind,
    ChannelLink,
    ChannelLinkId,
    ChannelLinkStore,
    ChannelMessageId,
    ChannelOutbox,
    ChannelStore,
    ChatType,
    DeliveryReceipt,
    DeliveryState,
    IncomingMessage,
    LinkCode,
    LinkStatus,
    MessageKind,
    OutboxId,
    OutboxItem,
    Button,
    ButtonStyle,
    OutgoingCard,
    OutgoingMessage,
    TextFormat,
)


#: The columns of channel_connections that make a ChannelConnection.
CONNECTION_COLUMNS = (
    "id, tenant_id, workspace_id, kind, adapter, name, bot_token_ref_id, "
    "signing_secret_ref_id, app_id, status, webhook_path_hash, settings, "
    "mention_gated, groups_allowed, linked_only, default_locale, extra_secret_refs"
)

#: Secret names with their own column. Every other name is kept in extra_secret_refs.
_OWN_REFS = ("bot_token", "webhook_secret")


def connection_from_row(row) -> ChannelConnection:
    """One stored connection, read the one way every caller reads it."""
    refs = {}
    if row["bot_token_ref_id"]:
        refs["bot_token"] = f"secret://{row['bot_token_ref_id']}"
    if row["signing_secret_ref_id"]:
        refs["webhook_secret"] = f"secret://{row['signing_secret_ref_id']}"
    for name, uri in dict(row["extra_secret_refs"] or {}).items():
        refs[str(name)] = str(uri)
    return ChannelConnection(
        id=ChannelConnectionId(row["id"]), kind=str(row["kind"]),
        name=str(row["name"]), adapter=str(row["adapter"] or row["kind"]),
        workspace_id=row["workspace_id"], bot_identity=str(row["app_id"] or ""),
        settings=dict(row["settings"] or {}), secret_refs=refs,
        mention_gated=bool(row["mention_gated"]),
        groups_allowed=bool(row["groups_allowed"]),
        linked_only=bool(row["linked_only"]),
        enabled=str(row["status"]) == "active",
        default_locale=Locale(str(row["default_locale"] or "en")),
    )


class PostgresChannelStore(Adapter, ChannelStore):
    """Chat-app connections and the message log, in channel_connections and channel_messages.

    A secret reference is a ``secret://<uuid>``: only the reference is stored,
    never the secret. Every declared field is stored: the adapter option id,
    the settings, the routing flags, the locale and every named reference.
    """

    option_id = "channel.store.postgres"

    _COLUMNS = CONNECTION_COLUMNS

    @staticmethod
    def _ref_ids(connection: ChannelConnection) -> tuple[object, object, dict[str, str]]:
        """The two own references' ids and every other reference, each checked to be one."""
        from kazsocial.modules.security.ports import parse_secret_uri

        own: dict[str, object] = {}
        extra: dict[str, str] = {}
        for name, uri in connection.secret_refs.items():
            if not isinstance(uri, str) or not uri:
                raise ConfigError(
                    "A secret reference must be a secret:// uri. "
                    "مرجع السر يجب أن يكون عنوان secret://.",
                )
            parsed = parse_secret_uri(uri)
            if name in _OWN_REFS:
                own[name] = parsed.id
            else:
                extra[str(name)] = uri
        return own.get("bot_token"), own.get("webhook_secret"), extra

    @classmethod
    def _connection(cls, row) -> ChannelConnection:
        return connection_from_row(row)

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError(
                "The channel store needs a database. متجر القنوات يحتاج قاعدة بيانات.",
            )
        return database

    @staticmethod
    def _webhook_key(connection: ChannelConnection) -> str:
        """The key the caller gave, in its field or its settings. "" when none."""
        given = connection.settings.get("webhook_key") or ""
        if given and not isinstance(given, str):
            raise ConfigError(
                "A webhook key is text. مفتاح خطاف الويب نص.",
            )
        return given

    @staticmethod
    def _digest(key: str) -> bytes:
        return hashlib.sha256(key.encode()).digest()

    def _routes(self):
        routes = self.config.get("routes")
        if routes is None:
            raise ConfigError(
                "The channel store needs the tenant routes that bind a webhook key. "
                "متجر القنوات يحتاج توجيه الجهات لربط مفتاح خطاف الويب.",
            )
        return routes

    async def create_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        token, hook, extra = self._ref_ids(connection)
        key = self._webhook_key(connection) or secrets.token_urlsafe(32)
        digest = self._digest(key)
        settings = {k: v for k, v in connection.settings.items() if k != "webhook_key"}
        routes = self._routes()

        async def work(session):
            await session.execute(
                "insert into channel_connections "
                "(id, tenant_id, workspace_id, kind, adapter, name, bot_token_ref_id, "
                "signing_secret_ref_id, app_id, status, settings, mention_gated, "
                "groups_allowed, linked_only, default_locale, extra_secret_refs, "
                "webhook_path_hash) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    connection.id, ctx.tenant_id, connection.workspace_id, connection.kind,
                    connection.adapter, connection.name, token, hook,
                    connection.bot_identity or None,
                    "active" if connection.enabled else "disabled",
                    json.dumps(dict(settings)), connection.mention_gated,
                    connection.groups_allowed, connection.linked_only,
                    str(connection.default_locale), json.dumps(extra), digest,
                ),
            )
            await routes.add(ctx, RouteKind.CHANNEL_WEBHOOK, digest.hex())
            return await self._one(session, ctx, connection.id)

        saved = await self._database().transaction(ctx, work)
        # The raw key is returned once, in settings. Only its digest is stored.
        return replace(saved, settings={**saved.settings, "webhook_key": key})

    async def update_connection(self, ctx: Context, connection: ChannelConnection) -> ChannelConnection:
        token, hook, extra = self._ref_ids(connection)
        settings = {k: v for k, v in connection.settings.items() if k != "webhook_key"}
        given = self._webhook_key(connection)

        async def work(session):
            old = await session.fetch_one(
                "select webhook_path_hash from channel_connections "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, connection.id),
            )
            digest = None if old is None else old["webhook_path_hash"]
            if given:
                wanted = self._digest(given)
                if wanted != digest:
                    routes = self._routes()
                    if digest is not None:
                        await routes.remove(ctx, RouteKind.CHANNEL_WEBHOOK, bytes(digest).hex())
                    await routes.add(ctx, RouteKind.CHANNEL_WEBHOOK, wanted.hex())
                    digest = wanted
            await session.execute(
                "update channel_connections set workspace_id = %s, adapter = %s, name = %s, "
                "bot_token_ref_id = %s, signing_secret_ref_id = %s, app_id = %s, "
                "status = %s, settings = %s, mention_gated = %s, groups_allowed = %s, "
                "linked_only = %s, default_locale = %s, extra_secret_refs = %s, "
                "webhook_path_hash = %s where tenant_id = %s and id = %s",
                (
                    connection.workspace_id, connection.adapter, connection.name,
                    token, hook, connection.bot_identity or None,
                    "active" if connection.enabled else "disabled",
                    json.dumps(dict(settings)), connection.mention_gated,
                    connection.groups_allowed, connection.linked_only,
                    str(connection.default_locale), json.dumps(extra), digest,
                    ctx.tenant_id, connection.id,
                ),
            )
            return await self._one(session, ctx, connection.id)

        saved = await self._database().transaction(ctx, work)
        if not given:
            return saved
        return replace(saved, settings={**saved.settings, "webhook_key": given})

    async def delete_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> None:
        async def work(session):
            digest = await session.fetch_value(
                "select webhook_path_hash from channel_connections "
                "where tenant_id = %s and id = %s",
                (ctx.tenant_id, connection_id),
            )
            await session.execute(
                "delete from channel_connections where tenant_id = %s and id = %s",
                (ctx.tenant_id, connection_id),
            )
            if digest is not None:
                await self._routes().remove(
                    ctx, RouteKind.CHANNEL_WEBHOOK, bytes(digest).hex(),
                )

        await self._database().transaction(ctx, work)

    async def record_health(
        self, ctx: Context, connection_id: ChannelConnectionId, error_code: str | None,
    ) -> None:
        """The status is not moved: a failed read must not stop cards and webhooks."""
        async def work(session):
            await session.execute(
                "update channel_connections set last_error_code = %s "
                "where tenant_id = %s and id = %s",
                (error_code, ctx.tenant_id, connection_id),
            )

        await self._database().transaction(ctx, work)

    async def card_messages(self, ctx: Context, request_id) -> tuple:
        """Where a request's cards are: (row id, connection id, chat id, message id)."""
        async def work(session):
            return await session.fetch_all(
                "select id, connection_id, external_chat_id, external_message_id "
                "from channel_messages where tenant_id = %s and approval_request_id = %s "
                "and kind = 'card' and direction = 'outbound' "
                "and external_message_id is not null",
                (ctx.tenant_id, request_id),
            )

        rows = await self._database().transaction(ctx, work)
        return tuple(
            (row["id"], row["connection_id"], str(row["external_chat_id"]),
             str(row["external_message_id"])) for row in rows
        )

    async def claim_streams(self, ctx: Context, adapters, lease_s: float, limit: int):
        """Claim the active connections of *adapters* that may be opened now.

        ``(connection_id, adapter, token, failures)`` each, and the seconds
        until the next one is due, or None when there is none.
        """
        wanted = [str(item) for item in adapters]

        async def work(session):
            for row in await session.fetch_all(
                "select c.id from channel_connections c where c.tenant_id = %s "
                "and c.status = 'active' and c.adapter = any (%s) and not exists ("
                "select 1 from channel_streams s "
                "where s.tenant_id = c.tenant_id and s.connection_id = c.id)",
                (ctx.tenant_id, wanted),
            ):
                await session.execute(
                    "insert into channel_streams (id, tenant_id, connection_id) "
                    "values (%s, %s, %s) on conflict (tenant_id, connection_id) do nothing",
                    (new_id(), ctx.tenant_id, row["id"]),
                )
            due = await session.fetch_all(
                "select s.connection_id, s.failures, c.adapter from channel_streams s "
                "join channel_connections c on c.tenant_id = s.tenant_id and c.id = s.connection_id "
                "where s.tenant_id = %s and c.status = 'active' and c.adapter = any (%s) "
                "and s.next_at <= clock_timestamp() "
                "and (s.claim_expires_at is null or s.claim_expires_at <= clock_timestamp()) "
                "order by s.next_at, s.connection_id limit %s for update of s skip locked",
                (ctx.tenant_id, wanted, int(limit)),
            )
            claimed = []
            for row in due:
                token = new_id()
                await session.execute(
                    "update channel_streams set claim_id = %s, "
                    "claim_expires_at = clock_timestamp() + %s * interval '1 second' "
                    "where tenant_id = %s and connection_id = %s",
                    (token, float(lease_s), ctx.tenant_id, row["connection_id"]),
                )
                claimed.append((row["connection_id"], row["adapter"], token, row["failures"]))
            due_in = await session.fetch_value(
                "select extract(epoch from min(greatest(s.next_at, s.claim_expires_at)) "
                "- clock_timestamp()) from channel_streams s where s.tenant_id = %s",
                (ctx.tenant_id,),
            )
            return tuple(claimed), None if due_in is None else float(due_in)

        return await self._database().transaction(ctx, work)

    async def renew_stream(self, ctx: Context, connection_id, token, lease_s: float) -> bool:
        async def work(session):
            return await session.fetch_value(
                "update channel_streams set "
                "claim_expires_at = clock_timestamp() + %s * interval '1 second' "
                "where tenant_id = %s and connection_id = %s and claim_id = %s returning id",
                (float(lease_s), ctx.tenant_id, connection_id, token),
            ) is not None

        return await self._database().transaction(ctx, work)

    async def finish_stream(
        self, ctx: Context, connection_id, token, delay_s: float, failed: bool,
    ) -> None:
        async def work(session):
            await session.execute(
                "update channel_streams set claim_id = null, claim_expires_at = null, "
                "next_at = clock_timestamp() + %s * interval '1 second', "
                "failures = case when %s then least(failures + 1, 1000) else 0 end "
                "where tenant_id = %s and connection_id = %s and claim_id = %s",
                (float(delay_s), failed, ctx.tenant_id, connection_id, token),
            )

        await self._database().transaction(ctx, work)

    async def stream_cursor(self, ctx: Context, connection_id) -> str | None:
        async def work(session):
            return await session.fetch_value(
                "select cursor from channel_streams where tenant_id = %s and connection_id = %s",
                (ctx.tenant_id, connection_id),
            )

        return await self._database().transaction(ctx, work)

    async def save_stream_cursor(self, ctx: Context, connection_id, cursor: str) -> None:
        async def work(session):
            await session.execute(
                "update channel_streams set cursor = %s "
                "where tenant_id = %s and connection_id = %s",
                (cursor, ctx.tenant_id, connection_id),
            )

        await self._database().transaction(ctx, work)

    async def get_connection(self, ctx: Context, connection_id: ChannelConnectionId) -> ChannelConnection:
        async def work(session):
            return await self._one(session, ctx, connection_id)

        return await self._database().transaction(ctx, work)

    async def list_connections(
        self, ctx: Context, kind: ChannelKind | None = None
    ) -> tuple[ChannelConnection, ...]:
        async def work(session):
            if kind is None:
                rows = await session.fetch_all(
                    f"select {self._COLUMNS} from channel_connections "
                    "where tenant_id = %s order by created_at, id",
                    (ctx.tenant_id,),
                )
            else:
                rows = await session.fetch_all(
                    f"select {self._COLUMNS} from channel_connections "
                    "where tenant_id = %s and kind = %s order by created_at, id",
                    (ctx.tenant_id, str(kind)),
                )
            return tuple(self._connection(row) for row in rows)

        return await self._database().transaction(ctx, work)

    async def route(self, webhook_key: str) -> tuple[TenantId, ChannelConnection] | None:
        """The organisation and connection for a webhook key, or None.

        The key's digest is resolved through ``TenantRoutesPort`` (a global
        table), and the connection is then read bound to that organisation. A
        disabled connection, an organisation that is not active, or a channel
        module or option that is off routes nothing.
        """
        if not isinstance(webhook_key, str) or not webhook_key:
            return None
        digest = self._digest(webhook_key)
        tenant_id = await self._routes().resolve(RouteKind.CHANNEL_WEBHOOK, digest.hex())
        if tenant_id is None:
            return None
        ctx = Context(
            tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id="channel-route",
        )

        async def work(session):
            row = await session.fetch_one(
                f"select {CONNECTION_COLUMNS} from channel_connections "
                "where tenant_id = %s and webhook_path_hash = %s and status = 'active'",
                (tenant_id, digest),
            )
            if row is None:
                return None
            connection = connection_from_row(row)
            from kazsocial.modules.profiles.ports import module_of, operation_open_in

            module_id = module_of(self.config.get("registries"), connection.adapter)
            if module_id is None:
                return None
            if not await operation_open_in(session, ctx, module_id, connection.adapter):
                return None
            return connection

        connection = await self._database().transaction(ctx, work)
        return None if connection is None else (tenant_id, connection)

    async def record_message(
        self, ctx: Context, connection_id: ChannelConnectionId, message: IncomingMessage
    ) -> ChannelMessageId | None:
        """Keep an incoming message. None when this external id was already seen."""

        async def work(session):
            row = await session.fetch_one(
                "insert into channel_messages "
                "(id, tenant_id, connection_id, direction, external_chat_id, "
                "external_message_id, kind, body, callback_data, received_at) "
                "values (%s, %s, %s, 'inbound', %s, %s, %s, %s, %s, %s) "
                "on conflict (tenant_id, connection_id, direction, external_message_id) "
                "do nothing returning id",
                (
                    new_id(), ctx.tenant_id, connection_id, message.chat_id,
                    message.external_id, str(message.kind), message.text or None,
                    message.button_payload, message.received_at,
                ),
            )
            return None if row is None else ChannelMessageId(row["id"])

        return await self._database().transaction(ctx, work)

    async def history(
        self, ctx: Context, connection_id: ChannelConnectionId, chat_id: str, page: PageRequest
    ) -> PageOf[IncomingMessage]:
        """This connection's events for one chat, newest first, one page at a time.

        The log keeps the kind, the ids and the time, but not the sender, the
        chat type or a readable copy of the text. Each record is therefore
        half filled on purpose: an empty sender, a direct chat (the kind the
        desk writes to) and no text. A stored body, a button payload and a
        secret never come back from here.
        """
        offset = int(page.cursor or 0)

        async def work(session):
            rows = await session.fetch_all(
                "select id, external_chat_id, external_message_id, kind, "
                "received_at, created_at from channel_messages "
                "where tenant_id = %s and connection_id = %s and external_chat_id = %s "
                "order by coalesce(received_at, created_at) desc, id desc "
                "offset %s limit %s",
                (ctx.tenant_id, connection_id, chat_id, offset, page.limit),
            )
            return tuple(_event(row) for row in rows)

        items = await self._database().transaction(ctx, work)
        nxt = None if len(items) < page.limit else str(offset + page.limit)
        return PageOf(items, nxt)

    async def _one(self, session, ctx: Context, connection_id: ChannelConnectionId) -> ChannelConnection:
        row = await session.fetch_one(
            f"select {self._COLUMNS} from channel_connections "
            "where tenant_id = %s and id = %s",
            (ctx.tenant_id, connection_id),
        )
        if row is None:
            raise ConfigError(
                "The chat connection was not found. لم يُعثر على اتصال الدردشة.",
            )
        return self._connection(row)


#: A sender may try this many codes in one window. The next attempt is refused.
ATTEMPT_LIMIT = 5
#: The longest a code lasts. After that, redeeming it burns it. A channel
#: module may declare a shorter life, never a longer one.
CODE_TTL = timedelta(minutes=15)
#: The end of the setting a channel module declares for a link code's life.
CODE_MINUTES_SUFFIX = ".link.code_minutes"
#: Attempts older than this window are forgotten, and a verified link clears them.
ATTEMPT_WINDOW = timedelta(minutes=15)


class PostgresChannelLinks(Adapter, ChannelLinkStore):
    """Members' chat identities and one-time codes, in channel_links.

    The code is returned once and stored as a digest. A code seen in a group,
    on another connection, after it expired, or a second time, is burned.
    The connection is an argument of ``issue_code``. Config holds the database
    only, never the connection of the call in progress.
    """

    option_id = "channel.links.postgres"

    async def _code_ttl(self, ctx: Context, kind: str) -> timedelta:
        """The code's life: the channel module's declared setting, at most ``CODE_TTL``.

        The setting is the one the module owning ``kind`` declares, whose id
        ends with ``CODE_MINUTES_SUFFIX``. It is read through the organisation's
        settings reader (``SettingReader``), never from the settings table. A
        module that declares none, or a store with no module information,
        keeps ``CODE_TTL``. A declared setting that cannot be read, or that is
        not a positive whole number of minutes, refuses to make a code.
        """
        from kazsocial.kernel.registry import RegistryKind
        from kazsocial.modules.profiles.ports import module_of

        registries = self.config.get("registries")
        module_id = module_of(registries, str(kind))
        if module_id is None:
            return CODE_TTL
        declared = [
            entry.id for entry in getattr(registries, "entries", ())
            if entry.kind is RegistryKind.SETTINGS and entry.module == module_id
            and entry.id.endswith(CODE_MINUTES_SUFFIX)
        ]
        if not declared:
            return CODE_TTL
        if len(declared) > 1:
            raise ConfigError(
                "The channel module declares more than one link-code lifetime. "
                "وحدة القناة تعلن أكثر من مدة لرمز الربط.",
            )
        reader = self.config.get("settings")
        if reader is None:
            raise ConfigError(
                "The link-code lifetime is declared but cannot be read here. "
                "مدة رمز الربط معلنة لكن لا يمكن قراءتها هنا.",
            )
        value = await reader.value(ctx, declared[0])  # type: ignore[attr-defined]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ConfigError(
                "The link-code lifetime is not a positive whole number of minutes. "
                "مدة رمز الربط ليست عددا صحيحا موجبا من الدقائق.",
            )
        return min(timedelta(minutes=value), CODE_TTL)

    async def issue_code(
        self, ctx: Context, member_id: MemberId, kind: str, connection_id: ChannelConnectionId,
    ) -> LinkCode:
        if connection_id is None or not kind:
            raise ConfigError("The link store has no connection. متجر الربط بلا اتصال.")
        code = secrets.token_hex(4)
        digest = hashlib.sha256(code.encode()).digest()
        link_id = new_id()

        async def work(session):
            expires = datetime.now(timezone.utc) + await self._code_ttl(ctx, kind)
            await session.execute(
                "update channel_links set revoked_at = now(), verification_code_hash = null "
                "where member_id = %s and connection_id = %s and verified_at is null "
                "and revoked_at is null",
                (member_id, connection_id),
            )
            await session.execute(
                "insert into channel_links (id, tenant_id, member_id, connection_id, "
                "external_user_id, verification_code_hash, code_expires_at) "
                "values (%s, %s, %s, %s, %s, %s, %s)",
                (link_id, ctx.tenant_id, member_id, connection_id, f"pending-{link_id}", digest, expires),
            )
            return expires

        expires = await self._db().transaction(ctx, work)
        return LinkCode(code=code, kind=str(kind), expires_at=expires)

    async def redeem_code(
        self, ctx: Context, connection_id: ChannelConnectionId, code: str,
        chat_user_id: str, chat_type: ChatType, direct_chat_id: str,
    ) -> ChannelLink | None:
        digest = hashlib.sha256(code.strip().encode()).digest()
        async def work(session):
            if chat_type != ChatType.DIRECT:
                # Seen by others: spent, whatever the allowance says, and links
                # nobody. A guess learns nothing from this.
                await session.execute(
                    "update channel_links set verification_code_hash = null, revoked_at = now() "
                    "where verified_at is null and revoked_at is null "
                    "and verification_code_hash = %s", (digest,),
                )
                return None
            kind_row = await session.fetch_one(
                "select kind from channel_connections where id = %s", (connection_id,),
            )
            if kind_row is None:
                return None
            if not await _within(session, str(kind_row["kind"]), chat_user_id):
                return None
            rows = await session.fetch_all(
                "select id, connection_id, member_id, verification_code_hash, code_expires_at "
                "from channel_links where verified_at is null and revoked_at is null "
                "and verification_code_hash is not null",
            )
            match = None
            for row in rows:
                stored = bytes(row["verification_code_hash"] or b"")
                if len(stored) == len(digest) and hmac.compare_digest(stored, digest):
                    match = row
                    break
            if match is None:
                return None
            same = str(match["connection_id"]) == str(connection_id)
            fresh = _fresh(match["code_expires_at"])
            if same and fresh and not direct_chat_id:
                return None
            if same and fresh:
                spent = await session.fetch_one(
                    "update channel_links set external_user_id = %s, external_chat_id = %s, "
                    "verified_at = now(), verification_code_hash = null "
                    "where id = %s and verified_at is null and revoked_at is null "
                    "and code_expires_at > now() and connection_id = %s "
                    "and verification_code_hash = %s returning *",
                    (chat_user_id, direct_chat_id, match["id"], connection_id, digest),
                )
                if spent is None:
                    return None
                await session.execute(
                    "delete from channel_link_attempts where kind = %s and chat_user_id = %s",
                    (str(kind_row["kind"]), chat_user_id),
                )
                return _link(spent, str(kind_row["kind"]))
            await session.execute(
                "update channel_links set verification_code_hash = null, revoked_at = now() "
                "where id = %s and verified_at is null and revoked_at is null "
                "and verification_code_hash = %s",
                (match["id"], digest),
            )
            return None

        return await self._db().transaction(ctx, work)

    async def take_attempt(self, ctx: Context, kind: str, chat_user_id: str) -> bool:
        async def work(session):
            row = await session.fetch_one(
                "insert into channel_link_attempts "
                "(id, tenant_id, kind, chat_user_id, attempts, window_started_at) "
                "values (%s, %s, %s, %s, 1, now()) on conflict (tenant_id, kind, chat_user_id) "
                "do update set "
                "attempts = case when channel_link_attempts.window_started_at <= now() - %s "
                "then 1 else channel_link_attempts.attempts + 1 end, "
                "window_started_at = case when "
                "channel_link_attempts.window_started_at <= now() - %s "
                "then now() else channel_link_attempts.window_started_at end returning attempts",
                (new_id(), ctx.tenant_id, kind, chat_user_id, ATTEMPT_WINDOW, ATTEMPT_WINDOW),
            )
            return int(row["attempts"]) <= ATTEMPT_LIMIT

        return await self._db().transaction(ctx, work)

    async def member_for(self, ctx: Context, kind: str, chat_user_id: str) -> MemberId | None:
        async def work(session):
            row = await session.fetch_one(
                "select l.member_id from channel_links l "
                "join channel_connections c on c.tenant_id = l.tenant_id and c.id = l.connection_id "
                "where c.kind = %s and l.external_user_id = %s and l.verified_at is not null "
                "and l.revoked_at is null",
                (kind, chat_user_id),
            )
            return None if row is None else MemberId(row["member_id"])

        return await self._db().transaction(ctx, work)

    async def links_of(self, ctx: Context, member_id: MemberId) -> tuple[ChannelLink, ...]:
        async def work(session):
            rows = await session.fetch_all(
                "select l.*, c.kind from channel_links l "
                "join channel_connections c on c.tenant_id = l.tenant_id and c.id = l.connection_id "
                "where l.member_id = %s order by l.created_at, l.id",
                (member_id,),
            )
            return tuple(_link(row, str(row["kind"])) for row in rows)

        return await self._db().transaction(ctx, work)

    async def card_recipients(
        self, ctx: Context, connection_id: ChannelConnectionId,
    ) -> tuple[ChannelLink, ...]:
        async def work(session):
            rows = await session.fetch_all(
                "select l.*, c.kind from channel_links l "
                "join channel_connections c on c.tenant_id = l.tenant_id and c.id = l.connection_id "
                "where l.connection_id = %s and l.verified_at is not null "
                "and l.revoked_at is null and l.external_chat_id is not null "
                "order by l.created_at, l.id",
                (connection_id,),
            )
            return tuple(_link(row, str(row["kind"])) for row in rows)

        return await self._db().transaction(ctx, work)

    async def list_links(
        self, ctx: Context, page: PageRequest, kind: str | None = None,
    ) -> PageOf[ChannelLink]:
        offset = int(page.cursor or 0)

        async def work(session):
            rows = await session.fetch_all(
                "select l.*, c.kind from channel_links l "
                "join channel_connections c on c.tenant_id = l.tenant_id and c.id = l.connection_id "
                "where (cast(%s as text) is null or c.kind = cast(%s as text)) "
                "order by l.created_at, l.id offset %s limit %s",
                (kind, kind, offset, page.limit),
            )
            return tuple(_link(row, str(row["kind"])) for row in rows)

        items = await self._db().transaction(ctx, work)
        nxt = None if len(items) < page.limit else str(offset + page.limit)
        return PageOf(items, nxt)

    async def unlink(self, ctx: Context, link_id: ChannelLinkId) -> None:
        async def work(session):
            await session.execute(
                "update channel_links set revoked_at = now() where id = %s", (link_id,),
            )
            # Cards waiting for this identity are withdrawn.
            await session.execute(
                "update channel_approval_cards set status = 'void' "
                "where link_id = %s and status = 'pending'", (link_id,),
            )

        await self._db().transaction(ctx, work)

    async def set_direct_chat(self, ctx: Context, link_id: ChannelLinkId, direct_chat_id: str) -> None:
        async def work(session):
            await session.execute(
                "update channel_links set external_chat_id = %s where id = %s and revoked_at is null",
                (direct_chat_id, link_id),
            )

        await self._db().transaction(ctx, work)

    def _db(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The link store has no database. متجر الربط بلا قاعدة.")
        return database


def _fresh(expires) -> bool:
    if expires is None:
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return expires > datetime.now(timezone.utc)


async def _within(session, kind: str, chat_user_id: str) -> bool:
    row = await session.fetch_one(
        "select attempts, window_started_at from channel_link_attempts "
        "where kind = %s and chat_user_id = %s",
        (kind, chat_user_id),
    )
    if row is None:
        return True
    started = row["window_started_at"]
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    if started <= datetime.now(timezone.utc) - ATTEMPT_WINDOW:
        return True
    return int(row["attempts"]) <= ATTEMPT_LIMIT


def _event(row) -> IncomingMessage:
    """One logged event as a message, with nothing that must not come back.

    The log keeps no sender and no chat type, so the sender is empty and the
    chat is read as direct, the kind the desk writes to. A stored kind the port
    has no word for (``card``, ``callback``) is an event of unknown kind.
    """
    try:
        kind = MessageKind(str(row["kind"]))
    except ValueError:
        kind = MessageKind.SYSTEM
    return IncomingMessage(
        kind=kind,
        chat_id=str(row["external_chat_id"]),
        chat_type=ChatType.DIRECT,
        sender_id="",
        external_id=str(row["external_message_id"] or row["id"]),
        received_at=row["received_at"] or row["created_at"],
        text="",
    )


def _link(row, kind: str) -> ChannelLink:
    if row["revoked_at"] is not None:
        status = LinkStatus.REVOKED
    elif row["verified_at"] is not None:
        status = LinkStatus.ACTIVE
    else:
        status = LinkStatus.PENDING
    return ChannelLink(
        id=row["id"], member_id=row["member_id"], kind=kind,
        chat_user_id=str(row["external_user_id"]), status=status,
        linked_at=row["verified_at"], connection_id=row["connection_id"],
        direct_chat_id=None if row["external_chat_id"] is None else str(row["external_chat_id"]),
    )


class PostgresChannelOutbox(Adapter, ChannelOutbox):
    """The outbox in channel_outbox, leased with SELECT ... FOR UPDATE SKIP LOCKED.

    A send's words are kept only until it ends.
    """

    option_id = "channel.outbox.postgres"

    def _db(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError("The outbox needs a database. صندوق الصادر يحتاج قاعدة بيانات.")
        return database

    async def _run(self, ctx: Context, sql: str, values: tuple) -> None:
        async def work(session):
            await session.execute(sql, values)

        await self._db().transaction(ctx, work)

    async def _rows(self, ctx: Context, sql: str, values: tuple):
        async def work(session):
            return await session.fetch_all(sql, values)

        return await self._db().transaction(ctx, work)

    async def enqueue(self, ctx: Context, item: OutboxItem) -> OutboxId:
        """Queue a send. The same id again queues nothing."""
        if item.file is not None:
            raise ConfigError("The outbox holds no files. صندوق الصادر لا يحمل ملفات.")
        await self._run(
            ctx,
            "insert into channel_outbox (id, tenant_id, connection_id, external_chat_id, "
            "payload, idempotency_key, member_id, approval_request_id) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
            (item.id, ctx.tenant_id, item.connection_id, item.chat_id, _payload(item),
             f"outbox:{item.id}", item.member_id, item.approval_request_id),
        )
        return item.id

    async def _claim(self, ctx: Context, item_id: OutboxId | None, limit: int):
        async def work(session):
            # A worker that died while sending: the message may have arrived.
            await session.execute(
                "update channel_outbox set status = 'unknown', payload = '{}', "
                "claimed_until = null where tenant_id = %s and status = 'sending' "
                "and claimed_until < now()",
                (ctx.tenant_id,),
            )
            one = "" if item_id is None else "and id = %s "
            return await session.fetch_all(
                "update channel_outbox set status = 'sending', attempts = attempts + 1, "
                "claimed_until = now() + interval '5 minutes' where tenant_id = %s and id in ("
                "select id from channel_outbox where tenant_id = %s and status = 'pending' "
                f"and next_attempt_at <= now() {one}order by next_attempt_at, id limit %s "
                "for update skip locked) returning *",
                (ctx.tenant_id, ctx.tenant_id,
                 *(() if item_id is None else (item_id,)), limit),
            )

        return tuple(_item(row) for row in await self._db().transaction(ctx, work))

    async def claim_due(self, ctx: Context, limit: int) -> tuple[OutboxItem, ...]:
        return await self._claim(ctx, None, limit)

    async def claim(self, ctx: Context, item_id: OutboxId) -> OutboxItem | None:
        found = await self._claim(ctx, item_id, 1)
        return found[0] if found else None

    async def note_effect(self, ctx: Context, item_id: OutboxId, effect_id) -> None:
        await self._run(
            ctx, "update channel_outbox set effect_id = %s where tenant_id = %s and id = %s",
            (effect_id, ctx.tenant_id, item_id),
        )

    async def _settle(self, ctx: Context, item_id: OutboxId, sql: str, values: tuple) -> None:
        """One change that ends a send, with the draft of its words locked first."""

        async def work(session):
            await session.execute(
                "select kazsocial_lock_send_source(%s, %s)", (ctx.tenant_id, item_id))
            await session.execute(sql, values)

        await self._db().transaction(ctx, work)

    async def mark_sent(self, ctx: Context, item_id: OutboxId, external_id: str) -> None:
        await self._settle(
            ctx, item_id,
            "update channel_outbox set status = 'sent', external_id = %s, sent_at = now(), "
            "payload = '{}', claimed_until = null where tenant_id = %s and id = %s "
            "and status in ('sending', 'unknown')",
            (external_id or None, ctx.tenant_id, item_id),
        )

    async def mark_failed(
        self, ctx: Context, item_id: OutboxId, detail: str, retry_at: datetime | None
    ) -> None:
        """With *retry_at* the send waits and keeps its words; without, it has ended."""
        end = "status = 'failed', payload = '{}'" if retry_at is None else "status = 'pending'"
        await self._settle(
            ctx, item_id,
            f"update channel_outbox set {end}, detail = %s, claimed_until = null, "
            "next_attempt_at = coalesce(%s, next_attempt_at) where tenant_id = %s and id = %s "
            "and status in ('sending', 'unknown')",
            (detail, retry_at, ctx.tenant_id, item_id),
        )

    async def mark_unknown(self, ctx: Context, item_id: OutboxId, detail: str) -> None:
        await self._settle(
            ctx, item_id,
            "update channel_outbox set status = 'unknown', detail = %s, payload = '{}', "
            "claimed_until = null where tenant_id = %s and id = %s and status = 'sending'",
            (detail, ctx.tenant_id, item_id),
        )

    async def record_receipt(self, ctx: Context, receipt: DeliveryReceipt) -> None:
        """Only forwards (sent, delivered, read), and only when one send holds that id."""
        state = str(receipt.state)
        before = {
            "delivered": ("sent",), "read": ("sent", "delivered"), "failed": ("sent",),
        }.get(state)
        if before is None or not receipt.external_id:
            return
        match = "%s = any (string_to_array(external_id, ','))"
        await self._run(
            ctx,
            "update channel_outbox set status = %s, detail = %s where tenant_id = %s "
            f"and status = any (%s) and {match} and (select count(*) from channel_outbox "
            f"where tenant_id = %s and {match}) = 1",
            (state, receipt.detail or None, ctx.tenant_id, list(before), receipt.external_id,
             ctx.tenant_id, receipt.external_id),
        )

    async def get_item(self, ctx: Context, item_id: OutboxId) -> OutboxItem:
        rows = await self._rows(
            ctx, "select * from channel_outbox where tenant_id = %s and id = %s",
            (ctx.tenant_id, item_id),
        )
        if not rows:
            raise ConfigError("That send is not stored. هذا الإرسال غير مسجّل.")
        return _item(rows[0])

    async def list_items(
        self, ctx: Context, page: PageRequest, state: DeliveryState | None = None
    ) -> PageOf[OutboxItem]:
        states = {None: (), DeliveryState.QUEUED: ("pending", "sending")}.get(state, (str(state),))
        after = page.cursor or "00000000-0000-0000-0000-000000000000"
        only = "and status = any (%s) " if states else ""
        rows = await self._rows(
            ctx,
            f"select * from channel_outbox where tenant_id = %s and id > %s {only}"
            "order by id limit %s",
            (ctx.tenant_id, after, *((list(states),) if states else ()), page.limit),
        )
        items = tuple(_item(row) for row in rows)
        more = len(items) == page.limit and items
        return PageOf(items, str(items[-1].id) if more else None)


def _payload(item: OutboxItem) -> str:
    """The message or card as stored."""
    if item.card is not None:
        card = item.card
        value = {
            "type": "card", "title": card.title, "body": card.body, "locale": str(card.locale),
            "facts": [list(fact) for fact in card.facts], "fallback": card.text_fallback,
            "buttons": [_stored_button(b) for b in card.buttons],
        }
    else:
        message = item.message
        value = {
            "type": "message", "text": message.text, "locale": str(message.locale),
            "format": str(message.text_format), "silent": message.silent,
            "thread": message.thread_ref, "reply_to": message.reply_to,
            "buttons": [_stored_button(b) for b in message.buttons],
        }
    return json.dumps(value)


def _stored_button(button: Button) -> list:
    return [button.label, button.payload, str(button.style), button.url]


def _item(row) -> OutboxItem:
    value = row["payload"]
    value = json.loads(value) if isinstance(value, str) else dict(value or {})
    buttons = tuple(
        Button(label, payload, ButtonStyle(style), url)
        for label, payload, style, url in value.get("buttons", ())
    )
    message = card = None
    if value.get("type") == "card":
        card = OutgoingCard(
            title=value["title"], body=value["body"], locale=Locale(value["locale"]),
            facts=tuple(tuple(fact) for fact in value["facts"]), buttons=buttons,
            text_fallback=value["fallback"],
        )
    elif value.get("type") == "message":
        message = OutgoingMessage(
            text=value["text"], locale=Locale(value["locale"]),
            text_format=TextFormat(value["format"]), buttons=buttons, silent=value["silent"],
            thread_ref=value["thread"], reply_to=value["reply_to"],
        )
    status = str(row["status"])
    state = DeliveryState.QUEUED if status in ("pending", "sending") else DeliveryState(status)
    return OutboxItem(
        id=row["id"], connection_id=row["connection_id"],
        chat_id=str(row["external_chat_id"]), state=state, created_at=row["created_at"],
        message=message, card=card, member_id=row["member_id"],
        approval_request_id=row.get("approval_request_id"), attempts=int(row["attempts"]),
        next_attempt_at=row["next_attempt_at"], external_id=row["external_id"],
        effect_id=row["effect_id"], detail=str(row["detail"] or ""),
    )
