"""The X client's factory, and X as a network on that client.

A stand-in answers. No socket is opened, and nothing here calls X. Made-up
ids only. ``xdk`` is optional: the factory tests skip without it. The network
tests use a stand-in port and do not need the SDK.
"""

from __future__ import annotations

import asyncio
import json
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ContentGone, DeliveryNotStarted, DeliveryUnknown, QuotaExceeded,
)
from kazsocial.kernel.ids import TenantId, WorkspaceId
from kazsocial.kernel.options import Status
from kazsocial.kernel.permit import Permit
from kazsocial.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, OutgoingContent, Visibility,
)
from kazsocial.modules.effects.ports import EffectId, EffectRecord, EffectStatus
from kazsocial.modules.networks.x.options import OPTIONS
from kazsocial.modules.networks.x.ports import (
    XAccountId, XDmConversationRef, XDmEvent, XDmEventRef, XDmMessage, XFieldSet, XPage, XPost,
    XPostRef, XPostRequest, XPublicationKind, XQuotaEntryId, XQuotaReservation, XReferencedPost,
    XUserRef,
)

_TOKEN = "made-up-access-token-9f3a"
_SKIP = "xdk is not installed. Install the optional dependency group x (xdk==0.19.0)."


@pytest.fixture(autouse=True)
def _no_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the X client test opened a socket")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _xdk():
    return pytest.importorskip("xdk", reason=_SKIP)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.MEMBER, uuid4()),
        trace_id="made-up-trace", workspace_id=WorkspaceId(uuid4()),
    )


def _account() -> XAccountId:
    return XAccountId(uuid4())


def _effect() -> EffectId:
    return EffectId(uuid4())


def _json(status: int, payload: object) -> object:
    from kazsocial.modules.security.ports import OutboundResponse

    return OutboundResponse(
        status=status, headers={"content-type": "application/json"},
        body=json.dumps(payload).encode("utf-8"),
    )


class _Http:
    def __init__(self, answer: object) -> None:
        self.answer = answer
        self.sent: list[object] = []

    async def request(self, ctx: object, request: object) -> object:
        del ctx
        self.sent.append(request)
        answer = self.answer
        if isinstance(answer, BaseException):
            raise answer
        return answer


class _Secrets:
    async def resolve(self, ctx: object, ref: object) -> object:
        del ctx, ref
        from kazsocial.modules.security.ports import SecretValue

        return SecretValue(_TOKEN)


class _Accounts:
    def __init__(self, ref: object) -> None:
        self.ref = ref

    async def current_token(self, ctx: object, account_id: object, kind: object) -> object:
        from kazsocial.modules.networks.x.ports import XSecretRef, XTokenId, XTokenRecord

        del ctx
        return XTokenRecord(
            id=XTokenId(uuid4()), account_id=account_id, kind=kind,
            access_ref=XSecretRef(self.ref.uri()),  # type: ignore[attr-defined]
        )


def _client(http: _Http):
    from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
    from kazsocial.modules.security.ports import SecretRef, SecretRefId

    ref = SecretRef(SecretRefId(uuid4()))
    return XdkApiClient({"http": http, "secrets": _Secrets(), "accounts": _Accounts(ref)})


def _query(http: _Http) -> dict[str, list[str]]:
    return parse_qs(urlsplit(http.sent[0].url).query)  # type: ignore[attr-defined]


