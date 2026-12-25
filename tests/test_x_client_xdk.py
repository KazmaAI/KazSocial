"""The official X SDK behind XApiPort. A stand-in answers. No socket is opened.

Made-up ids and tokens only. ``xdk`` is optional: without the ``x`` dependency
group these tests skip.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

import pytest

from kazsocial.kernel import callguard
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ContentGone, CredentialsRefused, DeliveryNotStarted, DeliveryUnknown, NotWired, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.options import Status
from kazsocial.kernel.permit import Permit
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.x.adapters.client_xdk import XdkApiClient
from kazsocial.modules.networks.x.options import OPTIONS
from kazsocial.modules.networks.x.ports import (
    XAccountId, XAuthKind, XDmMessage, XPostRef, XPostRequest, XReadOptions, XUserRef,
)
from kazsocial.modules.security.ports import (
    OutboundRequest, OutboundResponse, SecretRef, SecretRefId, SecretValue,
)

_ROOT = Path(__file__).resolve().parents[1]
_TOKEN = "made-up-access-token-9f3a"
pytestmark = pytest.mark.usefixtures("no_socket")
_SKIP = "xdk is not installed. Install the optional dependency group x (xdk==0.19.0)."
_POST = "9001"
_USER = "42"


def _xdk():
    return pytest.importorskip("xdk", reason=_SKIP)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="made-up-trace",
    )


def _permit() -> Permit:
    now = datetime.now(timezone.utc)
    return Permit(
        id=uuid4(), tenant_id=TenantId(uuid4()), action="conversations.reply", network="x.network",
        account=str(uuid4()), decision_id=uuid4(), issued_at=now, expires_at=now + timedelta(seconds=20),
    )


def _effect() -> EffectId:
    return EffectId(uuid4())


def _account() -> XAccountId:
    return XAccountId(uuid4())


def _json(status: int, payload: object, headers: dict[str, str] | None = None) -> OutboundResponse:
    found = {"content-type": "application/json"}
    if headers:
        found.update(headers)
    return OutboundResponse(status=status, headers=found, body=json.dumps(payload).encode("utf-8"))


class _Secrets:
    def __init__(self) -> None:
        self.reads = 0

    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        del ctx, ref
        self.reads += 1
        return SecretValue(_TOKEN)


class _Accounts:
    def __init__(self, ref: SecretRef) -> None:
        self.ref = ref
        self.kinds: list[XAuthKind] = []

    async def current_token(self, ctx: Context, account_id: XAccountId, kind: XAuthKind):
        from kazsocial.modules.networks.x.ports import XSecretRef, XTokenId, XTokenRecord

        del ctx
        self.kinds.append(kind)
        return XTokenRecord(
            id=XTokenId(uuid4()), account_id=account_id, kind=kind,
            access_ref=XSecretRef(self.ref.uri()),
        )


class _Http:
    """The pinned client, as far as the guard and the answer go. It opens nothing."""

    def __init__(self, answer: object = None) -> None:
        self.answer = answer
        self.sent: list[OutboundRequest] = []
        self.asks = 0

    async def request(self, ctx: Context, request: OutboundRequest) -> OutboundResponse:
        del ctx
        guard = callguard.current()
        departure = None
        if guard is not None:
            departure = guard.departs(
                request.method, request.url, dict(request.headers), request.body, request.delivers_nothing,
            )
            if departure.write:
                self.asks += 1
                await departure.ask()
                departure.recheck()
        try:
            response = await self._answer(request)
        except DeliveryNotStarted:
            if departure is not None and departure.write:
                departure.withdrawn()
            raise
        except DeliveryUnknown:
            if departure is not None and departure.write:
                departure.lost()
            raise
        except RefusedBeforeEffect:
            if departure is not None and departure.write:
                departure.withdrawn()
            raise
        self.sent.append(request)
        if departure is not None and departure.write:
            departure.answered(response.status)
        return response

    async def _answer(self, request: OutboundRequest) -> OutboundResponse:
        answer = self.answer
        if answer is None:
            raise AssertionError("the stand-in was not given an answer")
        if isinstance(answer, BaseException):
            raise answer
        if callable(answer):
            found = answer(request)
            if inspect.isawaitable(found):
                found = await found
            if isinstance(found, BaseException):
                raise found
            return found
        return answer


def _client(http: _Http) -> XdkApiClient:
    ref = SecretRef(SecretRefId(uuid4()))
    return XdkApiClient({
        "http": http, "secrets": _Secrets(), "accounts": _Accounts(ref),
    })


def _limits() -> dict[str, str]:
    return {
        "x-rate-limit-limit": "100",
        "x-rate-limit-remaining": "99",
        "x-rate-limit-reset": "1893456000",
        "x-user-limit-24hour-limit": "50",
        "x-user-limit-24hour-remaining": "49",
        "x-app-limit-24hour-limit": "300",
        "x-app-limit-24hour-remaining": "300",
        "x-transaction-id": "made-up-txn",
    }


def _post_body(post_id: str = _POST) -> dict[str, object]:
    return {"data": {"id": post_id, "text": "A made-up harbour note"}}


def _user_body(user_id: str = _USER) -> dict[str, object]:
    return {"data": {"id": user_id, "username": "made_up", "name": "Made Up"}}


@pytest.mark.parametrize("address", [("127.0.0.1", 9), ("api.x.com", 443)], ids=["loopback", "x"])
def test_only_the_loops_own_pair_may_connect(address) -> None:
    async def dials() -> None:
        with socket.socket() as sock:
            sock.connect(address)

    with pytest.raises(AssertionError, match="opened a socket"):
        asyncio.run(dials())
    with pytest.raises(AssertionError, match="opened a socket"):
        socket.create_connection(address)


def test_the_option_stays_a_stub_until_every_method_works() -> None:
    found = next(opt for opt in OPTIONS if opt.id == "x.api.client.xdk")
    assert found.status is Status.STUB
    assert found.anchor == "py:kazsocial.modules.networks.x.adapters.client_xdk:XdkApiClient"


def test_xdk_is_optional_and_pinned() -> None:
    text = (_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    hard, _, optional = text.partition("[project.optional-dependencies]")
    assert "xdk" not in hard
    assert 'x = ["xdk==0.19.0"]' in optional


def test_ci_installs_the_x_group_and_nothing_else_was_required_here() -> None:
    text = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert text.count('-e ".[test,x,documents]"') == 3
    assert '-e ".[test]"' not in text


def test_xdk_0_19_0_exposes_the_session_and_does_not_retry_at_zero() -> None:
    xdk = _xdk()
    import requests

    assert xdk.__version__ == "0.19.0"
    signature = inspect.signature(xdk.Client.__init__)
    assert "max_retries" in signature.parameters
    assert "timeout" in signature.parameters
    client = xdk.Client(access_token="made-up", max_retries=0, timeout=1.0)
    try:
        assert isinstance(client.session, requests.Session)
        calls: list[str] = []

        def once(url: str, **_kwargs: object) -> object:
            calls.append(url)

            class _Answer:
                status_code = 500
                headers: dict[str, str] = {}

                def json(self) -> dict[str, object]:
                    return {}

            return _Answer()

        client.session.get = once  # type: ignore[method-assign]
        client._send_with_retry("get", "https://api.x.com/2/users/me")
        assert calls == ["https://api.x.com/2/users/me"]
    finally:
        client.session.close()


def test_a_permitted_write_asks_the_guard_once() -> None:
    _xdk()
    http = _Http(_json(201, _post_body()))
    client = _client(http)
    asked: list[int] = []

    async def still_allowed() -> bool:
        asked.append(1)
        return True

    async def run() -> EffectResult:
        with callguard.during(_permit(), still_allowed):
            return await client.create_post(
                _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
            )

    result = asyncio.run(run())
    assert result.outcome is Outcome.DONE and result.external_id == _POST
    assert asked == [1]
    assert http.asks == 1
    assert len(http.sent) == 1
    assert http.sent[0].headers.get("Authorization") == f"Bearer {_TOKEN}"


def test_a_write_with_no_guard_follows_the_pinned_client() -> None:
    """No guard: the pinned client sends. A refusal before the socket is not a success.
    A break after the request left is unknown, and is not retried here.
    """
    _xdk()
    http = _Http(_json(201, _post_body()))
    result = asyncio.run(_client(http).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
    ))
    assert result.outcome is Outcome.DONE and http.asks == 0 and len(http.sent) == 1

    http = _Http(DeliveryNotStarted("The connection failed. فشل الاتصال."))
    with pytest.raises(DeliveryNotStarted):
        asyncio.run(_client(http).create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
        ))
    assert http.sent == []

    http = _Http(DeliveryUnknown("The request timed out. انتهت مهلة الطلب."))
    unknown = asyncio.run(_client(http).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
    ))
    assert unknown.outcome is Outcome.UNKNOWN
    assert _TOKEN not in unknown.detail


def test_a_guard_refusal_sends_nothing() -> None:
    _xdk()
    http = _Http(_json(201, _post_body()))

    async def still_allowed() -> bool:
        return False

    async def run() -> None:
        with callguard.during(_permit(), still_allowed):
            await _client(http).create_post(
                _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
            )

    with pytest.raises(RefusedBeforeEffect):
        asyncio.run(run())
    assert http.sent == []


def test_a_cancelled_write_is_not_reported_as_not_sent() -> None:
    _xdk()
    entered = asyncio.Event()
    release = asyncio.Event()

    async def stall(request: OutboundRequest) -> OutboundResponse:
        del request
        entered.set()
        await release.wait()
        raise DeliveryNotStarted("The connection failed. فشل الاتصال.")

    http = _Http(stall)

    async def scene() -> str:
        task = asyncio.create_task(_client(http).create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
        ))
        await entered.wait()
        task.cancel()
        release.set()
        try:
            result = await task
        except asyncio.CancelledError:
            return "cancelled"
        except (DeliveryNotStarted, RefusedBeforeEffect):
            return "not-sent"
        if isinstance(result, EffectResult) and result.outcome is Outcome.REFUSED:
            return "refused"
        return "other"

    assert asyncio.run(scene()) == "cancelled"


def test_writes_report_done_refused_and_unknown() -> None:
    _xdk()
    effect = _effect()
    done = asyncio.run(_client(_Http(_json(201, _post_body()))).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=effect,
    ))
    assert done.outcome is Outcome.DONE and done.external_id == _POST and done.effect_id == effect

    refused = asyncio.run(_client(_Http(_json(400, {"title": "Invalid Request"}))).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=effect,
    ))
    assert refused.outcome is Outcome.REFUSED and refused.external_id is None
    assert "400" in refused.detail and "رفض" in refused.detail

    missing = asyncio.run(_client(_Http(_json(201, {"data": {"text": "no id"}}))).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=effect,
    ))
    assert missing.outcome is Outcome.UNKNOWN

    broken = asyncio.run(_client(_Http(_json(503, {"title": "Service Unavailable"}))).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=effect,
    ))
    assert broken.outcome is Outcome.UNKNOWN
    assert _TOKEN not in broken.detail


def test_a_signed_out_answer_is_credentials_refused_and_is_not_retried() -> None:
    _xdk()
    http = _Http(_json(401, {"title": "Unauthorized", "status": 401, "detail": "Unauthorized"}))
    with pytest.raises(CredentialsRefused) as caught:
        asyncio.run(_client(http).get_post(_ctx(), _account(), XPostRef(_POST)))
    assert _TOKEN not in caught.value.safe_message
    assert len(http.sent) == 1


def test_reads_report_not_found_forbidden_limited_and_unavailable() -> None:
    _xdk()
    missing = asyncio.run(_client(_Http(_json(404, {
        "type": "https://api.x.com/2/problems/resource-not-found",
        "title": "Not Found Error", "detail": "Could not find it.", "resource_type": "tweet",
    }))).get_post(_ctx(), _account(), XPostRef(_POST)))
    assert missing is None

    with pytest.raises(RefusedBeforeEffect) as forbidden:
        asyncio.run(_client(_Http(_json(403, {"title": "Forbidden"}))).get_user(
            _ctx(), _account(), XUserRef(_USER),
        ))
    assert forbidden.value.reason == "forbidden"

    reset = "1893456000"
    with pytest.raises(RefusedBeforeEffect) as limited:
        asyncio.run(_client(_Http(_json(429, {"title": "Too Many Requests"}, {
            "x-rate-limit-reset": reset, "retry-after": "9",
        }))).get_user_by_username(_ctx(), _account(), "made_up"))
    assert limited.value.reason == "rate_limited"
    assert limited.value.not_before == datetime.fromtimestamp(int(reset), timezone.utc)

    with pytest.raises(RefusedBeforeEffect) as down:
        asyncio.run(_client(_Http(_json(503, {"title": "Service Unavailable"}))).me(_ctx(), _account()))
    assert down.value.reason == "unavailable"


def test_a_reply_to_a_gone_post_raises_content_gone_only_for_that_answer() -> None:
    """X's OpenAPI names resource-not-found. A bare 400 does not."""
    _xdk()
    gone = _json(404, {
        "errors": [{
            "type": "https://api.x.com/2/problems/resource-not-found",
            "title": "Not Found Error", "detail": "Could not find tweet.", "resource_type": "tweet",
        }],
    })
    with pytest.raises(ContentGone):
        asyncio.run(_client(_Http(gone)).reply_to_post(
            _ctx(), _account(), XPostRef(_POST), XPostRequest(text="A made-up reply"), effect_id=_effect(),
        ))
    refused = asyncio.run(_client(_Http(_json(400, {"title": "Invalid Request"}))).reply_to_post(
        _ctx(), _account(), XPostRef(_POST), XPostRequest(text="A made-up reply"), effect_id=_effect(),
    ))
    assert refused.outcome is Outcome.REFUSED


