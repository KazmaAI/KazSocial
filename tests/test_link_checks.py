"""The built-in link check, the outside list an organisation turns on, and the bot signals.

Every address, name and key here is made up. Nothing is fetched.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, RefusedBeforeEffect
from kazsocial.kernel.ids import TenantId
from kazsocial.kernel.options import Status
from kazsocial.modules.conversations.ports import ReceivedInteraction
from kazsocial.modules.runtime.services.host import Host
from kazsocial.modules.conversations.options import OPTIONS as CONVERSATION_OPTIONS
from kazsocial.modules.conversations.services.private import ThreadService
from kazsocial.modules.knowledge.adapters.postgres import names_address
from kazsocial.modules.moderation.adapters.bots import HeuristicBotDetector
from kazsocial.modules.moderation.adapters.links import (
    BuiltInLinks, GoogleWebRiskLinks, UrlhausLinks, address_signals,
)
from kazsocial.modules.moderation.adapters.store import _hits
from kazsocial.modules.moderation.options import OPTIONS
from kazsocial.modules.moderation.ports import (
    AccountSignals, Blocklist, BlocklistKind, BotSignals, Check, CheckRule, ModerationAction,
    ENUM_TITLES, LinkKey, ModerationInput, ModerationPolicy, ModerationStage,
)
from kazsocial.modules.moderation.services._judge import links_of
from kazsocial.modules.moderation.services.incoming import TriageService
from kazsocial.modules.moderation.services.outgoing import DraftModeration
from kazsocial.modules.moderation.services.policies import ModerationPolicyService
from kazsocial.modules.moderation.services.web_risk import WebRiskService
from kazsocial.modules.security.ports import SecretRef, SecretRefId

SRC = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"


def run(coro):
    return asyncio.run(coro)


def _ctx() -> Context:
    return Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="links")


class _Store:
    """The reads of the moderation store, over rows written here."""

    def __init__(self, sites=(), policy=(), signals=BotSignals()):
        #: (domain, action) pairs.
        self.lists = [(uuid4(), value, action) for value, action in sites]
        self.policy = tuple(policy)
        self.signals = signals
        self.asked = []
        self.interactions = []

    async def match_blocklists(self, ctx, folded_text, external_user_id, domains):
        rows = [
            {"id": list_id, "kind": "domains", "value": value, "value_folded": value.casefold(),
             "match_kind": "whole_word", "action": action}
            for list_id, value, action in self.lists
        ]
        return _hits(rows, folded_text, external_user_id, domains)

    async def blocklists(self, ctx):
        actions = {"allow": ModerationAction.ALLOW, "block": ModerationAction.BLOCK,
                   "review": ModerationAction.REQUIRE_APPROVAL}
        return tuple(
            Blocklist(list_id, "made up", BlocklistKind.DOMAINS, None, actions[action])
            for list_id, _, action in self.lists
        )

    async def policies(self, ctx, stage):
        return (ModerationPolicy(uuid4(), stage, self.policy),) if self.policy else ()

    async def bot_signals(self, ctx, account_id, external_user_id, interaction_id=None):
        self.interactions.append(interaction_id)
        self.asked.append(external_user_id)
        if isinstance(self.signals, Exception):
            raise self.signals
        return self.signals

    async def record_result(self, ctx, record):
        return record.id


class _Documents:
    def __init__(self, *addresses):
        self.addresses = addresses

    async def holds_address(self, ctx, address):
        return address in self.addresses


_SITES = (("example.org", "allow"), ("bad.example", "block"), ("maybe.example", "review"))


def _safe(url, *, by_agent=False, documents=None, outside=None, sites=_SITES):
    links = BuiltInLinks({"store": _Store(sites), "documents": documents, "outside": outside})
    (verdict,) = run(links.check_links(_ctx(), (url,), by_agent=by_agent))
    return verdict.safe


# -- the built-in check -----------------------------------------------------------

def test_an_allowed_site_passes_a_blocked_one_is_refused_and_the_rest_is_unknown() -> None:
    assert _safe("https://example.org/help") is True
    assert _safe("https://www.example.org/help") is True
    assert _safe("https://bad.example/x") is False
    assert _safe("https://maybe.example/x") is None
    assert _safe("https://other.example/x") is None
    assert _safe("https://example.org.other.example/x") is None
    assert _safe("https://example.org/", sites=()) is None


@pytest.mark.parametrize("url, signal", [
    ("http://example.org/", "not_https"),
    ("example.org/help", "not_https"),
    ("https://192.0.2.7/", "ip_address"),
    ("https://[2001:db8::1]/", "ip_address"),
    ("https://3221225991/", "ip_address"),
    ("https://staff@example.org/", "user_name"),
    ("https://exаmple.org/", "lookalike_letters"),  # a Cyrillic а
    ("https://xn--exmple-cua.org/", "lookalike_letters"),
    ("https://exampleا.org/", "lookalike_letters"),  # an Arabic letter in a Latin name
    ("https://bit.ly/abc", "short_link"),
    ("https://t.co/madeup", "short_link"),
    ("https://x.co/madeup", "short_link"),
    ("https://example.org/go?next=https%3A%2F%2Fother.example", "hidden_target"),
    ("https://example.org](https://other.example", "hidden_target"),
    ("https://exam%70le.org/", "hidden_target"),
    ("https://exam\u200bple.org/", "hidden_characters"),
])
def test_what_the_address_shows_keeps_it_from_passing(url, signal) -> None:
    assert signal in address_signals(url)
    assert _safe(url) is not True


def test_a_plain_address_has_no_signal() -> None:
    assert address_signals("https://example.org/a/b?c=1#d") == ()
    assert address_signals("https://مثال.عرب/صفحة") == ()


def test_an_allowed_site_is_compared_as_spelled() -> None:
    """The normaliser joins أ and ا. Two names that differ by it are two sites."""
    sites = (("احمد.عرب", "allow"),)
    assert _safe("https://احمد.عرب/", sites=sites) is True
    assert _safe("https://أحمد.عرب/", sites=sites) is None


def test_the_agents_own_link_must_stand_in_its_documents() -> None:
    url = "https://example.org/made-up-page"
    assert _safe(url, by_agent=True) is None
    assert _safe(url, by_agent=True, documents=_Documents()) is None
    assert _safe(url, by_agent=True, documents=_Documents(url)) is True
    assert _safe("https://bad.example/", by_agent=True,
                 documents=_Documents("https://bad.example/")) is False
    assert _safe("https://other.example/", by_agent=True,
                 documents=_Documents("https://other.example/")) is None


@pytest.mark.parametrize("body, held", [
    ("Read https://example.org/a.", True),
    ("(https://example.org/a)", True),
    ("اقرأ https://example.org/a، ثم", True),
    ("https://example.org/a-longer", False),
    ("https://example.org/a/b", False),
    ("https://other.example/?u=https://example.org/a", False),
])
def test_a_document_names_a_whole_address_only(body, held) -> None:
    assert names_address(body, "https://example.org/a") is held


def test_written_addresses_are_found_with_and_without_a_scheme() -> None:
    found = links_of((), "see bit.ly/abc, https://example.org/x. and موقع.عرب؟")
    assert found == ("https://example.org/x", "bit.ly/abc", "موقع.عرب")
    assert links_of((), "Write to sam.lee@example.test at 9.30, e.g. today.") == ()


# -- the draft's verdict ------------------------------------------------------------

def _judge(text, *, action=ModerationAction.FLAG, by_agent=False, links=None):
    store = _Store(_SITES, (CheckRule(Check.LINK_SAFETY, 0.5, action),))
    service = DraftModeration(
        (), SimpleNamespace(), links or BuiltInLinks({"store": store}), store,
        ModerationPolicyService(store))
    item = ModerationInput(ModerationStage.BEFORE_PUBLISH, text, by_agent=by_agent)
    return run(service.check_before_publish(_ctx(), item)).action


def test_allowed_passes_unknown_asks_and_blocked_is_refused() -> None:
    assert _judge("See https://example.org/help") is ModerationAction.ALLOW
    assert _judge("See https://other.example/") is ModerationAction.REQUIRE_APPROVAL
    assert _judge("See https://bad.example/") is ModerationAction.BLOCK
    assert _judge("See https://example.org/help", by_agent=True) is ModerationAction.REQUIRE_APPROVAL


def test_a_failing_check_asks_a_person() -> None:
    assert _judge("https://example.org/", links=UrlhausLinks({})) is ModerationAction.REQUIRE_APPROVAL


# -- Google Web Risk ------------------------------------------------------------------

_SECRET = "made-up-key"


class _Http:
    def __init__(self, status=200, body=b"{}", fail=False):
        self.status, self.body, self.fail, self.sent = status, body, fail, []

    async def request(self, ctx, request):
        self.sent.append(request)
        if self.fail:
            raise TimeoutError("no answer")
        return SimpleNamespace(status=self.status, body=self.body, headers={})


class _Keys:
    """The stored Web Risk key reference; ``off`` is a profile that switched the option off."""

    def __init__(self, ref=None, *, off=False, version=None):
        self.ref, self.off, self.version, self.destroyed = ref, off, version, []

    async def web_risk_key(self, ctx):
        return None if self.ref is None else LinkKey(self.ref, self.version)

    async def web_risk_in_use(self, ctx):
        return None if self.off else self.ref

    async def save_web_risk_key(self, ctx, ref, version):
        if version != self.version:
            raise RefusedBeforeEffect("changed", reason="changed")
        self.ref, self.version = ref, datetime.now(timezone.utc)
        return self.version

    async def remove_web_risk_key(self, ctx, version):
        if self.ref is None or version != self.version:
            raise RefusedBeforeEffect("changed", reason="changed")
        ref, self.ref, self.version = self.ref, None, None
        return ref


class _Vault:
    async def resolve(self, ctx, ref):
        return SimpleNamespace(reveal=lambda: _SECRET)


def _web_risk(http, *, on=True, off=False):
    return GoogleWebRiskLinks({
        "http": http, "secrets": _Vault(), "keys": _Keys(uuid4() if on else None, off=off)})


def test_web_risk_sends_the_address_alone_and_the_key_in_a_header() -> None:
    http = _Http()
    assert _safe("https://example.org/a#part", outside=_web_risk(http)) is True
    (sent,) = http.sent
    assert sent.method == "GET" and sent.url.startswith("https://webrisk.googleapis.com/v1/uris:search?")
    assert sent.headers["x-goog-api-key"] == _SECRET and _SECRET not in sent.url
    assert "part" not in sent.url and sent.body is None


def test_web_risk_refuses_what_it_lists() -> None:
    http = _Http(body=json.dumps({"threat": {"threatTypes": ["MALWARE"]}}).encode())
    assert _safe("https://example.org/", outside=_web_risk(http)) is False
    assert _safe("https://other.example/", outside=_web_risk(http)) is False


@pytest.mark.parametrize("http", [
    _Http(status=500), _Http(status=403), _Http(body=b"<html>"), _Http(body=b'{"other": 1}'),
    _Http(fail=True),
])
def test_an_answer_that_does_not_come_is_unknown_never_clean(http) -> None:
    assert _safe("https://example.org/", outside=_web_risk(http)) is None


def test_nothing_leaves_until_the_organisation_turns_it_on() -> None:
    http = _Http()
    assert _safe("https://example.org/", outside=_web_risk(http, on=False)) is True
    assert _safe("https://bad.example/", outside=_web_risk(http)) is False
    assert _safe("https://staff@example.org/", outside=_web_risk(http)) is None
    assert http.sent == []


def test_a_profile_that_switches_web_risk_off_is_respected() -> None:
    http = _Http()
    assert _safe("https://example.org/", outside=_web_risk(http, off=True)) is True
    assert http.sent == []


# -- the way in for the key ------------------------------------------------------------

class _KeyVault:
    def __init__(self):
        self.kept, self.deleted = {}, []

    async def put(self, ctx, name, value, *, purpose):
        ref = SecretRef(SecretRefId(uuid4()))
        self.kept[ref.id] = (value.reveal(), purpose)
        return ref

    async def delete(self, ctx, ref):
        self.deleted.append(ref.id)


def test_the_key_goes_to_the_vault_once_and_only_its_reference_is_stored() -> None:
    keys, vault = _Keys(), _KeyVault()
    service = WebRiskService(keys, vault)
    version = run(service.set_key(_ctx(), f"  {_SECRET} "))
    assert vault.kept[keys.ref] == (_SECRET, "moderation.api_key")
    state = run(service.state(_ctx()))
    assert state.key_set and state.in_use and state.version == version
    assert _SECRET not in repr(state) and vault.deleted == []


def test_a_new_key_destroys_the_old_one_and_names_the_version() -> None:
    keys, vault = _Keys(), _KeyVault()
    service = WebRiskService(keys, vault)
    version = run(service.set_key(_ctx(), _SECRET))
    old = keys.ref
    with pytest.raises(RefusedBeforeEffect):
        run(service.set_key(_ctx(), _SECRET))
    # The refused key does not stay in the vault.
    assert keys.ref == old and len(vault.deleted) == 1 and vault.deleted[0] != old
    run(service.set_key(_ctx(), _SECRET, version))
    assert keys.ref != old and vault.deleted[-1] == old


def test_turning_it_off_destroys_the_key() -> None:
    keys, vault = _Keys(), _KeyVault()
    service = WebRiskService(keys, vault)
    version = run(service.set_key(_ctx(), _SECRET))
    ref = keys.ref
    run(service.turn_off(_ctx(), version))
    assert keys.ref is None and vault.deleted == [ref]
    assert not run(service.state(_ctx())).key_set


@pytest.mark.parametrize("key", ["", "   ", "two words", "x" * 201])
def test_a_key_that_cannot_be_one_is_refused_without_echoing_it(key) -> None:
    vault = _KeyVault()
    with pytest.raises(RefusedBeforeEffect) as refused:
        run(WebRiskService(_Keys(), vault).set_key(_ctx(), key))
    assert not key.strip() or key not in str(refused.value)
    assert vault.kept == {}


def test_a_member_needs_the_permission() -> None:
    ctx = Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.MEMBER, uuid4()), trace_id="t")
    with pytest.raises(NotPermitted):
        run(WebRiskService(_Keys(), _KeyVault()).set_key(ctx, _SECRET))


# -- bots -----------------------------------------------------------------------------

def _score(**counts):
    extra = {name: str(value) for name, value in BotSignals(**counts).as_extra().items()}
    signals = AccountSignals("made-up", None, 0, 0, 0, False, False, extra=extra)
    return run(HeuristicBotDetector({}).score_account(_ctx(), signals)).score


@pytest.mark.parametrize("counts, score", [
    ({}, 0.0),
    ({"labelled": True}, 1.0),
    ({"own_account": True}, 1.0),
    ({"equal_messages": 3}, 0.0),
    ({"equal_messages": 4}, 1.0),
    ({"fast_answers": 2}, 0.0),
    ({"fast_answers": 3}, 1.0),
    ({"turns": 9}, 0.0),
    ({"turns": 10}, 1.0),
])
def test_bot_signals(counts, score) -> None:
    assert _score(**counts) == score


def test_no_counts_is_no_answer() -> None:
    with pytest.raises(ConfigError):
        run(HeuristicBotDetector({}).score_account(
            _ctx(), AccountSignals("made-up", None, 0, 0, 0, False, False)))


def _triage(signals, *, sender="made-up", subject=""):
    store = _Store(signals=signals)
    service = TriageService(
        (), (), HeuristicBotDetector({}), store, ModerationPolicyService(store))
    # Every other check has no classifier here, so only the bot result tells the two apart.
    verdict = run(service.triage(_ctx(), ModerationInput(
        ModerationStage.INCOMING, "hello", external_user_id=sender, account_id=uuid4(),
        subject_ref=subject)))
    return {item.check: item.score for item in verdict.results}, store


def test_triage_asks_the_bot_check_for_every_sender() -> None:
    results, store = _triage(BotSignals(labelled=True))
    assert results[Check.BOT] == 1.0 and store.asked == ["made-up"]
    assert results[Check.TURN_LIMIT] == 0.0
    assert _triage(BotSignals())[0][Check.BOT] == 0.0


def test_the_bound_of_turns_has_a_reason_of_its_own() -> None:
    results, _ = _triage(BotSignals(turns=10))
    assert results[Check.TURN_LIMIT] == 1.0 and results[Check.BOT] == 0.0
    title = ENUM_TITLES[Check][Check.TURN_LIMIT]
    assert title.en != ENUM_TITLES[Check][Check.BOT].en and title.ar


def test_triage_tells_the_store_which_message_it_is() -> None:
    found = uuid4()
    _, store = _triage(BotSignals(), subject=f"private_message:{found}")
    assert store.interactions == [found]
    assert _triage(BotSignals(), subject="private_message:nonsense")[1].interactions == [None]


def test_counts_that_cannot_be_read_keep_the_message_for_later() -> None:
    # "Could not tell" is not an answer: the flow tries the whole message again.
    with pytest.raises(RuntimeError):
        _triage(RuntimeError("database"))
    assert Check.BOT not in _triage(BotSignals(), sender=None)[0]


def test_a_burst_and_a_go_on_are_counted_in_sql() -> None:
    sql = (SRC / "conversations" / "migrations" / "0062_turns.sql").read_text(encoding="utf-8")
    assert "turns_allowed_at" in sql and "p_interaction uuid" in sql
    # Messages still waiting count, all but the one that would be answered next.
    assert "greatest(" in sql and "- 1, 0)" in sql


def test_allowing_more_turns_is_a_members_wired_action() -> None:
    status = {item.id: item.status for item in CONVERSATION_OPTIONS}
    assert status["conversations.thread.allow_turns"] is Status.WIRED
    assert callable(ThreadService.allow_turns)


def test_the_conversation_page_has_the_go_on_button() -> None:
    root = SRC.parent
    assert '"dm-conversations/{id}/go-on"' in (root / "api" / "desk.py").read_text(encoding="utf-8")
    page = (root / "ui" / "web" / "pages" / "inbox.js").read_text(encoding="utf-8")
    assert "/go-on`" in page and "entry.conversation_id" in page
    for lang in ("en", "ar"):
        words = json.loads((root / "ui" / "web" / "lang" / f"{lang}.json").read_text(encoding="utf-8"))
        assert words["item.go_on"] and words["item.go_on_help"] and words["item.went_on"]


# -- what a platform states itself ------------------------------------------------------

def test_a_platforms_statement_fills_the_person_and_is_not_taken_back() -> None:
    assert ReceivedInteraction.__dataclass_fields__["automated"].default is False
    assert "suspected_bot=item.automated" in inspect.getsource(Host._keep)
    source = (SRC / "conversations" / "adapters" / "store_sql.py").read_text(encoding="utf-8")
    assert "suspected_bot = conv_people.suspected_bot or excluded.suspected_bot" in source


# -- what is declared and stored ---------------------------------------------------------

def test_what_is_wired() -> None:
    status = {item.id: item.status for item in OPTIONS}
    for wired in ("moderation.links.builtin", "moderation.links.google_web_risk",
                  "moderation.bots.heuristic"):
        assert status[wired] is Status.WIRED
    for stub in ("moderation.links.urlhaus", "moderation.links.virustotal", "moderation.bots.model"):
        assert status[stub] is not Status.WIRED


def test_only_a_domain_list_may_allow() -> None:
    sql = (SRC / "moderation" / "migrations" / "0002_allowed_sites.sql").read_text(encoding="utf-8")
    assert "'block', 'review', 'ignore', 'allow'" in sql
    assert "action <> 'allow' or kind = 'domains'" in sql