def test_the_factory_is_the_only_place_a_client_is_made() -> None:
    """Sign-in waits for this shape. One call makes one client, and the read uses it."""
    xdk = _xdk()
    made: list[dict[str, object]] = []
    real = xdk.Client

    class _Counting(real):
        def __init__(self, *args: object, **kwargs: object) -> None:
            made.append(dict(kwargs))
            super().__init__(*args, **kwargs)

    xdk.Client = _Counting
    try:
        http = _Http(_json(200, {"data": {"id": "42", "username": "made_up", "name": "Made Up"}}))
        client = _client(http)
        ctx = _ctx()

        async def scene() -> None:
            made.clear()
            sdk = client.xdk_client(ctx, access_token="made-up-factory", delivers_nothing=True)
            try:
                assert len(made) == 1
                assert made[0].get("max_retries") == 0
                assert made[0].get("timeout")
                assert sdk.session is not None
            finally:
                sdk.session.close()
            made.clear()
            await client.get_user(ctx, _account(), XUserRef("42"))
            assert len(made) == 1
            assert made[0].get("max_retries") == 0
            assert http.sent[-1].delivers_nothing is False  # type: ignore[attr-defined]
            direct = _Http(_json(200, {"data": {}}))
            fresh = _client(direct)
            opened = fresh.xdk_client(ctx, delivers_nothing=True)
            try:
                await asyncio.to_thread(opened.session.get, "https://api.x.com/2/users/me", timeout=1)
            finally:
                opened.session.close()
            assert direct.sent[-1].delivers_nothing is True  # type: ignore[attr-defined]
            assert urlsplit(direct.sent[-1].url).netloc == "api.x.com"  # type: ignore[attr-defined]

        asyncio.run(scene())
    finally:
        xdk.Client = real


def test_sdk_calls_do_not_wait_on_the_default_executor() -> None:
    """The pinned client looks up names on the default executor. SDK calls have their own."""
    _xdk()
    http = _Http(_json(200, {"data": {"id": "42", "username": "made_up", "name": "Made Up"}}))
    client = _client(http)
    gate = threading.Event()
    started = threading.Event()

    def occupy() -> None:
        started.set()
        gate.wait(5)

    blocked = ThreadPoolExecutor(max_workers=1)

    async def scene() -> None:
        loop = asyncio.get_running_loop()
        loop.set_default_executor(blocked)
        blocked.submit(occupy)
        assert started.wait(2)
        await asyncio.wait_for(
            client.get_user(_ctx(), _account(), XUserRef("42")), timeout=2,
        )

    try:
        asyncio.run(scene())
    finally:
        gate.set()
        blocked.shutdown(wait=False)
        client.close()
    assert client._workers._shutdown  # type: ignore[attr-defined]
    with pytest.raises(DeliveryNotStarted) as caught:
        asyncio.run(client.get_user(_ctx(), _account(), XUserRef("42")))
    assert "closed" in caught.value.safe_message.lower() or "مغلق" in caught.value.safe_message


def test_a_read_sends_the_fields_that_fill_the_record() -> None:
    _xdk()
    body = {"data": {
        "id": "9001", "text": "A made-up harbour note", "author_id": "42",
        "conversation_id": "8000", "created_at": "2026-01-02T03:04:05Z",
        "lang": "en", "in_reply_to_user_id": "43",
        "referenced_posts": [{"type": "replied_to", "id": "7000"}],
        "public_metrics": {
            "bookmark_count": 0, "impression_count": 1, "like_count": 1,
            "quote_count": 0, "reply_count": 0, "repost_count": 0,
        },
    }}
    http = _Http(_json(200, body))
    post = asyncio.run(_client(http).get_post(_ctx(), _account(), XPostRef("9001")))
    query = _query(http)
    assert "author_id" in query["expansions"][0]
    assert "referenced_posts" in query["expansions"][0]
    assert "conversation_id" in query["post.fields"][0]
    assert "created_at" in query["post.fields"][0]
    assert post is not None
    assert post.author == XUserRef("42")
    assert post.conversation_id == XPostRef("8000")
    assert post.referenced[0].post == XPostRef("7000")
    assert post.in_reply_to_user == XUserRef("43")

    http = _Http(_json(200, {"data": [
        {"id": "9001", "text": "one", "author_id": "42", "conversation_id": "8000"},
    ]}))
    posts = asyncio.run(_client(http).get_posts(_ctx(), _account(), (XPostRef("9001"),)))
    query = _query(http)
    assert "author_id" in query["expansions"][0]
    assert posts[0].author == XUserRef("42")
    assert posts[0].conversation_id == XPostRef("8000")

    asked = XFieldSet(post_fields=("lang",), expansions=("author_id",))
    http = _Http(_json(200, body))
    asyncio.run(_client(http).get_post(_ctx(), _account(), XPostRef("9001"), fields=asked))
    query = _query(http)
    assert query["post.fields"] == ["lang"]
    assert query["expansions"] == ["author_id"]
    assert "conversation_id" not in query.get("post.fields", [""])[0]