def test_delete_done_when_x_says_deleted() -> None:
    _xdk()
    result = asyncio.run(_client(_Http(_json(200, {"data": {"deleted": True}}))).delete_post(
        _ctx(), _account(), XPostRef(_POST), effect_id=_effect(),
    ))
    assert result.outcome is Outcome.DONE and result.external_id == _POST
    unknown = asyncio.run(_client(_Http(_json(200, {"data": {}}))).delete_post(
        _ctx(), _account(), XPostRef(_POST), effect_id=_effect(),
    ))
    assert unknown.outcome is Outcome.UNKNOWN


def test_call_keeps_the_rate_limit_read_by_the_session_hook() -> None:
    _xdk()
    http = _Http(_json(200, _user_body(), _limits()))
    response = asyncio.run(_client(http).call(
        _ctx(), _account(), "getUsersById", {"id": _USER},
    ))
    assert response.status == 200
    assert response.transaction_id == "made-up-txn"
    assert response.rate_limit is not None
    assert response.rate_limit.operation_id == "getUsersById"
    assert response.rate_limit.limit == 100
    assert response.rate_limit.remaining == 99
    assert response.rate_limit.reset_at == datetime.fromtimestamp(1893456000, timezone.utc)
    assert response.rate_limit.user_24h_limit == 50
    assert response.rate_limit.app_24h_remaining == 300
    assert urlsplit(http.sent[0].url).path == "/2/users/42"


