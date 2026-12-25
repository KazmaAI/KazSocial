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
    ContentGone, DeliveryNotStarted, DeliveryUnknown, NotRecorded, QuotaExceeded,
    RefusedBeforeEffect,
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


def _json(status: int, payload: object, headers: dict[str, str] | None = None) -> object:
    from kazsocial.modules.security.ports import OutboundResponse

    sent = {"content-type": "application/json"}
    if headers:
        sent.update(headers)
    return OutboundResponse(
        status=status, headers=sent, body=json.dumps(payload).encode("utf-8"),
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
        self.saved: list[AccountStatus] = []

    async def get_account(self, ctx: object, account_id: object) -> ConnectedAccount:
        del ctx, account_id
        return self.account

    async def save_account(self, ctx: object, account: ConnectedAccount) -> ConnectedAccountId:
        del ctx
        self.account = account
        self.saved.append(account.status)
        return account.id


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
        self.kinds: list[object] = []
        self.texts: list[str] = []
        self.external: list[tuple[object, str]] = []
        self.duplicate = False
        self.reads: list[tuple[str, int]] = []
        self.fail_read = False

    async def reserve(self, ctx: object, account_id: object, kind: object, text: str, *, at: object):
        del ctx, account_id, at
        if self.duplicate:
            raise RefusedBeforeEffect(
                "This text was posted recently. نُشر هذا النص قريبا.", reason="duplicate_post",
            )
        if self.full:
            raise QuotaExceeded("No post is left. لم تبقَ منشورات.", quota="x.post")
        self.reserved += 1
        self.kinds.append(kind)
        self.texts.append(text)
        assert kind in {XPublicationKind.POST, XPublicationKind.REPLY}
        now = datetime.now(timezone.utc)
        return XQuotaReservation(
            id=XQuotaEntryId(uuid4()), account_id=XAccountId(uuid4()), kind=kind,
            text_hash="made-up", reserved_at=now,
        )

    async def confirm(
        self, ctx: object, reservation_id: object, post: object, publication_id: object = None,
    ) -> None:
        del ctx, reservation_id, publication_id
        self.confirmed.append(str(post))

    async def release(self, ctx: object, reservation_id: object, reason: str) -> None:
        del ctx, reservation_id
        self.released.append(reason)

    async def mark_post_deleted(self, ctx: object, account_id: object, post: object) -> bool:
        del ctx, account_id
        self.marked.append(str(post))
        return True

    async def record_external(
        self, ctx: object, account_id: object, kind: object, post: object, text: str, *, at: object,
    ) -> None:
        del ctx, account_id, at
        self.external.append((kind, text, str(post)))

    async def record_read(
        self, ctx: object, account_id: object, operation_id: str, units: int,
    ) -> None:
        del ctx, account_id
        if self.fail_read:
            raise OSError("ledger")
        self.reads.append((operation_id, units))


class _Rows:
    """The publication's draft, as the real tables would return it.

    The text is the version the call names. Another version is not this text.
    """

    def __init__(self, text: str, reply_to: str | None = None, version: int = 1) -> None:
        self.text = text
        self.reply_to = reply_to
        self.version = version
        self.sql: list[str] = []
        self.params: list[object] = []

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx
        return await work(self)  # type: ignore[operator]

    async def fetch_one(self, sql: str, params: object = ()) -> dict[str, object] | None:
        self.sql.append(sql)
        self.params.append(params)
        if "kazsocial_draft_of_effect" not in sql:
            return None
        if not isinstance(params, tuple) or len(params) < 4 or params[3] != self.version:
            return None
        return {"text": self.text, "reply_to": self.reply_to}

    async def fetch_value(self, sql: str, params: object = ()) -> object:
        del sql, params
        return None


def _post(
    post_id: str, author: str, text: str, *, reply_to: str | None = None, at: datetime | None = None,
) -> XPost:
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
        self.user = None
        self.timeline: list[dict[str, object]] = []
        self.by_operation: dict[str, object] = {}
        self.fail_operations: set[str] = set()
        self.operation_script: dict[str, list[object]] = {}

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

    async def create_post(
        self, ctx: object, account_id: object, post: object, *, effect_id: object,
    ) -> EffectResult:
        del ctx, account_id, post
        return await self._write("create_post", effect_id)

    async def reply_to_post(
        self, ctx: object, account_id: object, in_reply_to: object, post: object, *, effect_id: object,
    ) -> EffectResult:
        del ctx, account_id, in_reply_to, post
        return await self._write("reply_to_post", effect_id)

    async def send_dm(
        self, ctx: object, account_id: object, participant: object, message: object,
        *, effect_id: object,
    ) -> EffectResult:
        del ctx, account_id, participant, message
        return await self._write("send_dm", effect_id)

    async def delete_post(
        self, ctx: object, account_id: object, post_ref: object, *, effect_id: object,
    ) -> EffectResult:
        del ctx, account_id, post_ref
        return await self._write("delete_post", effect_id)

    async def get_post(
        self, ctx: object, account_id: object, post_ref: object, *, fields: object = None,
    ) -> XPost | None:
        del ctx, account_id, fields
        self.calls.append(("get_post", str(post_ref)))
        return self.found

    async def get_user(self, ctx: object, account_id: object, user: object, *, fields: object = None):
        del ctx, account_id, user, fields
        self.calls.append(("get_user", None))
        return getattr(self, "user", None)

    async def call(
        self, ctx: object, account_id: object, operation_id: str, params: object = None,
        body: object = None, *, auth: object = None, effect_id: object = None,
    ) -> object:
        del ctx, account_id, body, auth, effect_id
        from kazsocial.modules.networks.x.ports import XApiResponse

        self.calls.append((operation_id, params))
        script = self.operation_script.get(operation_id)
        if script:
            answer = script.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return answer
        if operation_id in self.fail_operations:
            raise DeliveryUnknown("The read timed out. انتهت مهلة القراءة.")
        if operation_id in self.by_operation:
            return self.by_operation[operation_id]
        return XApiResponse(status=200, data=list(self.timeline), meta={})


def _network(
    account: ConnectedAccount, api: _Api, quota: _Quota | None = None,
    journal: _Journal | None = None, rows: _Rows | None = None, **extra: object,
):
    from kazsocial.modules.networks.x.adapters.network import XNetwork

    config: dict[str, object] = {
        "store": _Store(account), "api": api, "journal": journal or _Journal(None),
    }
    if quota is not None:
        config["quota"] = quota
    if rows is not None:
        config["database"] = rows
    config.update(extra)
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
        ctx, _permit(ctx, "conversations.send_private", account.id), account.id, "7",
        _content(effect, "A made-up message"),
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
        status=EffectStatus.UNKNOWN, idempotency_key="conversations.publish:made-up:1",
        attempt=1, created_at=when,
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
    assert rows.sql and "kazsocial_draft_of_effect" in rows.sql[0]
    assert "conv_" not in rows.sql[0]

    api.timeline = [
        {
            "id": "9002", "text": "A made-up harbour note", "author_id": "100",
            "created_at": "2026-06-02T00:00:01Z",
        },
        {
            "id": "9003", "text": "A made-up harbour note", "author_id": "100",
            "created_at": "2026-06-02T00:00:02Z",
        },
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


def test_the_weighted_count_is_what_x_compares_with_280() -> None:
    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.modules.networks.x.adapters import network as mod

    assert mod.weighted_length("a") == 1
    assert mod.weighted_length("مرحبا") == 5
    assert mod.weighted_length("あ") == 2
    assert mod.weighted_length("https://example.com/a/very/long/path/that/passes/forty") == 23
    assert mod.weighted_length("hi https://example.com/a/very/long/path.") == 27
    assert mod.weighted_length("👍🏽") == 2
    assert mod.weighted_length("👨‍👩‍👧‍👦") == 2
    account = _connected()
    network = _network(account, _Api())
    ctx = _ctx()
    caps = asyncio.run(network.capabilities(ctx, account.id))
    assert caps.max_text_length == 280
    assert asyncio.run(network.text_length(ctx, "あ")) == 2
    assert asyncio.run(network.text_length(ctx, "مرحبا")) == 5
    # A platform that sets nothing still counts UTF-16, as the desk does today.
    assert asyncio.run(NetworkPort.text_length(object(), ctx, "あ")) == 1
    assert asyncio.run(NetworkPort.text_length(object(), ctx, "مرحبا")) == 5
    assert asyncio.run(NetworkPort.text_length(object(), ctx, None)) == 0
    assert caps.extras["intake"] == "polling"


def test_fetch_new_is_wired_and_the_client_option_stays_a_stub() -> None:
    found = {opt.id: opt for opt in OPTIONS}
    assert found["x.network"].status is Status.WIRED
    assert found["x.network.fetch_new"].status is Status.WIRED
    assert found["x.api.client.xdk"].status is Status.STUB


_NOT_FOUND = "https://api.x.com/2/problems/resource-not-found"


def test_reconcile_counts_the_proved_post_with_its_text_and_kind() -> None:
    account = _connected("100")
    ctx = _ctx()
    effect = _effect()
    when = datetime(2026, 6, 2, tzinfo=timezone.utc)
    record = EffectRecord(
        id=effect, kind="conversations.reply", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="conversations.reply:made-up:1",
        attempt=1, created_at=when,
    )
    rows = _Rows("A made-up harbour note", reply_to="7000")
    api = _Api()
    api.timeline = [{
        "id": "9002", "text": "A made-up harbour note", "author_id": "100",
        "created_at": "2026-06-02T00:00:01Z",
        "referenced_posts": [{"type": "replied_to", "id": "7000"}],
    }]
    quota = _Quota()
    proved = asyncio.run(_network(
        account, api, quota, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert proved.outcome is Outcome.DONE and proved.external_id == "9002"
    assert quota.external == [(XPublicationKind.REPLY, "A made-up harbour note", "9002")]
    assert quota.released == []
    assert rows.params and rows.params[0][3] == 1


def test_reconcile_uses_the_version_that_was_sent() -> None:
    """A later edit of the draft is not what went out."""
    account = _connected("100")
    ctx = _ctx()
    effect = _effect()
    when = datetime(2026, 6, 2, tzinfo=timezone.utc)
    record = EffectRecord(
        id=effect, kind="conversations.publish", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="conversations.publish:made-up:1:e2",
        attempt=1, created_at=when,
    )
    rows = _Rows("the sent words", version=1)
    api = _Api()
    api.timeline = [{
        "id": "9002", "text": "the sent words", "author_id": "100",
        "created_at": "2026-06-02T00:00:01Z",
    }, {
        "id": "9003", "text": "edited later", "author_id": "100",
        "created_at": "2026-06-02T00:00:02Z",
    }]
    proved = asyncio.run(_network(
        account, api, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert proved.outcome is Outcome.DONE and proved.external_id == "9002"
    assert rows.params and rows.params[0][3] == 1

    bare = EffectRecord(
        id=effect, kind="conversations.publish", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="made-up-key", attempt=1,
        created_at=when,
    )
    missed = asyncio.run(_network(
        account, api, journal=_Journal(bare), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert missed.outcome is Outcome.UNKNOWN

    from pathlib import Path

    sql = Path(
        "src/kazsocial/modules/conversations/migrations/0070_sent_version.sql",
    ).read_text(encoding="utf-8")
    assert "v.number = p_version" in sql
    assert "current_version" not in sql


def test_a_new_post_is_published_and_an_uninvited_mention_is_refused() -> None:
    """Kind POST, with no reply target, uses publish and then reconcile.

    A mention of someone who did not write to us is refused. Deleting one
    of our posts returns the outcome the call gave.
    """
    from kazsocial.modules.conversations.ports import ProposedAction
    from kazsocial.modules.networks.x.kinds import ACTION_METHODS

    assert ("conversations.publish", "publish", "new") in ACTION_METHODS
    assert ("conversations.delete", "delete", "external") in ACTION_METHODS

    account = _connected("100")
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = EffectResult(Outcome.UNKNOWN, effect, detail="X did not say.")
    quota = _Quota()
    sent = asyncio.run(_network(account, api, quota).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect, "A new note"),
    ))
    assert sent.outcome is Outcome.UNKNOWN
    assert [name for name, _arg in api.calls] == ["create_post"]
    assert quota.released == []

    when = datetime(2026, 6, 2, tzinfo=timezone.utc)
    record = EffectRecord(
        id=effect, kind="conversations.publish", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="conversations.publish:made-up:1",
        attempt=1, created_at=when,
    )
    rows = _Rows("A new note")
    api.timeline = [{
        "id": "9100", "text": "A new note", "author_id": "100",
        "created_at": "2026-06-02T00:00:01Z",
    }]
    proved = asyncio.run(_network(
        account, api, quota, journal=_Journal(record), rows=rows,
    ).reconcile(ctx, account.id, effect))
    assert proved.outcome is Outcome.DONE and proved.external_id == "9100"
    assert quota.external[-1][0] is XPublicationKind.POST
    assert rows.params and rows.params[-1][3] == 1

    class _Db:
        async def transaction(self, ctx: object, work: object) -> object:
            del ctx
            return await work(self)

        async def fetch_value(self, sql: str, params: object = ()) -> object:
            del params
            if "automated_label" in sql:
                return "present"
            if "remaining" in sql:
                return 5
            return None

    network = _network(account, _Api())
    network.config["database"] = _Db()
    network.config["store"] = _Store(account)

    async def verdicts(text: str, action: str = "conversations.publish"):
        found = await network.check(ctx, ProposedAction(
            action=action, account_id=account.id, text=text,
        ))
        return {item.floor_id: item.allowed for item in found}

    plain = asyncio.run(verdicts("A new note"))
    assert plain["x.floor.engaged_first"] is True
    assert plain["x.floor.no_uninvited_mention"] is True
    named = asyncio.run(verdicts("hello @stranger"))
    assert named["x.floor.engaged_first"] is True
    assert named["x.floor.no_uninvited_mention"] is False

    api = _Api()
    for outcome, external in (
        (Outcome.DONE, "9100"), (Outcome.REFUSED, None), (Outcome.UNKNOWN, None),
    ):
        api.write = EffectResult(outcome, effect, external_id=external, detail="said")
        result = asyncio.run(_network(account, api).delete(
            ctx, _permit(ctx, "conversations.delete", account.id), account.id, "9100",
        ))
        assert result.outcome is outcome


def test_a_connected_account_keeps_the_limit_of_280() -> None:
    """X's create-post page allows more for Premium and does not say the number.

    No user field returns that account's limit, so capabilities stay at 280.
    """
    import inspect

    from kazsocial.modules.networks.x.adapters.network import XNetwork

    account = _connected()
    caps = asyncio.run(_network(account, _Api()).capabilities(_ctx(), account.id))
    assert caps.max_text_length == 280
    assert "25000" not in inspect.getsource(XNetwork.capabilities)
    assert "25_000" not in inspect.getsource(XNetwork.capabilities)



def test_a_duplicate_and_a_lost_confirm_do_not_release() -> None:
    account = _connected()
    ctx = _ctx()
    effect = _effect()
    api = _Api()
    api.write = EffectResult(Outcome.DONE, effect, "9001")
    quota = _Quota()
    quota.duplicate = True
    refused = asyncio.run(_network(account, api, quota).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect),
    ))
    assert refused.outcome is Outcome.REFUSED and api.calls == [] and quota.released == []

    quota = _Quota()
    quota_confirm = quota.confirm

    async def lost(ctx: object, reservation_id: object, post: object, publication_id: object = None):
        del ctx, reservation_id, post, publication_id
        raise NotRecorded("The line was not the one reserved. السطر ليس المحجوز.")

    quota.confirm = lost  # type: ignore[method-assign]
    del quota_confirm
    done = asyncio.run(_network(account, api, quota).publish(
        ctx, _permit(ctx, "conversations.publish", account.id), account.id, _content(effect),
    ))
    assert done.outcome is Outcome.DONE and done.external_id == "9001"
    assert quota.released == []


def test_a_post_with_no_time_is_dated_when_it_was_read() -> None:
    account = _connected("100")
    api = _Api()
    bare = XPost(id=XPostRef("40"), text="hello @madeup", author=XUserRef("7"), created_at=None)
    old = _post("11", "7", "before the connection", at=datetime(2020, 1, 1, tzinfo=timezone.utc))
    api.mention_pages = [XPage(items=(bare, old), includes={"users": [
        {"id": "7", "username": "sam", "name": "Sam"},
    ]})]
    api.dm_pages = [XPage(items=(
        XDmEvent(
            id=XDmEventRef("80"), kind="MessageCreate", sender=XUserRef("7"), text="no time",
            created_at=None, conversation=XDmConversationRef("100-7"),
        ),
    ))]
    before = datetime.now(timezone.utc)
    result = asyncio.run(_network(account, api).fetch_new(_ctx(), account.id, None))
    after = datetime.now(timezone.utc)
    found = {item.external_id: item for item in result.interactions}
    assert "11" not in found
    assert "40" in found and "80" in found
    for item in (found["40"], found["80"]):
        assert item.occurred_at != account.connected_at
        assert before <= item.occurred_at <= after


def test_the_web_disconnect_ends_activity_subscriptions_before_revoke() -> None:
    """Unknown is not_removed. Disconnecting goes on. The delete is not tried again."""
    from kazsocial.kernel.errors import DeliveryUnknown
    from kazsocial.modules.networks.x.ports import (
        XAccountStatus, XActivitySubscription, XActivitySubscriptionRef,
    )
    from kazsocial.modules.networks.x.services.accounts import XAccountService

    order: list[str] = []

    class _Records:
        def __init__(self) -> None:
            self.states: list[object] = []

        async def get_account(self, ctx: object, account_id: object):
            del ctx, account_id
            return object()

        async def set_account_status(self, ctx: object, account_id: object, status: object, detail: str = ""):
            del ctx, account_id, detail
            self.states.append(status)

        async def current_token(self, ctx: object, account_id: object, kind: object):
            del ctx, account_id, kind
            return object()

    class _Auth:
        async def oauth2_revoke(self, ctx: object, account_id: object) -> None:
            del ctx, account_id
            order.append("revoke")

    class _Activity:
        def __init__(self, fail: bool) -> None:
            self.fail = fail

        async def activity_subscriptions(self, ctx: object, account_id: object):
            del ctx, account_id
            order.append("list")
            return (XActivitySubscription(
                "post.delete", {"user_id": "100"}, id=XActivitySubscriptionRef("501"),
            ),)

        async def delete_activity_subscriptions(self, ctx: object, account_id: object, refs: object):
            del ctx, account_id
            order.append("delete")
            assert [str(item) for item in refs] == ["501"]
            if self.fail:
                raise DeliveryUnknown("X did not say. لم يقل X.")

        async def unsubscribe_account(self, ctx: object, account_id: object, webhook: object, user: object):
            del ctx, account_id, webhook, user
            order.append("old")

    records = _Records()
    activity = _Activity(True)
    service = XAccountService(_Auth(), None, records, None, None, None, None, webhooks=activity)
    found = asyncio.run(service.disconnect(_ctx(), uuid4()))
    assert found == {"revocation": "revoked", "subscription": "not_removed"}
    assert order == ["list", "delete", "revoke"]
    assert records.states[0] is XAccountStatus.DISCONNECTED
    assert "old" not in order

    order.clear()
    records.states.clear()
    done = XAccountService(
        _Auth(), None, records, None, None, None, None, webhooks=_Activity(False),
    )
    assert asyncio.run(done.disconnect(_ctx(), uuid4()))["subscription"] == "removed"
    assert order.index("delete") < order.index("revoke")


def test_disconnect_closes_here_and_says_when_x_does_not() -> None:
    from kazsocial.modules.networks.x.ports import XActivitySubscription, XActivitySubscriptionRef

    account = _connected("100")
    api = _Api()
    network = _network(account, api)
    store = network.config["store"]
    order: list[str] = []

    class _Activity:
        async def activity_subscriptions(self, ctx: object, account_id: object):
            del ctx, account_id
            order.append("list")
            return (XActivitySubscription(
                "post.delete", {"user_id": "100"}, id=XActivitySubscriptionRef("501"),
            ),)

        async def delete_activity_subscriptions(self, ctx: object, account_id: object, refs: object):
            del ctx, account_id
            order.append("delete")
            assert [str(item) for item in refs] == ["501"]
            raise DeliveryUnknown("X did not say. لم يقل X.")

    class _Auth:
        async def oauth2_revoke(self, ctx: object, account_id: object) -> None:
            del ctx
            order.append("revoke")
            assert str(account_id) == str(account.id)

    network.config["activity"] = _Activity()
    network.config["auth"] = _Auth()

    async def save(ctx: object, item: ConnectedAccount) -> ConnectedAccountId:
        order.append("local")
        return await _Store.save_account(store, ctx, item)  # type: ignore[arg-type]

    store.save_account = save  # type: ignore[method-assign]
    with pytest.raises(DeliveryUnknown):
        asyncio.run(network.disconnect(_ctx(), account.id))
    assert order[0] == "local"
    assert store.account.status is AccountStatus.DISCONNECTED
    assert "revoke" in order and order.index("local") < order.index("delete")


def test_connect_uses_sign_in_and_the_simulator_stays_on_its_path() -> None:
    from types import SimpleNamespace

    from kazsocial.modules.networks.x.ports import (
        XAccountRecord, XAppId, XAuthAttemptId, XAuthKind, XAuthorizationStart,
    )

    account = _connected()
    ctx = _ctx()
    seen: list[str] = []

    class _SignIn:
        async def start_connection(self, ctx: object, workspace_id: object, **kwargs: object):
            del ctx
            seen.append("start")
            assert kwargs.get("redirect_uri") == "https://example.invalid/back"
            assert workspace_id == account.workspace_id
            return XAuthorizationStart(
                "https://example.invalid/authorize", "made-up-state",
                XAuthAttemptId(uuid4()), XAuthKind.OAUTH2_USER,
                datetime.now(timezone.utc) + timedelta(minutes=10),
            )

        async def complete_connection(self, ctx: object, callback: object):
            del ctx
            seen.append("finish")
            assert callback.state == "made-up-state" and callback.code == "made-up-code"
            return XAccountRecord(id=XAccountId(account.id), x_app_id=XAppId(uuid4()))

    api = _Api()
    network = _network(account, api, signin=_SignIn(), app_id=uuid4())
    started = asyncio.run(network.start_connect(ctx, account.workspace_id, "https://example.invalid/back"))
    assert started.authorization_url == "https://example.invalid/authorize"
    assert started.state == "made-up-state"
    finished = asyncio.run(network.finish_connect(ctx, "made-up-state", "made-up-code"))
    assert finished.id == account.id and seen == ["start", "finish"]

    sim = _Api()
    sim._sim = {  # type: ignore[attr-defined]
        "owner": SimpleNamespace(id="100", username="madeup", name="Made Up"),
    }
    simulator = _network(account, sim)
    began = asyncio.run(simulator.start_connect(ctx, account.workspace_id, "https://example.invalid/back"))
    assert began.authorization_url.startswith("http://127.0.0.1/sim/")
    assert seen == ["start", "finish"]


def test_conversation_is_bounded_and_a_person_is_what_x_says() -> None:
    from kazsocial.modules.networks.x.ports import XApiResponse, XUser

    account = _connected("100")
    ctx = _ctx()
    api = _Api()
    root = _post("8000", "7", "the root", at=datetime(2026, 6, 1, tzinfo=timezone.utc))
    root = XPost(
        id=root.id, text=root.text, author=root.author, created_at=root.created_at,
        conversation_id=XPostRef("8000"),
    )
    api.found = root
    later = datetime(2026, 6, 2, tzinfo=timezone.utc)
    page = [
        {"id": str(9000 + index), "text": "note", "author_id": "7", "created_at": later.isoformat()}
        for index in range(101)
    ]
    api.by_operation["searchPostsRecent"] = XApiResponse(status=200, data=page, meta={})
    found = asyncio.run(_network(account, api).conversation(ctx, account.id, "8000"))
    assert len(found) <= 100
    assert found == tuple(sorted(found, key=lambda item: item.occurred_at))
    asked = [item for item in api.calls if item[0] == "searchPostsRecent"]
    assert asked and "conversation_id:8000" in str(asked[0][1])

    api.user = XUser(id=XUserRef("7"), username="sam", name="Sam", verified_type="blue")
    person = asyncio.run(_network(account, api).lookup_person(ctx, account.id, "7"))
    assert person is not None and person.handle == "sam" and person.display_name == "Sam"
    assert person.verified is True and person.suspected_bot is False
    api.user = None
    assert asyncio.run(_network(account, api).lookup_person(ctx, account.id, "7")) is None


def test_a_failed_read_is_not_a_deletion() -> None:
    from kazsocial.modules.conversations.ports import DeletionKind
    from kazsocial.modules.networks.x.ports import XApiResponse

    account = _connected()
    ids = [f"{index:03d}" for index in range(150)]

    class _Posts:
        def __init__(self) -> None:
            self.sql: list[str] = []

        async def transaction(self, ctx: object, work: object) -> object:
            del ctx
            return await work(self)  # type: ignore[operator]

        async def fetch_all(self, sql: str, params: object = ()) -> list[dict[str, str]]:
            del params
            self.sql.append(sql)
            return [{"x_post_id": item} for item in ids]

    api = _Api()
    gone = ids[99]
    api.operation_script["getPostsByIds"] = [
        XApiResponse(
            status=200, data=[{"id": item} for item in ids[:99]],
            errors=({"resource_id": gone, "type": _NOT_FOUND},),
        ),
        DeliveryUnknown("The read timed out. انتهت مهلة القراءة."),
    ]
    posts = _Posts()
    found = asyncio.run(_network(account, api, database=posts).deletions(
        _ctx(), account.id, datetime(2026, 1, 1, tzinfo=timezone.utc),
    ))
    assert [item.external_id for item in found] == [gone]
    assert all(item.kind is DeletionKind.CONTENT for item in found)
    calls = [item for item in api.calls if item[0] == "getPostsByIds"]
    assert len(calls) == 2
    assert len(calls[0][1]["ids"]) == 100  # type: ignore[index]
    assert len(calls[1][1]["ids"]) == 50  # type: ignore[index]
    assert posts.sql and "x_posts" in posts.sql[0] and "conv_" not in posts.sql[0]


def test_the_draft_lookup_is_a_conversations_function() -> None:
    import inspect
    from pathlib import Path

    from kazsocial.modules.networks.x.adapters import network as mod

    source = inspect.getsource(mod)
    for name in ("conv_publications", "conv_drafts", "conv_draft_versions", "conv_interactions"):
        assert name not in source
    migration = Path("src/kazsocial/modules/conversations/migrations/0064_draft_of_effect.sql")
    text = migration.read_text(encoding="utf-8")
    assert "kazsocial_draft_of_effect" in text
    assert "conv_publications" in text and "conv_draft_versions" in text
    assert "current_version" in text and "in_reply_to_id" in text


def test_the_desk_and_a_thread_use_the_length_they_are_given() -> None:
    from types import SimpleNamespace

    from kazsocial.modules.agent.services.drafting import _split
    from kazsocial.modules.channels.services.desk import ApprovalDesk

    measured: list[str] = []

    async def limit(ctx: object, draft_id: object) -> int:
        del ctx, draft_id
        return 3

    async def length(ctx: object, draft_id: object, text: str) -> int:
        del ctx, draft_id
        measured.append(text)
        return len(text)

    class _Database:
        async def transaction(self, ctx: object, work: object) -> object:
            del ctx
            return await work(self)  # type: ignore[operator]

        async def fetch_value(self, sql: str, params: object = ()) -> object:
            del sql, params
            return uuid4()

    desk = ApprovalDesk(_Database(), None, None, None, limit=limit, length=length)
    message = SimpleNamespace(sender_id="s", chat_id="c", external_id="e")
    connection = SimpleNamespace(id=uuid4())
    assert asyncio.run(desk._fits(_ctx(), connection, message, "hi")) is True
    assert measured == ["hi"]
    parts = _split("abcd", limit=2, units=lambda text: len(text))
    assert parts == ("ab", "cd")


def test_the_limiter_is_asked_before_the_call_and_told_the_headers_after() -> None:
    from kazsocial.modules.networks.x.ports import (
        XAccountRecord, XAppId, XBackoff, XRateLimitKey, XSecretRef, XTokenId, XTokenRecord,
    )
    from kazsocial.modules.security.ports import SecretRef, SecretRefId

    _xdk()
    app = XAppId(uuid4())
    account = _account()
    order: list[str] = []
    seen: dict[str, object] = {}

    class _Limiter:
        def __init__(self, refuse: bool = False) -> None:
            self.refuse = refuse

        async def before_call(self, ctx: object, key: XRateLimitKey) -> XBackoff:
            del ctx
            order.append("before")
            seen["sent_before"] = len(http.sent)
            seen["key"] = key
            if self.refuse:
                return XBackoff(30.0, "limited", refuse=True)
            return XBackoff(0.0)

        async def observe(self, ctx: object, key: object, status: int, headers: object) -> object:
            del ctx, key
            order.append("after")
            seen["status"] = status
            seen["headers"] = {str(name).lower(): value for name, value in headers.items()}
            return None

    class _Held:
        def __init__(self) -> None:
            self.ref = SecretRef(SecretRefId(uuid4()))

        async def current_token(self, ctx: object, account_id: object, kind: object) -> object:
            del ctx
            return XTokenRecord(
                id=XTokenId(uuid4()), account_id=account_id, kind=kind,
                access_ref=XSecretRef(self.ref.uri()),
            )

        async def get_account(self, ctx: object, account_id: object) -> XAccountRecord:
            del ctx
            return XAccountRecord(id=account_id, x_app_id=app)

    body = {"data": {
        "id": "42", "username": "made_up", "name": "Made Up",
        "public_metrics": {
            "followers_count": 1, "following_count": 1, "listed_count": 0, "post_count": 1,
        },
    }}
    http = _Http(_json(200, body, {
        "x-rate-limit-limit": "100",
        "x-rate-limit-remaining": "99",
        "x-rate-limit-reset": "1893456000",
    }))
    from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient

    client = XdkApiClient({
        "http": http, "secrets": _Secrets(), "accounts": _Held(), "rate_limit": _Limiter(),
    })
    asyncio.run(client.get_user(_ctx(), account, XUserRef("42")))
    assert order == ["before", "after"]
    assert seen["sent_before"] == 0
    assert seen["key"].app_id == app and seen["key"].operation_id  # type: ignore[attr-defined]
    assert seen["status"] == 200
    assert seen["headers"]["x-rate-limit-remaining"] == "99"  # type: ignore[index]

    http.sent.clear()
    order.clear()
    blocked = XdkApiClient({
        "http": http, "secrets": _Secrets(), "accounts": _Held(),
        "rate_limit": _Limiter(refuse=True),
    })
    with pytest.raises(RefusedBeforeEffect):
        asyncio.run(blocked.get_user(_ctx(), account, XUserRef("42")))
    assert http.sent == [] and order == ["before"]


def test_media_is_marked_and_a_bare_media_link_cannot_be_read() -> None:
    """A picture keeps its caption. A post or DM that is only the media link does not."""
    from kazsocial.modules.networks.x.ports import XMediaKey

    account = _connected("100")
    when = datetime(2026, 6, 1, tzinfo=timezone.utc)
    caption = XPost(
        id=XPostRef("40"), text="A caption https://t.co/madeup", author=XUserRef("7"),
        created_at=when, media_keys=(XMediaKey("3_1"),),
    )
    bare = XPost(
        id=XPostRef("41"), text="https://t.co/onlymedia", author=XUserRef("7"),
        created_at=when, media_keys=(XMediaKey("3_2"),),
    )
    words = _post("42", "7", "just words")
    api = _Api()
    api.mention_pages = [XPage(items=(caption, bare, words))]
    api.dm_pages = [XPage(items=(
        XDmEvent(
            id=XDmEventRef("80"), kind="MessageCreate", sender=XUserRef("7"),
            text="see this", created_at=when, media_keys=(XMediaKey("3_3"),),
        ),
        XDmEvent(
            id=XDmEventRef("81"), kind="MessageCreate", sender=XUserRef("7"),
            text="https://t.co/dmmedia", created_at=when, media_keys=(XMediaKey("3_4"),),
        ),
    ))]
    found = {
        item.external_id: item
        for item in asyncio.run(_network(account, api).fetch_new(_ctx(), account.id, None)).interactions
    }
    assert found["40"].has_attachment and not found["40"].unreadable
    assert "caption" in found["40"].text
    assert found["41"].has_attachment and found["41"].unreadable and found["41"].text == ""
    assert not found["42"].has_attachment and not found["42"].unreadable
    assert found["80"].has_attachment and not found["80"].unreadable and found["80"].text == "see this"
    assert found["81"].has_attachment and found["81"].unreadable and found["81"].text == ""


def test_only_org_only_marks_the_sender_automated() -> None:
    """X's own org_only flag. A parody mark, or a missing flag, is not a bot."""
    account = _connected("100")
    when = datetime(2026, 6, 1, tzinfo=timezone.utc)
    api = _Api()
    api.mention_pages = [XPage(
        items=(
            _post("40", "7", "from a bot"),
            _post("41", "8", "from a person"),
            _post("42", "9", "a parody"),
        ),
        includes={"users": [
            {"id": "7", "username": "bot", "name": "Bot", "org_only": True},
            {"id": "8", "username": "sam", "name": "Sam", "org_only": False, "parody": True},
            {"id": "9", "username": "pat", "name": "Pat", "parody": True},
        ]},
    )]
    api.dm_pages = [XPage()]
    found = {
        item.external_id: item
        for item in asyncio.run(_network(account, api).fetch_new(_ctx(), account.id, None)).interactions
    }
    assert found["40"].automated is True
    assert found["41"].automated is False
    assert found["42"].automated is False

    _xdk()
    http = _Http(_json(200, {"data": {
        "id": "42", "username": "made_up", "name": "Made Up",
        "public_metrics": {
            "followers_count": 1, "following_count": 1, "listed_count": 0, "post_count": 1,
        },
    }}))
    asyncio.run(_client(http).get_user(_ctx(), _account(), XUserRef("42")))
    assert "org_only" in _query(http)["user.fields"][0]


def test_the_adapters_do_not_keep_a_second_re_or_a_line_that_lapsed() -> None:
    """Comments and a second import that four rounds left behind."""
    from pathlib import Path

    import kazsocial.modules.networks.x.adapters.network as network
    import kazsocial.modules.networks.x.adapters.webhooks as webhooks

    text = Path(network.__file__).read_text(encoding="utf-8")
    hooks = Path(webhooks.__file__).read_text(encoding="utf-8")
    assert '__import__("re")' not in text
    assert "Personal path" not in text
    assert "still raises ``NotWired``" not in text
    assert "Every call goes through" not in hooks


def test_posts_left_come_from_the_quota_port_the_composition_gives() -> None:
    """The ledger composition passes is the cap. The old window table is not that ledger."""
    from types import SimpleNamespace

    class _Ledger:
        def __init__(self, status: SimpleNamespace) -> None:
            self.status = status

        async def quota_status(self, ctx: object, account_id: object) -> SimpleNamespace:
            del ctx, account_id
            return self.status

    account = _connected()
    tight = _Ledger(SimpleNamespace(
        limit=2, used=2, monthly_posts_cap=9, monthly_posts_used=1,
    ))
    caps = asyncio.run(_network(account, _Api(), tight).capabilities(_ctx(), account.id))
    assert caps.extras["posts_remaining"] == 0
    open_month = _Ledger(SimpleNamespace(
        limit=None, used=0, monthly_posts_cap=4, monthly_posts_used=4,
    ))
    caps = asyncio.run(_network(account, _Api(), open_month).capabilities(_ctx(), account.id))
    assert caps.extras["posts_remaining"] == 0
    none = _Ledger(SimpleNamespace(
        limit=None, used=0, monthly_posts_cap=None, monthly_posts_used=0,
    ))
    caps = asyncio.run(_network(account, _Api(), none).capabilities(_ctx(), account.id))
    assert "posts_remaining" not in caps.extras


def test_a_reply_or_a_quote_is_one_read_and_its_posts_are_counted() -> None:
    """The words a reply or a quote answers, from that one lookup. Nothing is stored."""
    from dataclasses import replace

    from kazsocial.modules.conversations.ports import AnsweredWordsPort
    from kazsocial.modules.networks.x.adapters.network import XNetwork
    from kazsocial.modules.networks.x.ports import XApiResponse

    assert issubclass(XNetwork, AnsweredWordsPort)
    assert not getattr(XNetwork, "asks_disclosure", False)
    account = _connected("100")
    api = _Api()
    api.by_operation["getPostsById"] = XApiResponse(
        status=200,
        data={
            "id": "20", "text": "the reply itself", "author_id": "7",
            "referenced_posts": [
                {"type": "replied_to", "id": "10"},
                {"type": "quoted", "id": "11"},
                {"type": "retweeted", "id": "12"},
            ],
        },
        includes={"posts": [
            {"id": "10", "text": "short", "author_id": "8",
             "note_post": {"text": "the full parent"}},
            {"id": "11", "text": "the quoted words", "author_id": "100"},
            {"id": "12", "text": "a repost", "author_id": "9"},
        ]},
    )
    quota = _Quota()
    store = _Store(account)
    said = asyncio.run(_network(
        account, api, quota, store=store).answered(_ctx(), account.id, "20"))
    assert [(item.text, item.ours) for item in said] == [
        ("the full parent", False), ("the quoted words", True),
    ]
    assert api.calls == [("getPostsById", {
        "id": "20", "post.fields": ["text", "note_post"],
        "expansions": ["referenced_posts", "author_id"],
    })]
    assert quota.reads == [("getPostsById", 4)]
    assert store.saved == []

    plain = _Api()
    plain.by_operation["getPostsById"] = XApiResponse(
        status=200, data={"id": "21", "text": "a mention"}, includes={},
    )
    assert asyncio.run(_network(account, plain, _Quota()).answered(_ctx(), account.id, "21")) == ()

    failed = _Api()
    failed.fail_operations.add("getPostsById")
    counted = _Quota()
    assert asyncio.run(_network(account, failed, counted).answered(_ctx(), account.id, "20")) == ()
    assert counted.reads == []

    loud = _Quota()
    loud.fail_read = True
    assert asyncio.run(_network(account, api, loud).answered(_ctx(), account.id, "20"))[0].text == (
        "the full parent"
    )
    closed = replace(account, closed=True)
    quiet = _Api()
    assert asyncio.run(_network(closed, quiet, _Quota()).answered(_ctx(), closed.id, "20")) == ()
    assert quiet.calls == []


def test_composition_does_not_build_a_second_ledger() -> None:
    """The network's quota is the ledger. The service keeps the arguments it stores."""
    import inspect
    from types import SimpleNamespace

    from kazsocial.composition.parts import _x_network, _x_parts
    from kazsocial.modules.networks.x.services.accounts import XAccountService

    names = inspect.signature(XAccountService.__init__).parameters
    for name in ("api", "capabilities", "secrets", "outbox", "alerts", "webhooks", "conversations"):
        assert name in names
    needs = SimpleNamespace(
        database=object(),
        modules=(SimpleNamespace(package="kazsocial.modules.networks.x"),),
    )
    parts = _x_parts(needs, object(), object(), object(), lambda *args, **kwargs: None, object())
    assert "ledger" not in parts and "accounts" in parts and "records" in parts
    given = _x_network(parts, object(), {"database": object()})
    assert given["quota"] is not None


def test_each_billed_read_is_counted_once_and_a_failure_is_not() -> None:
    """Mentions, messages, a conversation, reconcile and a person. Not a failed read."""
    from kazsocial.modules.networks.x.ports import XApiResponse, XUser

    account = _connected("100")
    ctx = _ctx()
    quota = _Quota()
    api = _Api()
    api.mention_pages = [XPage(items=(_post("30", "7", "hello"), _post("31", "8", "there")))]
    api.dm_pages = [XPage(items=(
        _dm("77", "7", "a"), _dm("78", "8", "b"), _dm("79", "9", "c"),
    ))]
    found = asyncio.run(_network(account, api, quota).fetch_new(ctx, account.id, None))
    assert ("getUsersMentions", 2) in quota.reads
    assert ("getDirectMessagesEvents", 3) in quota.reads
    assert found.interactions

    missed = _Api()
    missed.fail_mention_page = 0
    silent = _Quota()
    with pytest.raises(DeliveryUnknown):
        asyncio.run(_network(account, missed, silent).fetch_new(ctx, account.id, None))
    assert silent.reads == []

    talk = _Api()
    talk.found = _post("8000", "7", "the root")
    talk.by_operation["searchPostsRecent"] = XApiResponse(status=200, data=[
        {"id": "8001", "text": "one", "author_id": "7"},
        {"id": "8002", "text": "two", "author_id": "8"},
    ])
    thread = _Quota()
    asyncio.run(_network(account, talk, thread).conversation(ctx, account.id, "8000"))
    assert thread.reads == [("getPostsById", 1), ("searchPostsRecent", 2)]

    talk.fail_operations.add("searchPostsRecent")
    partial = _Quota()
    with pytest.raises(DeliveryUnknown):
        asyncio.run(_network(account, talk, partial).conversation(ctx, account.id, "8000"))
    assert partial.reads == [("getPostsById", 1)]

    effect = _effect()
    when = datetime(2026, 6, 2, tzinfo=timezone.utc)
    record = EffectRecord(
        id=effect, kind="conversations.reply", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="made-up-key", attempt=1,
        created_at=when, external_id="9001",
    )
    proof = _Api()
    proof.found = _post("9001", "100", "A made-up harbour note", at=when)
    proved = _Quota()
    done = asyncio.run(_network(
        account, proof, proved, journal=_Journal(record),
    ).reconcile(ctx, account.id, effect))
    assert done.outcome is Outcome.DONE and proved.reads == [("getPostsById", 1)]

    wide = EffectRecord(
        id=effect, kind="conversations.publish", target=str(account.id),
        status=EffectStatus.UNKNOWN, idempotency_key="conversations.publish:made-up:1",
        attempt=1, created_at=when,
    )
    proof.found = None
    proof.timeline = [
        {"id": "9002", "text": "other", "author_id": "100", "created_at": "2026-06-02T00:00:01Z"},
        {"id": "9003", "text": "else", "author_id": "100", "created_at": "2026-06-02T00:00:02Z"},
    ]
    scanned = _Quota()
    asyncio.run(_network(
        account, proof, scanned, journal=_Journal(wide), rows=_Rows("A made-up harbour note"),
    ).reconcile(ctx, account.id, effect))
    assert scanned.reads == [("getUsersPosts", 2)]

    proof.user = XUser(id=XUserRef("7"), username="sam", name="Sam")
    people = _Quota()
    assert asyncio.run(_network(account, proof, people).lookup_person(ctx, account.id, "7")) is not None
    assert people.reads == [("getUsersById", 1)]
    proof.user = None
    missing = _Quota()
    assert asyncio.run(_network(account, proof, missing).lookup_person(ctx, account.id, "7")) is None
    assert missing.reads == []

    loud = _Quota()
    loud.fail_read = True
    assert asyncio.run(_network(account, api, loud).fetch_new(ctx, account.id, None)).interactions