def test_a_user_read_sends_the_fields_that_fill_the_user() -> None:
    _xdk()
    body = {"data": {
        "id": "42", "username": "made_up", "name": "Made Up",
        "description": "A made-up bio", "created_at": "2020-01-02T03:04:05Z",
        "protected": False, "verified_type": "none", "parody": False,
        "location": "Harbour", "url": "https://example.invalid/made",
        "profile_image_url": "https://example.invalid/made.png",
        "public_metrics": {
            "followers_count": 1, "following_count": 2, "listed_count": 0, "post_count": 3,
        },
    }}
    http = _Http(_json(200, body))
    user = asyncio.run(_client(http).get_user(_ctx(), _account(), XUserRef("42")))
    query = _query(http)
    fields = query["user.fields"][0]
    for name in ("username", "name", "description", "created_at", "protected", "verified_type"):
        assert name in fields
    assert user is not None
    assert user.username == "made_up" and user.description == "A made-up bio"
    assert user.created_at is not None and user.public_metrics["followers_count"] == 1

    asked = XFieldSet(user_fields=("username",))
    http = _Http(_json(200, {"data": {"id": "42", "username": "made_up", "name": ""}}))
    asyncio.run(_client(http).get_user(_ctx(), _account(), XUserRef("42"), fields=asked))
    assert _query(http)["user.fields"] == ["username"]

    http = _Http(_json(200, body))
    asyncio.run(_client(http).me(_ctx(), _account()))
    assert "description" in _query(http)["user.fields"][0]
    http = _Http(_json(200, body))
    asyncio.run(_client(http).get_user_by_username(_ctx(), _account(), "made_up"))
    assert "description" in _query(http)["user.fields"][0]


def test_a_not_sent_write_says_what_stopped_it() -> None:
    _xdk()
    http = _Http(DeliveryNotStarted("The connection failed. فشل الاتصال.", reason="connect"))
    with pytest.raises(DeliveryNotStarted) as caught:
        asyncio.run(_client(http).create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
        ))
    assert caught.value.safe_message == "The connection failed. فشل الاتصال."
    assert caught.value.reason == "connect"
    assert "لا يطابق" not in caught.value.safe_message
    assert http.sent == []


# -- the network ----------------------------------------------------------------


def _permit(ctx: Context, action: str, account: ConnectedAccountId) -> Permit:
    now = datetime.now(timezone.utc)
    return Permit(
        id=uuid4(), tenant_id=ctx.tenant_id, action=action, network="x.network",
        account=str(account), decision_id=uuid4(), issued_at=now,
        expires_at=now + timedelta(seconds=20),
    )


def _connected(external: str = "100") -> ConnectedAccount:
    return ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=WorkspaceId(uuid4()),
        network=NetworkId("x.network"), external_id=external, handle="madeup",
        status=AccountStatus.CONNECTED, connected_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        display_name="Made Up",
    )


class _Store:
    def __init__(self, account: ConnectedAccount) -> None:
        self.account = account

    async def get_account(self, ctx: object, account_id: object) -> ConnectedAccount:
        del ctx, account_id
        return self.account


class _Journal:
    def __init__(self, record: EffectRecord | None) -> None:
        self.record = record

    async def get(self, ctx: object, effect_id: object) -> EffectRecord | None:
        del ctx, effect_id
        return self.record