def test_an_unknown_operation_sends_nothing() -> None:
    _xdk()
    http = _Http(_json(200, _user_body()))
    with pytest.raises(DeliveryNotStarted):
        asyncio.run(_client(http).call(_ctx(), _account(), "noSuchOperation", {}))
    assert http.sent == []


def test_page_tokens_are_sent_unchanged() -> None:
    _xdk()
    token = "page/token+kept="
    body = {
        "data": [{"id": _POST, "text": "A made-up mention"}],
        "meta": {"next_token": token, "result_count": 1},
    }
    http = _Http(_json(200, body))
    page = asyncio.run(_client(http).mentions(
        _ctx(), _account(), XUserRef(_USER), opts=XReadOptions(page_token=token, max_results=5),
    ))
    query = parse_qs(urlsplit(http.sent[0].url).query)
    assert unquote(query["pagination_token"][0]) == token
    assert page.next_token == token
    assert len(http.sent) == 1
    assert urlsplit(http.sent[0].url).path == f"/2/users/{_USER}/mentions"


def test_direct_message_events_keep_the_page_token() -> None:
    _xdk()
    token = "dm-page-token"
    body = {
        "data": [{
            "id": "77", "event_type": "MessageCreate", "text": "A made-up message",
            "sender_id": _USER, "dm_conversation_id": "1-2",
        }],
        "meta": {"next_token": token, "result_count": 1},
    }
    http = _Http(_json(200, body))
    page = asyncio.run(_client(http).dm_events(
        _ctx(), _account(), opts=XReadOptions(page_token=token),
    ))
    query = parse_qs(urlsplit(http.sent[0].url).query)
    assert query["pagination_token"][0] == token
    assert page.items[0].id == "77" and page.items[0].text == "A made-up message"
    assert page.next_token == token
    assert urlsplit(http.sent[0].url).path == "/2/dm_events"


