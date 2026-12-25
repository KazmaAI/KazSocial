"""Named accounts in an X query, folded before the operators are read."""

from __future__ import annotations

from uuid import uuid4

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import NotWired, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.text import fold
from kazsocial.modules.networks.x.ports import XMonitorKind, XMonitorSpec, named_accounts
from kazsocial.modules.networks.x.services.monitors import XMonitorService


def test_english_operators_name_an_account_when_grouped_quoted_or_negated() -> None:
    query = '(FROM:"Jack" OR -to:jane) retweets_of:joy @API -@skip'
    assert named_accounts(query) == ("jack", "jane", "joy", "api", "skip")
    assert named_accounts("list:123") == ("123",)
    assert named_accounts("list:Jack/news") == ("jack",)
    assert named_accounts("url:https://x.com/jack") == ("jack",)
    assert named_accounts('url:"https://twitter.com/Jane"') == ("jane",)
    assert named_accounts("url:https://x.com/i/user/99") == ("99",)
    assert named_accounts("from: alice") == ("alice",)
    assert named_accounts("url:https://x.com/jack/status/1") == ("jack",)
    assert named_accounts("url:https://x.com/jack/status") == ("jack",)
    assert named_accounts("url:https://mobile.x.com/alice") == ("alice",)
    assert named_accounts("url:https://m.twitter.com/alice/status/1") == ("alice",)
    assert named_accounts("url:https://x.com/i/status/1") == ()
    assert named_accounts("url:https://developer.x.com") == ()
    assert named_accounts("url:https://github.com/someone") == ()
    assert named_accounts("conversation_id:1334987486343299072") == ()
    assert named_accounts("retweets_of_tweet_id:1 in_reply_to_tweet_id:2") == ()
    assert named_accounts("cats and dogs") == ()


def test_arabic_text_is_folded_before_a_name_is_read() -> None:
    assert named_accounts("هذا نص عادي بدون حساب") == ()
    assert named_accounts("from:أحمد مرحبا") == ("احمد",)
    # Digits fold to western, the same way a stop word, a search and a stored name do.
    assert fold("١٢٣") == "123"
    assert named_accounts("list:١٢٣") == (fold("١٢٣"),)
    assert named_accounts("من الحساب فقط") == ()


def test_fullwidth_operators_fold_to_the_same_names() -> None:
    assert named_accounts("ｆｒｏｍ：Ｊａｃｋ") == ("jack",)
    assert named_accounts("list:１２３") == ("123",)
    assert named_accounts("＠ｊａｃｋ") == ("jack",)
    assert named_accounts("（－ｔｏ：ｊａｎｅ）") == ("jane",)


def _ctx() -> Context:
    return Context(
        tenant_id=TenantId(uuid4()),
        actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="test",
    )


def _raised(coro: object) -> BaseException | None:
    try:
        coro.send(None)  # type: ignore[attr-defined]
    except BaseException as exc:  # noqa: BLE001 - the test inspects the error
        return exc
    finally:
        coro.close()  # type: ignore[attr-defined]
    return None


def test_the_service_refuses_a_named_account_that_is_not_allowed() -> None:
    service = XMonitorService(None, None, None, None, None, None)
    ctx = _ctx()
    refused = _raised(service.validate_query(ctx, None, "from:jack"))  # type: ignore[arg-type]
    assert isinstance(refused, RefusedBeforeEffect)
    assert refused.reason == "named_account"
    allowed = _raised(service.validate_query(  # type: ignore[arg-type]
        ctx, None, "FROM:Jack", allowed=frozenset({"Jack"})))
    assert isinstance(allowed, NotWired)
    plain = _raised(service.validate_query(ctx, None, "cats"))  # type: ignore[arg-type]
    assert isinstance(plain, NotWired)
    missing = _raised(service.validate_query(ctx, None, None))  # type: ignore[arg-type]
    assert isinstance(missing, NotWired)
    spec = XMonitorSpec(kind=XMonitorKind.KEYWORD, query="from:jack")
    created = _raised(service.create(ctx, None, spec))  # type: ignore[arg-type]
    assert isinstance(created, RefusedBeforeEffect)
    own = _raised(service.create(  # type: ignore[arg-type]
        ctx, None, spec, allowed=frozenset({"jack"})))
    assert isinstance(own, NotWired)
