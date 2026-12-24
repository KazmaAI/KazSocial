"""The guide's script, from an empty database to one approved reply, exactly as printed.

Needs a Postgres with pgvector. Set KAZSOCIAL_TEST_PG_CONTAINER, or this test starts
its own container. The script runs in a database made for this test.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "first_reply.py"
GUIDES = ("docs/10-developer-guide.md", "docs/10-developer-guide.ar.md")
_FENCE = re.compile(r"```python script\n(.*?)```", re.DOTALL)


def _docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, check=False)
    if done.returncode:
        raise AssertionError(done.stderr.decode("utf-8", "replace")[-800:])
    return done.stdout.decode("utf-8", "replace")


@pytest.fixture(scope="module")
def owner_dsn():
    """The connection string of the owner of a new, empty database.

    KAZSOCIAL_TEST_DATABASE names the server when it is set. Otherwise the test
    starts its own container, published on 127.0.0.1 only, and removes it.
    """
    import psycopg
    from psycopg.conninfo import make_conninfo

    server = os.environ.get("KAZSOCIAL_TEST_DATABASE")
    container = None
    if not server:
        container = f"kazsocial-first-reply-{uuid4().hex[:8]}"
        _docker("run", "-d", "--rm", "--name", container, "-p", "127.0.0.1::5432",
                "-e", "POSTGRES_PASSWORD=test", "pgvector/pgvector:pg18")
    try:
        if container:
            port = _docker("port", container, "5432").split()[0].rsplit(":", 1)[1]
            server = f"host=127.0.0.1 port={port} dbname=postgres user=postgres password=test"
        for attempt in range(240):
            try:
                admin = psycopg.connect(server, autocommit=True)
                break
            except psycopg.OperationalError:
                if attempt == 239:
                    raise
                time.sleep(0.5)
        database = f"kazsocial_test_first_{uuid4().hex[:8]}"
        with admin:
            admin.execute(f"create database {database}")
            try:
                yield make_conninfo(server, dbname=database)
            finally:
                admin.execute(f"drop database {database} with (force)")
    finally:
        if container:
            _docker("rm", "-f", container)


def test_both_guides_print_the_script_that_runs() -> None:
    script = SCRIPT.read_text(encoding="utf-8")
    for guide in GUIDES:
        blocks = _FENCE.findall((ROOT / guide).read_text(encoding="utf-8"))
        assert blocks == [script], guide


def test_the_script_reaches_one_approved_reply(owner_dsn: str, tmp_path: Path) -> None:
    printed = _FENCE.findall((ROOT / GUIDES[0]).read_text(encoding="utf-8"))
    source = printed[0] if printed else SCRIPT.read_text(encoding="utf-8")
    script = tmp_path / "first_reply.py"
    script.write_text(source, encoding="utf-8")
    dsn = tmp_path / "owner.dsn"
    dsn.write_text(owner_dsn, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-X", "utf8", str(script), str(dsn)],
        capture_output=True, check=False, timeout=300, cwd=tmp_path,
    )
    out = done.stdout.decode("utf-8", "replace")
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-4000:]
    assert out.splitlines() == [
        "linked", "card sent; nothing published yet", "replied: A made-up answer.",
    ]


def test_telegram_reads_its_secrets_from_a_secret_store() -> None:
    """The built-in vault has ``resolve`` only. The staff channel must work with it."""
    import asyncio
    from types import SimpleNamespace

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import NotWired
    from kazsocial.kernel.ids import TenantId
    from kazsocial.modules.channels.ports import ChannelConnection
    from kazsocial.modules.channels.telegram.adapters.telegram import TelegramChannel
    from kazsocial.modules.security.ports import SecretValue

    bot, hook = f"secret://{uuid4()}", f"secret://{uuid4()}"
    values = {bot: "made-up-bot-token", hook: "made-up-hook"}
    sent: list[str] = []

    class Store:
        async def resolve(self, ctx, ref):
            assert ctx.tenant_id
            return SecretValue(values[ref.uri()])

    class Http:
        async def request(self, ctx, request):
            del ctx
            sent.append(request.url)
            return SimpleNamespace(status=200, body=b'{"ok": true, "result": {"message_id": 7}}')

    adapter = TelegramChannel(
        {"secrets": Store(), "http": Http(), "base_url": "http://127.0.0.1:1"})
    connection = ChannelConnection(
        id=uuid4(), kind="channel.telegram", name="staff", adapter="channel.telegram",
        secret_refs={"bot_token": bot, "webhook_secret": hook},
    )
    ctx = Context(tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="t")
    message = SimpleNamespace(text="made up")
    with pytest.raises(NotWired):  # the secret was found; the call itself is unwired
        asyncio.run(adapter.connect(ctx, connection, "http://127.0.0.1/hook"))
    done = asyncio.run(adapter.send_message(ctx, connection, "4242", message))
    assert done.external_id == "7"
    assert sent[-1].endswith("/botmade-up-bot-token/sendMessage")