class _Quota:
    def __init__(self, *, full: bool = False) -> None:
        self.full = full
        self.reserved = 0
        self.confirmed: list[str] = []
        self.released: list[str] = []
        self.marked: list[str] = []

    async def reserve(self, ctx: object, account_id: object, kind: object, text: str, *, at: object):
        del ctx, account_id, text, at
        if self.full:
            raise QuotaExceeded("No post is left. لم تبقَ منشورات.", quota="x.post")
        self.reserved += 1
        assert kind in {XPublicationKind.POST, XPublicationKind.REPLY}
        now = datetime.now(timezone.utc)
        return XQuotaReservation(
            id=XQuotaEntryId(uuid4()), account_id=XAccountId(uuid4()), kind=kind,
            text_hash="made-up", reserved_at=now,
        )

    async def confirm(self, ctx: object, reservation_id: object, post: object, publication_id: object = None) -> None:
        del ctx, reservation_id, publication_id
        self.confirmed.append(str(post))

    async def release(self, ctx: object, reservation_id: object, reason: str) -> None:
        del ctx, reservation_id
        self.released.append(reason)

    async def mark_post_deleted(self, ctx: object, account_id: object, post: object) -> bool:
        del ctx, account_id
        self.marked.append(str(post))
        return True

    async def record_external(self, ctx: object, account_id: object, kind: object, post: object, text: str, *, at: object) -> None:
        del ctx, account_id, kind, text, at
        self.confirmed.append(str(post))


class _Rows:
    """The publication's draft, as the real tables would return it."""

    def __init__(self, text: str, reply_to: str | None = None) -> None:
        self.text = text
        self.reply_to = reply_to
        self.sql: list[str] = []

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        return await work(self)  # type: ignore[operator]

    async def fetch_one(self, sql: str, params: object = ()) -> dict[str, object] | None:
        del params
        self.sql.append(sql)
        if "conv_draft_versions" not in sql:
            return None
        return {"text": self.text, "reply_to": self.reply_to}

    async def fetch_value(self, sql: str, params: object = ()) -> object:
        del sql, params
        return None


def _post(post_id: str, author: str, text: str, *, reply_to: str | None = None, at: datetime | None = None) -> XPost:
    referenced = () if reply_to is None else (XReferencedPost("replied_to", XPostRef(reply_to)),)
    return XPost(
        id=XPostRef(post_id), text=text, author=XUserRef(author),
        created_at=at or datetime(2026, 6, 1, tzinfo=timezone.utc),
        conversation_id=XPostRef(reply_to or post_id), referenced=referenced,
    )


def _dm(event_id: str, sender: str, text: str) -> XDmEvent:
    return XDmEvent(
        id=XDmEventRef(event_id), kind="MessageCreate", sender=XUserRef(sender), text=text,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        conversation=XDmConversationRef("100-7"),
    )


class _Api:
    def __init__(self) -> None:
        self.mention_pages: list[XPage] = [XPage()]
        self.dm_pages: list[XPage] = [XPage()]
        self.fail_mention_page: int | None = None
        self._mention_failed = False
        self.calls: list[tuple[str, object]] = []
        self.write: EffectResult | BaseException | None = None
        self.found: XPost | None = None
        self.timeline: list[dict[str, object]] = []

    async def mentions(self, ctx: object, account_id: object, user: object, *, opts: object = None) -> XPage:
        del ctx, account_id, user
        token = getattr(opts, "page_token", None)
        index = 0 if not token else int(token)
        self.calls.append(("mentions", index))
        if self.fail_mention_page == index and not self._mention_failed:
            self._mention_failed = True
            raise DeliveryUnknown("The page timed out. انتهت مهلة الصفحة.")
        return self.mention_pages[index]

    async def dm_events(self, ctx: object, account_id: object, *, opts: object = None) -> XPage:
        del ctx, account_id
        token = getattr(opts, "page_token", None)
        index = 0 if not token else int(token)
        self.calls.append(("dms", index))
        return self.dm_pages[index]

    async def _write(self, name: str, effect_id: object) -> EffectResult:
        self.calls.append((name, effect_id))
        if isinstance(self.write, BaseException):
            raise self.write
        assert isinstance(self.write, EffectResult)
        return self.write

    async def create_post(self, ctx: object, account_id: object, post: object, *, effect_id: object) -> EffectResult:
        del ctx, account_id, post
        return await self._write("create_post", effect_id)

    async def reply_to_post(self, ctx: object, account_id: object, in_reply_to: object, post: object, *, effect_id: object) -> EffectResult:
        del ctx, account_id, in_reply_to, post
        return await self._write("reply_to_post", effect_id)

    async def send_dm(self, ctx: object, account_id: object, participant: object, message: object, *, effect_id: object) -> EffectResult:
        del ctx, account_id, participant, message
        return await self._write("send_dm", effect_id)

    async def delete_post(self, ctx: object, account_id: object, post_ref: object, *, effect_id: object) -> EffectResult:
        del ctx, account_id, post_ref
        return await self._write("delete_post", effect_id)

    async def get_post(self, ctx: object, account_id: object, post_ref: object, *, fields: object = None) -> XPost | None:
        del ctx, account_id, post_ref, fields
        self.calls.append(("get_post", None))
        return self.found

    async def call(self, ctx: object, account_id: object, operation_id: str, params: object = None, body: object = None, *, auth: object = None, effect_id: object = None) -> object:
        del ctx, account_id, body, auth, effect_id
        from kazsocial.modules.networks.x.ports import XApiResponse

        self.calls.append((operation_id, params))
        return XApiResponse(status=200, data=list(self.timeline), meta={})


