"""The Reddit module's own checks: no socket, no database, made-up words."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazmax.kernel.effects import Outcome
from kazmax.kernel.errors import NotWired, RefusedBeforeEffect
from kazmax.modules.conversations.ports import (
    AccountStatus, ConnectedAccount, OutgoingContent, ProposedAction,
)
from kazmax.modules.security.ports import SecretRef, SecretValue
from kazmax_reddit_network.adapters.network import RedditNetwork
from kazmax_reddit_network.simulator import RedditSimulator

NOW = 1_800_000_000.0


class Vault:
    def __init__(self) -> None:
        self.values: dict = {}

    async def put(self, ctx, name, value, *, purpose):
        ref = SecretRef(uuid4())
        self.values[ref.id] = value
        return ref

    async def resolve(self, ctx, ref):
        return self.values[ref.id]

    async def delete(self, ctx, ref):
        del self.values[ref.id]


class Tables:
    """Just enough of the four tables, keyed by what each statement does."""

    def __init__(self) -> None:
        self.token: dict = {}
        self.watched: dict = {}
        self.opted: set = set()
        self.sends: dict = {}

    async def read(self, ctx, work):
        return await work(self)

    transaction = read

    async def fetch_all(self, sql, p=()):
        if "from reddit_tokens" in sql:
            return [dict(self.token)] if self.token else []
        if "from reddit_opted_out" in sql:
            return [{"id": 1}] if tuple(p) in self.opted else []
        if "from reddit_sends" in sql:
            return [{"external_id": self.sends[p[0]]}] if p[0] in self.sends else []
        rows = [{"external_id": name, **row} for name, row in self.watched.items()]
        if "order by" in sql:
            rows.sort(key=lambda r: (r["next_seq"] is None, r["checked_at"]))
            return rows[: p[1]]
        return rows

    async def execute(self, sql, p=()):
        if sql.startswith("insert into reddit_tokens"):
            self.token = {"client_secret_ref": p[2], "refresh_token_ref": p[3],
                          "access_token_ref": None, "expires_at": None}
        elif sql.startswith("update reddit_tokens set access"):
            self.token.update(access_token_ref=p[0], expires_at=p[1])
        elif sql.startswith("update reddit_tokens"):
            self.token["expires_at"] = None
        elif sql.startswith("insert into reddit_opted_out"):
            self.opted.add((p[1], p[2]))
        elif sql.startswith("insert into reddit_sends"):
            self.sends[p[0]] = p[3]
        elif sql.startswith("insert into reddit_watched"):
            old = self.watched.get(p[2], {"kind": p[3], "edited_at": None, "gone": False, "checked_at": p[6]})
            self.watched[p[2]] = {**old, "next_edited_at": p[4], "next_seq": p[5]}
        elif sql.startswith("delete from reddit_watched"):
            self.watched = {n: r for n, r in self.watched.items()
                            if not (r["gone"] and r["next_seq"] <= p[1])}
        elif "coalesce" in sql:
            for row in self.watched.values():
                if row["next_seq"] is not None and row["next_seq"] <= p[1]:
                    row.update(edited_at=row["next_edited_at"] or row["edited_at"],
                               next_edited_at=None, next_seq=None)
        elif "set checked_at" in sql:
            self.watched[p[2]]["checked_at"] = p[0]
        elif "set gone" in sql:
            self.watched[p[2]].update(gone=True, next_seq=p[0])
        elif "set next_edited_at" in sql:
            self.watched[p[3]].update(next_edited_at=p[0], next_seq=p[1])
        return 1


class World:
    def __init__(self) -> None:
        self.time = NOW
        self.ctx = SimpleNamespace(tenant_id=uuid4())
        self.sim = RedditSimulator(clock=lambda: self.time)
        self.account = ConnectedAccount(
            id=uuid4(), workspace_id=uuid4(), network="reddit.network", external_id="t2_org",
            handle="madeup_org", status=AccountStatus.CONNECTED,
            connected_at=datetime.fromtimestamp(NOW - 60, timezone.utc))
        self.saved: list = []
        self.tables, self.vault = Tables(), Vault()
        world = self

        class Store:
            async def get_account(self, ctx, account_id):
                return world.account

            async def save_account(self, ctx, account):
                world.saved.append(account)

            async def get_person(self, ctx, person_id):
                return SimpleNamespace(account_id=world.account.id, external_user_id=person_id)

        class Settings:
            limit = 10000

            async def value(self, ctx, setting_id):
                return self.limit

        class Clocked(RedditNetwork):
            def _now(self):
                return world.time

        self.settings = Settings()
        self.adapter = Clocked({
            "http": self.sim, "database": self.tables, "secrets": self.vault, "store": Store(),
            "settings": self.settings, "reddit.client_id": "made-up-client",
            "reddit.user_agent": "kazmax-test/0.1"})
        self.run(self.adapter.save_credentials(
            self.ctx, self.account.id, SecretValue("made-up-secret"), SecretValue("made-up-refresh")))
        self.cursor = None

    def run(self, work):
        return asyncio.run(work)

    def poll(self, commit=True):
        page = self.run(self.adapter.fetch_new(self.ctx, self.account.id, self.cursor))
        if commit:
            self.cursor = page.cursor
        return page.interactions

    def permit(self, action="conversations.reply"):
        """A stand-in for the governor's permit: the adapter only calls ``allows``."""
        class Cover(RedditNetwork):
            def _covered(self, permit, ctx, account_id):
                return permit is not None

        self.adapter.__class__ = type("Covered", (type(self.adapter),), {"_covered": Cover._covered})
        return action

    def reply(self, parent, text="A made-up answer.", effect=None):
        extras = {"effect_id": effect} if effect else {}
        content = OutgoingContent(text=text, language="en", extras=extras)
        return self.run(self.adapter.reply(self.ctx, self.permit(), self.account.id, parent, content))


