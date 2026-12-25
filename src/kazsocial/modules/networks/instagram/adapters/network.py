"""Instagram as a network, over Meta's official Graph API with Facebook Login.

Comments, mentions and direct messages of a professional account linked to a
Page. Images, image carousels and image stories are published; a video needs
processing time a permit does not have, so it is refused. Meta lists no
deletions and no lookup of one send.

Config: ``database``, ``secrets`` and ``http`` from the runtime. To connect an
account, ``module_config`` gives ``app_id``, ``app_secret_ref`` and
``verify_token_ref`` (``secret://`` references).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID, uuid4

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, KazSocialError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    REPLY as CONVERSATIONS_REPLY,
    SEND_PRIVATE,
    AnsweredText,
    AnsweredWordsPort,
    ConnectForm,
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    EventEffect,
    FetchResult,
    FloorVerdict,
    NetworkCapabilities,
    NetworkDeletion,
    NetworkFloor,
    NetworkId,
    NetworkPort,
    OutgoingContent,
    PersonProfile,
    ProposedAction,
    ReceivedInteraction,
    ReplyWindow,
    Visibility,
    challenge_secret,
    require_open,
    webhook_secret,
)
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.instagram.ports import (
    PUBLISH,
    REPLY,
    Insight,
    InstagramCommentId,
    InstagramMediaId,
    InstagramPort,
    InstagramPublish,
    InstagramReply,
    MediaKind,
    PublishingLimit,
    PublishKind,
)
from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue, parse_secret_uri

from ..kinds import (
    ACTION_METHODS, EVENT_EFFECTS, FLOORS, INTAKE, PRIVATE_REPLY_WINDOW, PUBLISH_ACTIONS,
    STANDARD_WINDOW,
)
from . import graph

logger = logging.getLogger(__name__)
_NETWORK = "instagram.network"
_SCOPES = (
    "instagram_basic,instagram_manage_messages,instagram_manage_comments,"
    "instagram_content_publish,pages_show_list,pages_manage_metadata,"
    "pages_read_engagement,pages_messaging"
)
_STATE_LIFE = timedelta(minutes=10)
_STATE = "instagram-connect"
#: The Conversations API gives details of the 20 newest messages only.
_THREAD = 20
#: The send page says both "1,000 bytes or less" and "less than 1,000 characters".
_MAX_BYTES, _MAX_CHARS = 1000, 999
_PRIVATE_SENDS = (SEND_PRIVATE, "instagram.private_reply")
_COMMENT_REPLIES = (CONVERSATIONS_REPLY, "instagram.comment.reply")
_PUBLIC_REPLIES = (*_COMMENT_REPLIES, "instagram.mention.reply")
_DELETE = "instagram.comment.delete"
_ACTIONS = (*_PRIVATE_SENDS, *_PUBLIC_REPLIES, *PUBLISH_ACTIONS, _DELETE)
#: The kinds of a message that open a conversation a private send may answer.
_WROTE = ("instagram.private_message", "instagram.story.reply")


def hub_signature_matches(secret: bytes, body: bytes, header: str) -> bool:
    """True when *header* is ``sha256=`` plus the hex HMAC-SHA256 of *body*."""
    if not secret or not header.startswith("sha256=") or not header.isascii():
        return False
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    presented = header.removeprefix("sha256=")
    if len(presented) != len(digest):
        return False
    return hmac.compare_digest(digest, presented)


# Comments and posts are public; direct messages are private.
CAPABILITIES = NetworkCapabilities(
    network=NetworkId(_NETWORK),
    public_posts=True,
    public_replies=True,
    private_messages=True,
    deletes=True,
    reply_window=True,
    max_text_length=_MAX_CHARS,
    extras={"intake": INTAKE},
)


def _message(account: str, item: dict, standby: bool) -> ReceivedInteraction | None:
    """One message, edit or unsend of a person. A wrong field gives nothing.

    Nothing of an attachment is kept: story-mention media must not be stored.
    """
    user = graph.text_of(graph.inner(item, "sender").get("id"))
    at = graph.when(item.get("timestamp"))
    message, edit = graph.inner(item, "message"), graph.inner(item, "message_edit")
    found = edit or message
    external = graph.text_of(found.get("mid"))
    if not user or user == account or not external or message.get("is_echo"):
        return None

    def said(kind: str, at: datetime, **more: object) -> ReceivedInteraction:
        return ReceivedInteraction(
            network=NetworkId(_NETWORK), external_account_id=account, kind=kind,
            external_id=external, external_user_id=user, occurred_at=at,
            visibility=Visibility.PRIVATE, **more)  # type: ignore[arg-type]

    if message.get("is_deleted") is True:
        # A deletion only takes away, so a wrong time does not lose it.
        return said("instagram.message_deleted", at or datetime.now(timezone.utc))
    text = found.get("text", "")
    attachments = graph.objects(found.get("attachments"))
    mentioned = any(entry.get("type") == "story_mention" for entry in attachments)
    attached = bool(attachments)
    if at is None or not isinstance(text, str) or not (text or attached):
        return None
    if mentioned:
        kind = "instagram.story.mention"
    elif graph.inner(graph.inner(message, "reply_to"), "story"):
        kind = "instagram.story.reply"
    else:
        kind = "instagram.private_message"
    open_window = not standby and kind in _WROTE
    return said(
        kind, at, text=text, conversation_external_id=None if standby else user,
        has_attachment=attached, unreadable=attached and not text,
        reply_window_ends_at=at + STANDARD_WINDOW if open_window else None,
        edited_at=at if edit else None, withdrawals_only=standby)


def _change(account: str, change: dict, stamp: object) -> ReceivedInteraction | None:
    """A comment on the account's media, or a mention. Live comments are not taken."""
    value = graph.inner(change, "value")
    # entry.time states no unit: below 10^11 it can only be seconds.
    if type(stamp) is int and stamp < 10**11:
        stamp *= 1000
    at = graph.when(stamp)
    if at is None:
        return None
    comment = graph.text_of(value.get("comment_id")) or graph.text_of(value.get("id"))
    if change.get("field") == "comments":
        sender = graph.inner(value, "from")
        user, text = graph.text_of(sender.get("id")), value.get("text")
        if not comment or not user or user == account or not isinstance(text, str):
            return None
        return ReceivedInteraction(
            network=NetworkId(_NETWORK), external_account_id=account, kind="instagram.comment",
            external_id=comment, external_user_id=user, occurred_at=at,
            visibility=Visibility.PUBLIC, text=text,
            handle=graph.text_of(sender.get("username")),
            in_reply_to_external_id=graph.text_of(value.get("parent_id")) or None)
    media = graph.text_of(value.get("media_id"))
    if change.get("field") != "mentions" or not media:
        return None
    # A mention names no author and carries no words.
    return ReceivedInteraction(
        network=NetworkId(_NETWORK), external_account_id=account,
        kind="instagram.mention.comment" if comment else "instagram.mention.caption",
        external_id=comment or media, external_user_id="", occurred_at=at,
        visibility=Visibility.PUBLIC)