def _network(account: ConnectedAccount, api: _Api, quota: _Quota | None = None, journal: _Journal | None = None, rows: _Rows | None = None):
    from kazsocial.modules.networks.x.adapters.network import XNetwork

    config: dict[str, object] = {"store": _Store(account), "api": api, "journal": journal or _Journal(None)}
    if quota is not None:
        config["quota"] = quota
    if rows is not None:
        config["database"] = rows
    return XNetwork(config)


def _content(effect: EffectId, text: str = "A made-up harbour note") -> OutgoingContent:
    return OutgoingContent(text=text, language="en", extras={"effect_id": effect})


def test_fetch_new_keeps_every_page_and_leaves_our_posts_out() -> None:
    account = _connected("100")
    api = _Api()
    api.mention_pages = [
        XPage(items=(
            _post("30", "7", "hello @madeup"),
            _post("25", "100", "our own note"),
            _post("20", "8", "a reply @madeup", reply_to="30"),
        ), next_token="1", includes={"users": [
            {"id": "7", "username": "sam", "name": "Sam"},
            {"id": "8", "username": "beth", "name": "Beth"},
        ]}),
        XPage(items=(_post("10", "9", "older @madeup"),), includes={"users": [
            {"id": "9", "username": "cara", "name": "Cara"},
        ]}),
    ]
    api.dm_pages = [
        XPage(items=(
            _dm("77", "7", "a made-up message"),
            _dm("76", "100", "our own message"),
            XDmEvent(id=XDmEventRef("75"), kind="ParticipantsJoin", sender=XUserRef("7"), text=""),
        ), next_token="1"),
        XPage(items=(_dm("70", "8", "the next message"),)),
    ]
    api.fail_mention_page = 1
    network = _network(account, api)
    ctx = _ctx()
    first = asyncio.run(network.fetch_new(ctx, account.id, None))
    mention_ids = [item.external_id for item in first.interactions if item.visibility is Visibility.PUBLIC]
    assert mention_ids == ["30", "20"]
    assert all(item.external_user_id != "100" for item in first.interactions)
    assert first.cursor
    kinds = {item.external_id: item.kind for item in first.interactions}
    assert kinds["30"] == "conversations.mention"
    assert kinds["20"] == "conversations.public_reply"
    assert first.interactions[0].handle == "sam"
    second = asyncio.run(network.fetch_new(ctx, account.id, first.cursor))
    ids = {item.external_id for item in second.interactions}
    assert "10" in ids and "70" in ids and "77" in ids
    assert "25" not in ids and "76" not in ids and "75" not in ids
    assert "30" not in ids and "20" not in ids
    private = [item for item in second.interactions if item.visibility is Visibility.PRIVATE]
    assert private and all(item.kind == "conversations.private_message" for item in private)
    third = asyncio.run(network.fetch_new(ctx, account.id, second.cursor))
    assert third.interactions == ()
    assert third.cursor