def test_each_item_comes_once_and_an_uncommitted_batch_comes_again() -> None:
    w = World()
    first = w.sim.inject("u/madeup_org please help")
    assert [i.external_id for i in w.poll(commit=False)] == [first]
    assert [i.external_id for i in w.poll()] == [first]
    assert w.poll() == ()
    second = w.sim.inject("thank you", kind="comment_reply")
    assert [(i.external_id, i.kind) for i in w.poll()] == [(second, "reddit.comment_reply")]
    assert w.poll() == ()


def test_more_than_a_page_is_read_whole() -> None:
    w = World()
    names = [w.sim.inject(f"made up {n}") for n in range(230)]
    assert [i.external_id for i in w.poll()] == names


def test_an_edit_is_the_same_message_with_new_words() -> None:
    w = World()
    name = w.sim.inject("first words")
    w.poll()
    w.time += 100
    w.sim.edit(name, "second words")
    (edited,) = w.poll(commit=False)
    assert (edited.external_id, edited.text) == (name, "second words") and edited.edited_at
    assert len(w.poll()) == 1
    assert w.poll() == ()


@pytest.mark.parametrize("how", ["delete", "remove"])
def test_a_deleted_or_removed_comment_is_reported_until_stored(how) -> None:
    w = World()
    name = w.sim.inject("made-up words")
    w.poll()
    getattr(w.sim, how)(name)
    for commit in (False, True):
        (event,) = w.poll(commit=commit)
        assert (event.kind, event.external_id, event.text) == ("reddit.deleted", name, "")
    assert w.poll() == ()
    assert name not in w.tables.watched


def test_an_opt_out_word_stops_answers_and_keeps_no_words() -> None:
    w = World()
    earlier = w.sim.inject("a question")
    w.poll()
    w.sim.inject("u/madeup_org stop")
    w.sim.inject("another question")
    assert w.poll() == ()
    assert w.reply(earlier).outcome is Outcome.REFUSED
    proposed = ProposedAction("reddit.reply", w.account.id, person_id="t2_made_up_person")
    verdicts = w.run(w.adapter.check(w.ctx, proposed))
    assert not [v for v in verdicts if v.floor_id == "reddit.floor.opted_out"][0].allowed
    w.sim.inject_message("توقف", author="second_person")
    w.sim.inject("hello", author="second_person")
    assert w.poll() == ()


def test_our_own_and_automoderator_comments_are_not_taken() -> None:
    w = World()
    w.sim.inject("x", author="AutoModerator")
    w.sim.inject("y", author="madeup_org")
    assert w.poll() == ()


def test_the_token_is_kept_in_the_vault_and_renewed() -> None:
    w = World()
    w.poll()
    w.poll()
    assert w.sim.tokens == 1 and len(w.vault.values) == 3
    w.time += 3600
    w.poll()
    assert w.sim.tokens == 2 and len(w.vault.values) == 3
    assert "made-up-access" not in json.dumps(w.tables.token, default=str)
    assert all("made-up-refresh" not in repr(r) for r in w.sim.requests)


def test_the_rate_limit_headers_stop_the_next_call() -> None:
    w = World()
    w.sim.remaining = 0
    with pytest.raises(RefusedBeforeEffect) as caught:
        w.poll()
    assert caught.value.reason == "rate_limited" and caught.value.not_before
    before = len(w.sim.requests)
    with pytest.raises(RefusedBeforeEffect):
        w.poll()
    assert len(w.sim.requests) == before
    w.time += w.sim.reset + 1
    w.sim.remaining = 50
    w.poll()


def test_a_reply_carries_the_disclosure_and_obeys_the_length() -> None:
    w = World()
    name = w.sim.inject("a question")
    done = w.reply(name)
    assert done.outcome is Outcome.DONE and w.sim.sent[0]["body"].endswith("automated account.")
    w.settings.limit = 30
    with pytest.raises(RefusedBeforeEffect):
        w.reply(name, "x" * 20)
    assert len(w.sim.sent) == 1


@pytest.mark.parametrize("failure, found", [("lose", Outcome.DONE), ("drop", Outcome.UNKNOWN)])
def test_a_lost_answer_is_unknown_and_reconcile_only_reads(failure, found) -> None:
    w = World()
    name, effect = w.sim.inject("a question"), uuid4()
    w.sim.fail_send = failure
    assert w.reply(name, effect=effect).outcome is Outcome.UNKNOWN
    posts = len([r for r in w.sim.requests if r.method == "POST" and "comment" in r.url])
    assert posts == 1
    assert w.run(w.adapter.reconcile(w.ctx, w.account.id, effect)).outcome is found
    assert len([r for r in w.sim.requests if r.method == "POST" and "comment" in r.url]) == 1
    assert w.run(w.adapter.reconcile(w.ctx, w.account.id, uuid4())).outcome is Outcome.REFUSED


def test_a_reply_to_a_deleted_comment_or_without_a_permit_sends_nothing() -> None:
    w = World()
    name = w.sim.inject("a question")
    content = OutgoingContent(text="hi", language="en")
    refused = w.run(w.adapter.reply(w.ctx, object(), w.account.id, name, content))
    assert refused.outcome is Outcome.REFUSED and w.sim.requests == []
    w.sim.delete(name)
    assert w.reply(name).outcome is Outcome.REFUSED and w.sim.sent == []


def test_publish_and_private_messages_stay_unwired() -> None:
    adapter = RedditNetwork()
    with pytest.raises(NotWired):
        asyncio.run(adapter.publish(None, None, None, None))
    with pytest.raises(NotWired):
        asyncio.run(adapter.send_private(None, None, None, None, None))