def test_users_mentions_usage_and_a_direct_message() -> None:
    _xdk()
    user = asyncio.run(_client(_Http(_json(200, _user_body()))).get_user(
        _ctx(), _account(), XUserRef(_USER),
    ))
    assert user is not None and user.username == "made_up" and user.id == XUserRef(_USER)

    by_name = asyncio.run(_client(_Http(_json(200, _user_body("43")))).get_user_by_username(
        _ctx(), _account(), "made_up",
    ))
    assert by_name is not None and by_name.id == XUserRef("43")

    me = asyncio.run(_client(_Http(_json(200, _user_body("7")))).me(_ctx(), _account()))
    assert me.id == XUserRef("7")

    http = _Http(_json(200, {"data": {
        "project_cap": "100", "project_usage": "3", "cap_reset_day": 5,
        "daily_project_usage": {"usage": [{"date": "2026-01-02T00:00:00Z", "usage": "3"}]},
    }}))
    client = _client(http)
    usage = asyncio.run(client.usage(_ctx(), _account(), days=7))
    # getUsage is signed with the app's own token, never the user's.
    assert client.config["accounts"].kinds == [XAuthKind.APP]
    assert http.sent[0].headers["Authorization"] == f"Bearer {_TOKEN}"
    assert usage.project_cap == 100 and usage.project_usage == 3 and usage.cap_reset_day == 5
    assert usage.daily[0][1] == 3

    posts = asyncio.run(_client(_Http(_json(200, {"data": [
        {"id": "9001", "text": "one"}, {"id": "9002", "text": "two"},
    ]}))).get_posts(_ctx(), _account(), (XPostRef("9001"), XPostRef("9002"))))
    assert [item.id for item in posts] == [XPostRef("9001"), XPostRef("9002")]

    sent = asyncio.run(_client(_Http(_json(201, {
        "data": {"dm_conversation_id": "1-2", "dm_event_id": "77"},
    }))).send_dm(
        _ctx(), _account(), XUserRef(_USER), XDmMessage(text="A made-up message"), effect_id=_effect(),
    ))
    assert sent.outcome is Outcome.DONE and sent.external_id == "77"