def test_a_disconnected_account_is_not_asked() -> None:
    account = _connected()
    account = ConnectedAccount(
        id=account.id, workspace_id=account.workspace_id, network=account.network,
        external_id=account.external_id, handle=account.handle, status=AccountStatus.DISCONNECTED,
        connected_at=account.connected_at,
    )
    api = _Api()
    result = asyncio.run(_network(account, api).fetch_new(_ctx(), account.id, None))
    assert result.interactions == ()
    assert result.cursor
    assert api.calls == []


def test_sends_reserve_confirm_and_never_release_an_unknown() -> None:
    account = _connected()
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = EffectResult(Outcome.DONE, effect, "9001")
    quota = _Quota()
    network = _network(account, api, quota)
    done = asyncio.run(network.publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect),
    ))
    assert done.outcome is Outcome.DONE and done.external_id == "9001"
    assert quota.reserved == 1 and quota.confirmed == ["9001"] and quota.released == []

    effect = _effect()
    api.write = EffectResult(Outcome.REFUSED, effect, detail="X refused this (400). رفض X هذا (400).")
    quota = _Quota()
    refused = asyncio.run(_network(account, api, quota).reply(
        ctx, _permit(ctx, "conversations.reply", account.id), account.id, "7000", _content(effect),
    ))
    assert refused.outcome is Outcome.REFUSED and refused.external_id is None
    assert quota.confirmed == [] and quota.released

    effect = _effect()
    api.write = EffectResult(Outcome.UNKNOWN, effect, detail="X did not say.")
    quota = _Quota()
    unknown = asyncio.run(_network(account, api, quota).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect),
    ))
    assert unknown.outcome is Outcome.UNKNOWN
    assert quota.reserved == 1 and quota.confirmed == [] and quota.released == []

    effect = _effect()
    api.write = EffectResult(Outcome.DONE, effect, "77")
    quota = _Quota()
    private = asyncio.run(_network(account, api, quota).send_private(
        ctx, _permit(ctx, "conversations.send_private", account.id), account.id, "7", _content(effect, "A made-up message"),
    ))
    assert private.outcome is Outcome.DONE and private.external_id == "77"
    assert quota.reserved == 0

    effect = _effect()
    api.write = EffectResult(Outcome.DONE, effect, "9001")
    quota = _Quota()
    deleted = asyncio.run(_network(account, api, quota).delete(
        ctx, _permit(ctx, "conversations.delete", account.id), account.id, "9001",
    ))
    assert deleted.outcome is Outcome.DONE and deleted.external_id == "9001"
    assert quota.marked == ["9001"] and quota.released == [] and quota.reserved == 0


def test_a_send_that_never_left_releases_the_slot() -> None:
    account = _connected()
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = ContentGone("X says the post being answered is gone. يقول X إن المنشور لم يعد موجودا.")
    quota = _Quota()
    with pytest.raises(ContentGone):
        asyncio.run(_network(account, api, quota).reply(
            ctx, _permit(ctx, "conversations.reply", account.id), account.id, "7000", _content(effect),
        ))
    assert quota.released and quota.confirmed == []


def test_a_full_ledger_and_a_long_post_send_nothing() -> None:
    account = _connected()
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = EffectResult(Outcome.DONE, effect, "9001")
    quota = _Quota(full=True)
    refused = asyncio.run(_network(account, api, quota).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect),
    ))
    assert refused.outcome is Outcome.REFUSED and api.calls == [] and quota.reserved == 0
    long = "a" * 281
    api2 = _Api()
    api2.write = EffectResult(Outcome.DONE, effect, "9001")
    again = asyncio.run(_network(account, api2, _Quota()).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect, long),
    ))
    assert again.outcome is Outcome.REFUSED and api2.calls == []