def _floor_answers(proposed: ProposedAction) -> dict[str, FloorVerdict]:
    """What each floor says. A fact that is not stored refuses."""
    action = getattr(proposed, "action", "")
    known = action in _ACTIONS
    kind = getattr(proposed, "answered_kind", "")
    answered = getattr(proposed, "answered_at", None)
    held = getattr(proposed, "interaction_id", None) is not None
    age = (
        datetime.now(timezone.utc) - answered
        if isinstance(answered, datetime) and answered.tzinfo is not None else None)
    if action == SEND_PRIVATE:
        engaged = held and kind in _WROTE and getattr(proposed, "person_id", None) is not None
        inside = (
            age is not None and age < STANDARD_WINDOW
            and getattr(proposed, "reply_window_open", None) is True)
    elif action == "instagram.private_reply":
        engaged = held and kind == "instagram.comment"
        inside = age is not None and age < PRIVATE_REPLY_WINDOW
    elif action in _COMMENT_REPLIES:
        engaged, inside = held and kind == "instagram.comment", True
    elif action == "instagram.mention.reply":
        engaged = held and kind.startswith("instagram.mention.")
        inside = True
    else:
        engaged, inside = known, known
    says = known and action != _DELETE

    def verdict(floor_id: str, allowed: bool, en: str, ar: str) -> FloorVerdict:
        return FloorVerdict(floor_id, allowed, None if allowed else B(en, ar))

    def person(floor_id: str, applies: bool, en: str, ar: str, check: str = "") -> FloorVerdict:
        if known and not applies:
            return FloorVerdict(floor_id, True)
        return FloorVerdict(
            floor_id, False, B(en, ar), needs_person=known, check=check if known else "")

    answers = (
        verdict("instagram.floor.engaged_first", engaged,
                "Only an answer to a person who acted.", "الرد فقط على من تصرف."),
        verdict("instagram.floor.standard_window", inside,
                "The reply window is closed or unknown.", "نافذة الرد مغلقة أو غير معروفة."),
        verdict("instagram.floor.human_agent", known,
                "The human-agent tag is not sent.", "لا يُرسل وسم الوكيل البشري."),
        person("instagram.floor.disclosure", says,
               "A person checks that an automated reply says so.",
               "يتحقق شخص من أن الرد الآلي يصرح بذلك.",
               "automation_undisclosed"),
        verdict("instagram.floor.one_private_reply",
                known and (action != "instagram.private_reply" or engaged),
                "A private reply answers one stored comment.",
                "الرد الخاص يجيب عن تعليق محفوظ واحد."),
        verdict("instagram.floor.no_news_or_sponsor", known,
                "News and sponsored sends do not exist here.",
                "لا يوجد إرسال إخباري أو مدفوع هنا."),
        person("instagram.floor.human_escalation", says,
               "A person approves, so the conversation has a path to a person.",
               "يعتمد شخص الرد، فللمحادثة طريق إلى شخص."),
        person("instagram.floor.publishing_limit", action in PUBLISH_ACTIONS,
               "A person approves a post; the limit is read before it leaves.",
               "يعتمد شخص المنشور، ويُقرأ الحد قبل خروجه."),
        person("instagram.floor.no_hidden_reply", action in _COMMENT_REPLIES,
               "A person approves; the comment is read before the reply leaves.",
               "يعتمد شخص الرد، ويُقرأ التعليق قبل خروجه."),
        verdict("instagram.floor.no_live_public_reply",
                known and (action not in _COMMENT_REPLIES or kind == "instagram.comment"),
                "Only a comment that is not a live one is answered in public.",
                "لا يُرد علنا إلا على تعليق ليس في بث."),
        verdict("instagram.floor.no_story_media_cache", known,
                "Story media is not stored.", "لا تُحفظ وسائط القصص."),
    )
    return {item.floor_id: item for item in answers}