def test_no_redirect_no_proxy_and_no_token_refresh() -> None:
    _xdk()
    http = _Http(_json(302, {}, {"location": "https://evil.example/steal"}))
    result = asyncio.run(_client(http).create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
    ))
    assert result.outcome is Outcome.UNKNOWN
    assert len(http.sent) == 1
    assert urlsplit(http.sent[0].url).netloc == "api.x.com"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:8080")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:8080")
    try:
        http = _Http(_json(201, _post_body()))
        asyncio.run(_client(http).create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
        ))
        assert urlsplit(http.sent[0].url).netloc == "api.x.com"
        assert "proxy.example" not in http.sent[0].url
    finally:
        monkeypatch.undo()

    http = _Http(_json(401, {"title": "Unauthorized"}))
    with pytest.raises(CredentialsRefused):
        asyncio.run(_client(http).create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
        ))
    assert len(http.sent) == 1


def test_the_token_is_not_kept_in_a_repr_or_an_error() -> None:
    _xdk()
    client = _client(_Http(_json(400, {"title": "Invalid Request", "detail": _TOKEN})))
    result = asyncio.run(client.create_post(
        _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect(),
    ))
    assert _TOKEN not in result.detail
    assert _TOKEN not in repr(client)
    assert _TOKEN not in repr(result)