def test_a_permit_that_does_not_cover_the_send_is_refused() -> None:
    account = _connected()
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = EffectResult(Outcome.DONE, effect, "9001")
    result = asyncio.run(_network(account, api).reply(
        ctx, _permit(ctx, "conversations.send_private", account.id), account.id, "7000", _content(effect),
    ))
    assert result.outcome is Outcome.REFUSED and api.calls == []


def test_reconcile_says_only_what_a_read_of_our_posts_can_prove() -> None:
    account = _connected("100")
    ctx = _ctx()
    effect = _effect()
    when = datetime(2026, 6, 2, tzinfo=timezone.utc)
    record = EffectRecord(
        id=effect, kind="conversations.reply", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="made-up-key", attempt=1,
        created_at=when, external_id="9001",
    )
    api = _Api()
    api.found = _post("9001", "100", "A made-up harbour note", at=when)
    done = asyncio.run(_network(account, api, journal=_Journal(record)).reconcile(ctx, account.id, effect))
    assert done.outcome is Outcome.DONE and done.external_id == "9001"

    api.found = None
    unknown = asyncio.run(_network(account, api, journal=_Journal(record)).reconcile(ctx, account.id, effect))
    assert unknown.outcome is Outcome.UNKNOWN and unknown.external_id is None

    record = EffectRecord(
        id=effect, kind="conversations.publish", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="made-up-key", attempt=1,
        created_at=when,
    )
    rows = _Rows("A made-up harbour note")
    api.timeline = [{
        "id": "9002", "text": "A made-up harbour note", "author_id": "100",
        "created_at": "2026-06-02T00:00:01Z",
    }]
    proved = asyncio.run(_network(
        account, api, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert proved.outcome is Outcome.DONE and proved.external_id == "9002"
    assert rows.sql and "conv_publications" in rows.sql[0] and "conv_draft_versions" in rows.sql[0]
    assert "in_reply_to_id" in rows.sql[0] and "current_version" in rows.sql[0]

    api.timeline = [
        {"id": "9002", "text": "A made-up harbour note", "author_id": "100", "created_at": "2026-06-02T00:00:01Z"},
        {"id": "9003", "text": "A made-up harbour note", "author_id": "100", "created_at": "2026-06-02T00:00:02Z"},
    ]
    unsure = asyncio.run(_network(
        account, api, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert unsure.outcome is Outcome.UNKNOWN

    api.timeline = []
    absent = asyncio.run(_network(
        account, api, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert absent.outcome is Outcome.UNKNOWN


def test_the_weighted_count_is_xs_and_the_port_cannot_carry_it() -> None:
    from kazsocial.modules.networks.x.adapters import network as mod

    assert mod.weighted_length("a") == 1
    assert mod.weighted_length("مرحبا") == 5
    assert mod.weighted_length("あ") == 2
    assert mod.weighted_length("https://example.com/a/very/long/path/that/passes/forty") == 23
    assert mod.weighted_length("hi https://example.com/a/very/long/path.") == 27
    assert mod.weighted_length("👍🏽") == 2
    assert mod.weighted_length("👨‍👩‍👧‍👦") == 2
    account = _connected()
    caps = asyncio.run(_network(account, _Api()).capabilities(_ctx(), account.id))
    assert caps.max_text_length is None
    assert caps.extras["weighted_maximum"] == 280
    assert caps.extras["url_weight"] == 23
    assert caps.extras["intake"] == "polling"


def test_fetch_new_is_wired_and_the_class_was_already_wired() -> None:
    found = {opt.id: opt for opt in OPTIONS}
    assert found["x.network"].status is Status.WIRED
    assert found["x.network.fetch_new"].status is Status.WIRED
    from kazsocial.modules.networks.x.adapters.network import XNetwork

    network = XNetwork({})
    with pytest.raises(Exception) as caught:
        asyncio.run(network.disconnect(_ctx(), ConnectedAccountId(uuid4())))
    assert type(caught.value).__name__ == "NotWired"