def _refusal(en: str, ar: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason=reason)


def _result(content: OutgoingContent | None):
    """A maker of this call's results, under the journal's id."""
    effect = (getattr(content, "extras", None) or {}).get("effect_id") or uuid4()

    def answer(outcome: Outcome, detail: str = "", external: str | None = None) -> EffectResult:
        return EffectResult(outcome=outcome, effect_id=effect, external_id=external, detail=detail)

    return answer


def _covering(ctx: Context, permit: object, account_id: object, actions: tuple[str, ...]) -> str:
    """The action of *actions* the permit allows now, or empty."""
    if not isinstance(permit, Permit) or ctx is None:
        return ""
    now = datetime.now(timezone.utc)
    return next((action for action in actions
                 if permit.allows(ctx.tenant_id, action, _NETWORK, str(account_id), now)), "")


class InstagramNetwork(Adapter, NetworkPort, AnsweredWordsPort):
    """Instagram, behind NetworkPort."""

    #: Meta asks that an automated experience says it is one.
    asks_disclosure = True

    option_id = _NETWORK
    CONNECT = ConnectForm(sign_in=True)
    runtime_needs = {"store": ("get_account", "save_account")}
    EVENT_EFFECTS = EVENT_EFFECTS

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """The module's simulator stands in for Meta in the module check."""
        from ..simulator import check_doubles

        return check_doubles()

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        del ctx, account_id
        return CAPABILITIES

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        actions = tuple(item[0] for item in ACTION_METHODS)
        return tuple(NetworkFloor(item.id, item.title, actions, item.notes) for item in FLOORS)

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        del ctx
        answers = _floor_answers(proposed)
        return tuple(answers[item.id] for item in FLOORS)

    # -- the webhook ------------------------------------------------------------

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        if not isinstance(headers, Mapping) or not isinstance(body, bytes | bytearray):
            return False
        found = [value for key, value in headers.items()
                 if str(key).lower() == "x-hub-signature-256"]
        if len(found) != 1 or not isinstance(found[0], str):
            return False
        secret = webhook_secret(self.config).encode("utf-8")
        return hub_signature_matches(secret, bytes(body), found[0])

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        if not isinstance(query, Mapping) or query.get("hub.mode") != "subscribe":
            return None
        expected = challenge_secret(self.config)
        given, echo = query.get("hub.verify_token"), query.get("hub.challenge")
        if not expected or not isinstance(given, str) or not isinstance(echo, str):
            return None
        if not hmac.compare_digest(given.encode("utf-8", "replace"), expected.encode("utf-8")):
            return None
        return echo

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        del headers
        found: list[ReceivedInteraction | None] = []
        for entry in graph.entries(body, "instagram"):
            for key in ("messaging", "standby"):
                found.extend(
                    _message(entry["id"], item, key == "standby")
                    for item in graph.objects(entry.get(key)))
            found.extend(
                _change(entry["id"], item, entry.get("time"))
                for item in graph.objects(entry.get("changes")))
        return tuple(item for item in found if item is not None)

    # -- connecting -------------------------------------------------------------

    def _app(self) -> tuple[str, SecretRef, SecretRef]:
        app_id = graph.text_of(self.config.get("app_id"))
        try:
            secret = parse_secret_uri(graph.text_of(self.config.get("app_secret_ref")))
            token = parse_secret_uri(graph.text_of(self.config.get("verify_token_ref")))
        except Exception as exc:
            raise ConfigError(
                "Give app_id, app_secret_ref and verify_token_ref. "
                "أعط app_id وapp_secret_ref وverify_token_ref.") from exc
        if not app_id:
            raise ConfigError("Give app_id. أعط app_id.")
        return app_id, secret, token

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        app_id = self._app()[0]
        if not str(redirect_uri).startswith("https://"):
            raise ConfigError("The return address must be https. يجب أن يكون عنوان العودة https.")
        expires = datetime.now(timezone.utc) + _STATE_LIFE
        kept = json.dumps({
            "kind": _STATE, "workspace": str(workspace_id), "redirect": redirect_uri,
            "expires": expires.isoformat(),
        })
        ref = await self.config["secrets"].put(ctx, _STATE, SecretValue(kept), purpose=_STATE)
        state = str(ref.id)
        query = urlencode({
            "client_id": app_id, "redirect_uri": redirect_uri, "state": state,
            "response_type": "code", "scope": _SCOPES,
        })
        return ConnectStart(
            f"https://www.facebook.com/{graph.VERSION}/dialog/oauth?{query}", state, expires)

    async def _take_state(self, ctx: Context, state: str) -> tuple[WorkspaceId, str]:
        """What ``start_connect`` kept, once."""
        unknown = _refusal(
            "The connect request is unknown or over.", "طلب الربط غير معروف أو منتهٍ.",
            "connect_state")
        try:
            ref = SecretRef(SecretRefId(UUID(str(state))))
            kept = json.loads((await self.config["secrets"].resolve(ctx, ref)).reveal())
            workspace = WorkspaceId(UUID(kept["workspace"]))
            redirect, expires = kept["redirect"], datetime.fromisoformat(kept["expires"])
            if kept["kind"] != _STATE or expires <= datetime.now(timezone.utc):
                raise unknown
        except RefusedBeforeEffect:
            raise
        except Exception as exc:
            raise unknown from exc
        await self.config["secrets"].delete(ctx, ref)
        return workspace, redirect

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        app_id, secret_ref, verify_ref = self._app()
        workspace, redirect = await self._take_state(ctx, state)
        secret = (await self.config["secrets"].resolve(ctx, secret_ref)).reveal()

        async def get(path: str, params: dict[str, str]) -> dict:
            return graph.read(*await graph.call(self.config, ctx, "GET", path, params))

        client = {"client_id": app_id, "client_secret": secret}
        short = await get("oauth/access_token", {**client, "redirect_uri": redirect, "code": code})
        long = await get("oauth/access_token", {
            **client, "grant_type": "fb_exchange_token",
            "fb_exchange_token": graph.text_of(short.get("access_token")),
        })
        listed = await get("me/accounts", {"access_token": graph.text_of(long.get("access_token"))})
        pages = graph.objects(listed.get("data"))
        # Which of several Pages was meant cannot be known.
        if len(pages) != 1 or graph.inner(listed, "paging").get("next"):
            raise _refusal("Grant exactly one Page.", "امنح صفحة واحدة بالضبط.", "one_page")
        page = graph.text_of(pages[0].get("id"))
        token = graph.text_of(pages[0].get("access_token"))
        if not page or not token:
            raise _refusal("Meta gave no Page token.", "لم تعط ميتا رمز الصفحة.", "connect_refused")
        linked = await get(page, {"fields": "instagram_business_account", "access_token": token})
        external = graph.text_of(graph.inner(linked, "instagram_business_account").get("id"))
        if not external:
            raise _refusal(
                "The Page has no Instagram professional account.",
                "ليس للصفحة حساب إنستغرام احترافي.", "no_instagram_account")
        handle = graph.text_of(
            (await get(external, {"fields": "username", "access_token": token})).get("username"))
        graph.read(*await graph.call(
            self.config, ctx, "POST", f"{page}/subscribed_apps",
            {"subscribed_fields": "messages", "access_token": token}))
        ref = await self.config["secrets"].put(
            ctx, "instagram-page-token", SecretValue(token), purpose="instagram.token")
        account = ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace,
            network=NetworkId(_NETWORK), external_id=external, handle=handle or external,
            status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
            reply_window=ReplyWindow.TIMED,
            webhook_secret_ref=secret_ref.id, webhook_challenge_ref=verify_ref.id,
        )
        saved = await self.config["store"].save_account(ctx, account)

        async def keep(session):
            old = await session.fetch_value(
                "select token_ref from instagram_account_details "
                "where tenant_id = %s and id = %s for update", (ctx.tenant_id, saved))
            await session.execute(
                "insert into instagram_account_details (id, tenant_id, page_id, token_ref) "
                "values (%s, %s, %s, %s) on conflict (id) do update set "
                "page_id = excluded.page_id, token_ref = excluded.token_ref, "
                "disconnected_at = null",
                (saved, ctx.tenant_id, page, ref.id))
            return old

        old = await self.config["database"].transaction(ctx, keep)
        # Only now is the new one stored. A commit whose outcome is unknown raised
        # above, and keeps both.
        if old is not None and old != ref.id:
            try:
                await self.config["secrets"].delete(ctx, SecretRef(SecretRefId(old)))
            except Exception:
                logger.warning("A replaced access token could not be destroyed.")
        return replace(account, id=saved)

    async def _token(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[str, str, SecretRef] | None:
        """The Page id, its access token and the token's reference, or None."""

        async def work(session):
            return await session.fetch_one(
                "select page_id, token_ref from instagram_account_details "
                "where tenant_id = %s and id = %s", (ctx.tenant_id, account_id))

        try:
            row = await self.config["database"].transaction(ctx, work)
            if row is None or row["token_ref"] is None or not row["page_id"]:
                return None
            ref = SecretRef(SecretRefId(row["token_ref"]))
            token = (await self.config["secrets"].resolve(ctx, ref)).reveal()
            return row["page_id"], token, ref
        except Exception as exc:
            raise _refusal(
                "The access token could not be read.", "تعذّرت قراءة رمز الوصول.",
                "could_not_tell") from exc

    async def _signed_in(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[str, str, str]:
        """The account id on Instagram, the Page id and the token of an open account."""
        account = await self.config["store"].get_account(ctx, account_id)
        require_open(account)
        held = await self._token(ctx, account_id)
        if held is None:
            raise _refusal("No access token is stored.", "لا رمز وصول محفوظ.", "no_token")
        return account.external_id, held[0], held[1]

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        account = await self.config["store"].get_account(ctx, account_id)
        # A closed connection is not saved again and its platform is not asked.
        if not account.closed:
            await self.config["store"].save_account(
                ctx, replace(account, status=AccountStatus.DISCONNECTED))
        held = await self._token(ctx, account_id)
        if held is None:
            return
        if not account.closed:
            # The token goes whatever Meta answers.
            try:
                graph.read(*await graph.call(
                    self.config, ctx, "DELETE", f"{held[0]}/subscribed_apps",
                    {"access_token": held[1]}))
            except (RefusedBeforeEffect, ConfigError):
                logger.warning("A Page was not unsubscribed when it was disconnected.")

        async def clear(session):
            await session.execute(
                "update instagram_account_details set token_ref = null, "
                "disconnected_at = now() where tenant_id = %s and id = %s",
                (ctx.tenant_id, account_id))

        await self.config["database"].transaction(ctx, clear)
        await self.config["secrets"].delete(ctx, held[2])

    # -- reading ----------------------------------------------------------------

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        self._not_wired()

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        """What this person wrote in direct messages, among the 20 newest."""
        account, page, token = await self._signed_in(ctx, account_id)

        async def get(path: str, **params: str) -> dict:
            return graph.read(*await graph.call(
                self.config, ctx, "GET", path, {**params, "access_token": token}))

        threads = graph.objects((await get(
            f"{page}/conversations", platform="instagram", user_id=str(external_id))).get("data"))
        if not threads or not graph.text_of(threads[0].get("id")):
            return ()
        listed = await get(threads[0]["id"], fields="messages")
        found = []
        for item in graph.objects(graph.inner(listed, "messages").get("data"))[:_THREAD]:
            if not graph.text_of(item.get("id")):
                continue
            one = await get(item["id"], fields="id,created_time,from,message")
            if graph.text_of(graph.inner(one, "from").get("id")) != str(external_id):
                continue
            try:
                at = datetime.fromisoformat(graph.text_of(one.get("created_time")))
            except ValueError:
                continue
            if at.tzinfo is None:
                continue
            found.append(ReceivedInteraction(
                network=NetworkId(_NETWORK), external_account_id=account,
                kind="instagram.private_message", external_id=item["id"],
                external_user_id=str(external_id), occurred_at=at,
                visibility=Visibility.PRIVATE, text=graph.text_of(one.get("message")),
                conversation_external_id=str(external_id)))
        return tuple(sorted(found, key=lambda entry: entry.occurred_at))

    async def answered(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[AnsweredText, ...]:
        """A comment's post caption, then the comment it replies to. Nothing of media is read."""
        try:
            _account, _page, token = await self._signed_in(ctx, account_id)

            async def get(path: str, fields: str) -> dict:
                return graph.read(*await graph.call(
                    self.config, ctx, "GET", path, {"fields": fields, "access_token": token}))

            comment = await get(str(external_id), "media,parent_id")
            found = []
            media = graph.text_of(graph.inner(comment, "media").get("id"))
            if media:
                caption = graph.text_of((await get(media, "caption")).get("caption"))
                found.append(AnsweredText(caption, ours=True))
            parent = graph.text_of(comment.get("parent_id"))
            if parent:
                found.append(AnsweredText(graph.text_of((await get(parent, "text")).get("text"))))
        except KazSocialError:  # a mention of media is not a comment: nothing is known
            return ()
        return tuple(item for item in found if item.text)

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        """Never None: no page read says how Meta reports a person who is gone."""
        _account, _page, token = await self._signed_in(ctx, account_id)
        data = graph.read(*await graph.call(
            self.config, ctx, "GET", str(external_user_id),
            {"fields": "name,username", "access_token": token}))
        return PersonProfile(
            str(external_user_id), graph.text_of(data.get("username")),
            display_name=graph.text_of(data.get("name")))

    # -- sending ----------------------------------------------------------------

    async def _ready(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, action: str,
    ) -> tuple[str, str, str] | None:
        """What a send signs with, or None with no token. The permit is looked at again."""
        account = await self.config["store"].get_account(ctx, account_id)
        require_open(account)
        held = await self._token(ctx, account_id)
        if held is None:
            return None
        self._still(ctx, permit, account_id, action)
        return account.external_id, held[0], held[1]

    def _still(self, ctx: Context, permit: Permit, account_id: object, action: str) -> None:
        if not _covering(ctx, permit, account_id, (action,)):
            raise _refusal(
                "The permit ran out before the send.", "انتهى التصريح قبل الإرسال.",
                "could_not_tell")

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        """An image, a carousel of images or an image story, from public addresses."""
        answer = _result(content)
        post = (getattr(content, "extras", None) or {}).get(PUBLISH)
        if not isinstance(post, InstagramPublish):
            return answer(Outcome.REFUSED, "no instagram_publish")
        action = _covering(ctx, permit, account_id, (f"instagram.publish.{post.kind}",))
        if not action:
            return answer(Outcome.REFUSED, "no permit covers this post")
        carousel = post.kind is PublishKind.CAROUSEL
        urls = [child.url for child in post.children] if carousel else [post.media_url]
        video = post.kind is PublishKind.REEL or (
            post.kind is PublishKind.STORY and post.media_kind is not MediaKind.IMAGE
        ) or any(child.kind is not MediaKind.IMAGE for child in post.children)
        if video or content.media or not 1 <= len(urls) <= 20 or not all(
            url.startswith("https://") for url in urls
        ):
            return answer(Outcome.REFUSED, "images from https addresses only, at most 20")
        held = await self._ready(ctx, permit, account_id, action)
        if held is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        account, _page, token = held
        limit = graph.read(*await graph.call(
            self.config, ctx, "GET", f"{account}/content_publishing_limit",
            {"fields": "quota_usage,config", "access_token": token}))
        row = (graph.objects(limit.get("data")) or [limit])[0]
        used, total = row.get("quota_usage"), graph.inner(row, "config").get("quota_total")
        if type(used) is not int or type(total) is not int:
            raise _refusal(
                "The publishing limit could not be read.", "تعذّرت قراءة حد النشر.",
                "could_not_tell")
        if used >= total:
            raise graph.limited(graph.LIMIT_WAIT_S)

        async def container(**fields: str) -> str:
            """A preparation: nobody sees it."""
            data = graph.read(*await graph.call(
                self.config, ctx, "POST", f"{account}/media",
                {**fields, "access_token": token}, delivers_nothing=True))
            made = graph.text_of(data.get("id"))
            if not made:
                raise _refusal(
                    "Meta made no container.", "لم تنشئ ميتا حاوية.", "could_not_tell")
            return made

        if carousel:
            children = [await container(image_url=url, is_carousel_item="true") for url in urls]
            creation = await container(
                media_type="CAROUSEL", children=",".join(children), caption=content.text)
        elif post.kind is PublishKind.STORY:
            creation = await container(media_type="STORIES", image_url=urls[0])
        else:
            creation = await container(image_url=urls[0], caption=content.text)
        self._still(ctx, permit, account_id, action)
        status, data = await graph.call(
            self.config, ctx, "POST", f"{account}/media_publish",
            {"creation_id": creation, "access_token": token})
        outcome, detail = graph.sent(status, data)
        return answer(outcome, detail, graph.text_of(data.get("id")) or None)

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """A public answer to a comment, or to a mention named in ``instagram_reply``."""
        answer = _result(content)
        action = _covering(ctx, permit, account_id, _PUBLIC_REPLIES)
        text = graph.text_of(content.text)
        if not action:
            return answer(Outcome.REFUSED, "no permit covers this reply")
        comment = str(in_reply_to_external_id or "")
        mention = (getattr(content, "extras", None) or {}).get(REPLY)
        if action == "instagram.mention.reply" and not isinstance(mention, InstagramReply):
            return answer(Outcome.REFUSED, "a mention reply needs instagram_reply")
        if not comment or not text.strip() or content.media or content.template_id:
            return answer(Outcome.REFUSED, "a comment and plain text only")
        held = await self._ready(ctx, permit, account_id, action)
        if held is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        account, _page, token = held
        params = {"message": text, "access_token": token}
        if isinstance(mention, InstagramReply):
            path = f"{account}/mentions"
            params["media_id"] = str(mention.media_id)
            if mention.comment_id:
                params["comment_id"] = str(mention.comment_id)
        else:
            path = f"{comment}/replies"
            found = graph.read(*await graph.call(
                self.config, ctx, "GET", comment, {"fields": "hidden", "access_token": token}))
            if found.get("hidden") is not False:
                return answer(Outcome.REFUSED, "the comment is hidden, or that is not known")
            self._still(ctx, permit, account_id, action)
        status, data = await graph.call(self.config, ctx, "POST", path, params)
        outcome, detail = graph.sent(status, data)
        return answer(outcome, detail, graph.text_of(data.get("id")) or None)

    async def reply_privately(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId,
        in_reply_to_external_id: str, content: OutgoingContent,
    ) -> EffectResult:
        """One private reply to a comment. The address is the comment id."""
        return await self._private_text(
            ctx, permit, account_id, in_reply_to_external_id, content,
            ("instagram.private_reply",), to_comment=True)

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        """A direct message to a person, or the one private reply to a comment."""
        return await self._private_text(
            ctx, permit, account_id, conversation_external_id, content, _PRIVATE_SENDS,
            to_comment=False)

    async def _private_text(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, addressed: str,
        content: OutgoingContent, actions: tuple[str, ...], *, to_comment: bool,
    ) -> EffectResult:
        """The shared private send. The permit is read before the text or the request."""
        action = _covering(ctx, permit, account_id, actions)
        answer = _result(content)
        if not action:
            return answer(Outcome.REFUSED, "no permit covers this send")
        to, text = str(addressed or ""), graph.text_of(content.text)
        if (
            not to or not text.strip() or content.media or content.template_id
            or len(text) > _MAX_CHARS or len(text.encode("utf-8", "replace")) > _MAX_BYTES
        ):
            return answer(Outcome.REFUSED, "a recipient and plain text under 1,000 only")
        held = await self._ready(ctx, permit, account_id, action)
        if held is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        _account, page, token = held
        key = "comment_id" if to_comment or action == "instagram.private_reply" else "id"
        status, data = await graph.call(
            self.config, ctx, "POST", f"{page}/messages", {"access_token": token},
            {"recipient": {key: to}, "message": {"text": text}})
        outcome, detail = graph.sent(status, data)
        return answer(outcome, detail, graph.text_of(data.get("message_id")) or None)

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        """Delete a comment."""
        answer = _result(None)
        if not _covering(ctx, permit, account_id, (_DELETE,)) or not str(external_id or ""):
            return answer(Outcome.REFUSED, "no permit covers this deletion")
        held = await self._ready(ctx, permit, account_id, _DELETE)
        if held is None:
            return answer(Outcome.REFUSED, "no access token is stored for this account")
        status, data = await graph.call(
            self.config, ctx, "DELETE", str(external_id), {"access_token": held[2]})
        outcome, detail = graph.sent(status, data)
        return answer(outcome, detail, str(external_id) if outcome is Outcome.DONE else None)

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        """Meta takes no idempotency key and offers no lookup of one send."""
        del ctx, account_id
        return EffectResult(
            outcome=Outcome.UNKNOWN, effect_id=effect_id,
            detail="Instagram has no way to look a send up")

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        self._not_wired()


class InstagramActions(Adapter, InstagramPort):
    """Hide, the publishing limit and insights. Publish, reply and delete are NetworkPort."""

    option_id = "instagram.actions"

    async def hide_comment(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId,
        comment_id: InstagramCommentId, hidden: bool,
    ) -> EffectResult:
        self._not_wired()

    async def publishing_limit(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> PublishingLimit:
        self._not_wired()

    async def read_media_insights(
        self, ctx: Context, account_id: ConnectedAccountId, media_id: InstagramMediaId,
    ) -> tuple[Insight, ...]:
        self._not_wired()

    async def read_account_insights(
        self, ctx: Context, account_id: ConnectedAccountId,
    ) -> tuple[Insight, ...]:
        self._not_wired()