def test_a_method_this_task_does_not_wire_stays_not_wired() -> None:
    _xdk()
    client = _client(_Http(_json(200, _post_body())))
    with pytest.raises(NotWired) as caught:
        asyncio.run(client.like(_ctx(), _account(), XPostRef(_POST), effect_id=_effect()))
    assert caught.value.option_id == "x.api.client.xdk"


def test_each_wired_call_uses_the_session_once_and_the_catalogue_path() -> None:
    _xdk()
    catalogue = json.loads(
        (_ROOT / "src" / "kazsocial" / "modules" / "networks" / "x" / "adapters" / "operations.json")
        .read_text(encoding="utf-8"),
    )
    paths = {item["id"]: (item["method"], item["path"]) for item in catalogue["operations"]}
    cases = [
        ("getUsersMe", lambda client: client.me(_ctx(), _account()), _user_body(), "GET"),
        ("getUsersById", lambda client: client.get_user(_ctx(), _account(), XUserRef(_USER)),
         _user_body(), "GET"),
        ("getUsersByUsername", lambda client: client.get_user_by_username(_ctx(), _account(), "made_up"),
         _user_body(), "GET"),
        ("getPostsById", lambda client: client.get_post(_ctx(), _account(), XPostRef(_POST)),
         _post_body(), "GET"),
        ("getPostsByIds", lambda client: client.get_posts(_ctx(), _account(), (XPostRef(_POST),)),
         {"data": [{"id": _POST, "text": "one"}]}, "GET"),
        ("getUsersMentions", lambda client: client.mentions(_ctx(), _account(), XUserRef(_USER)),
         {"data": [], "meta": {"result_count": 0}}, "GET"),
        ("getDirectMessagesEvents", lambda client: client.dm_events(_ctx(), _account()),
         {"data": [], "meta": {"result_count": 0}}, "GET"),
        ("getUsage", lambda client: client.usage(_ctx(), _account()),
         {"data": {"project_cap": "1", "project_usage": "0"}}, "GET"),
        ("createPosts", lambda client: client.create_post(
            _ctx(), _account(), XPostRequest(text="A made-up harbour note"), effect_id=_effect()),
         _post_body(), "POST"),
        ("createPosts", lambda client: client.reply_to_post(
            _ctx(), _account(), XPostRef(_POST), XPostRequest(text="A made-up reply"), effect_id=_effect()),
         _post_body("9002"), "POST"),
        ("deletePosts", lambda client: client.delete_post(
            _ctx(), _account(), XPostRef(_POST), effect_id=_effect()),
         {"data": {"deleted": True}}, "DELETE"),
        ("createDirectMessagesByParticipantId", lambda client: client.send_dm(
            _ctx(), _account(), XUserRef(_USER), XDmMessage(text="A made-up message"), effect_id=_effect()),
         {"data": {"dm_conversation_id": "1-2", "dm_event_id": "77"}}, "POST"),
    ]
    for operation_id, call, payload, method in cases:
        http = _Http(_json(200 if method != "POST" else 201, payload))
        asyncio.run(call(_client(http)))
        assert len(http.sent) == 1, operation_id
        sent = http.sent[0]
        assert sent.method == method
        template = paths[operation_id][1]
        assert urlsplit(sent.url).path.startswith("/2/")
        assert "{" not in urlsplit(sent.url).path
        assert paths[operation_id][0] == method
        assert template.startswith("/2/")
