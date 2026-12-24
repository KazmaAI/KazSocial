"""Round 5: the module check's and the runtime role's blind spots.

Made-up words only.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import sys
from pathlib import Path
from uuid import uuid4

import pytest

import test_outside_conformance as outside
from test_runtime_repair import ready as resume_ready  # noqa: F401 - a fixture
from test_setup_calls import ready  # noqa: F401 - the fixture
from test_start import run

# -- finding 6: every way a role holds more than its own grants ----------------

_OWNER_ONLY = ("users", "user_identities", "user_credentials", "user_sessions")

#: (what, set up, undo). ``{r}`` is the runtime role, ``{g}`` another role.
_MORE = [
    ("inherited column read", "create role {g} nologin; grant select (email) on users to {g}; "
     "grant {g} to {r}", ""),
    ("inherited column write on a shared table", "create role {g} nologin; "
     "grant update (name_en) on tenants to {g}; grant {g} to {r}", ""),
    ("public column read", "grant select (email) on users to public",
     "revoke select (email) on users from public"),
    ("membership that only SET ROLE uses", "create role {g} nologin; "
     "grant select on user_sessions to {g}; grant {g} to {r} with inherit false, set true", ""),
    ("a role that does not inherit", "alter role {r} noinherit; create role {g} nologin; "
     "grant select (email) on users to {g}; grant {g} to {r}", ""),
    ("admin option only", "create role {g} nologin; grant select on users to {g}; "
     "grant {g} to {r} with admin true, inherit false, set false", ""),
    ("a member that may create roles", "create role {g} nologin createrole; grant {g} to {r}", ""),
    ("a superuser behind SET ROLE", "create role {g} nologin superuser; "
     "grant {g} to {r} with inherit false, set true", ""),
    ("createrole of its own", "alter role {r} createrole", ""),
    ("replication of its own", "alter role {r} replication", ""),
    ("a predefined role", "grant pg_monitor to {r}", ""),
    ("inherited truncate of an organisation's table", "create role {g} nologin; "
     "grant truncate on workspaces to {g}; grant {g} to {r}", ""),
    ("inherited trigger", "create role {g} nologin; grant trigger on workspaces to {g}; "
     "grant {g} to {r}", ""),
    ("ownership of a table", "create table made_up_{r} (tenant_id uuid); "
     "alter table made_up_{r} owner to {r}", "drop table made_up_{r}"),
    ("ownership through another role", "create role {g} nologin; grant {g} to {r} "
     "with inherit false, set true; create table made_up_{r} (tenant_id uuid); "
     "alter table made_up_{r} owner to {g}", "drop table made_up_{r}"),
    ("ownership of a function", "create function made_up_{r}() returns int language sql "
     "as 'select 1'; alter function made_up_{r}() owner to {r}", "drop function made_up_{r}()"),
    ("default privileges to the role", "alter default privileges in schema public "
     "grant truncate on tables to {r}",
     "alter default privileges in schema public revoke truncate on tables from {r}"),
    ("default privileges to public", "alter default privileges grant select on tables to public",
     "alter default privileges revoke select on tables from public"),
    ("default privileges through a role", "create role {g} nologin; grant {g} to {r}; "
     "alter default privileges grant insert on tables to {g}",
     "alter default privileges revoke insert on tables from {g}"),
    ("create in the schema", "create role {g} nologin; grant create on schema public to {g}; "
     "grant {g} to {r}", "revoke create on schema public from {g}"),
    ("create in the database", "do $$ begin execute format('grant create on database %I to {r}', "
     "current_database()); end $$", "do $$ begin execute format("
     "'revoke create on database %I from {r}', current_database()); end $$"),
    ("a view that reads with its owner's rights", "create view made_up_{r} as "
     "select email from users", "drop view made_up_{r}"),
]


@pytest.mark.parametrize("what, setup, undo", _MORE, ids=[item[0] for item in _MORE])
def test_a_role_holding_more_than_its_grants_is_refused(ready, what, setup, undo) -> None:
    from kazsocial.composition import prepare_runtime_role
    from kazsocial.kernel.errors import ConfigError

    name = f"role_more_{uuid4().hex[:8]}"
    group = f"{name}_g"

    async def scenario() -> None:
        await ready.migrator.execute(f"create role {name} nologin")
        await ready.migrator.execute(setup.format(r=name, g=group))
        try:
            with pytest.raises(ConfigError):
                await prepare_runtime_role(ready.migrator, name, "made-up-pass")
            assert await ready.migrator.fetch_text(
                f"select rolcanlogin from pg_roles where rolname = '{name}'") == "f"
        finally:
            if undo:
                await ready.migrator.execute(undo.format(r=name, g=group))

    run(scenario())


def test_a_role_in_a_harmless_group_is_prepared(ready) -> None:
    from kazsocial.composition import prepare_runtime_role

    name = f"role_fine_{uuid4().hex[:8]}"

    async def scenario() -> None:
        await ready.migrator.execute(
            f"create role {name} nologin; create role {name}_g nologin; "
            f"grant select (name_en) on workspaces to {name}_g; grant {name}_g to {name}")
        await prepare_runtime_role(ready.migrator, name, "made-up-pass")
        await prepare_runtime_role(ready.migrator, name, "made-up-pass")

    run(scenario())


# -- findings 14 and 15: the signed webhook goes through the real intake --------

_SECRET = "made-up-hook-secret"
_BODY = b'{"id": "made-up-1"}'

#: Read where production gives it.
_ACCOUNT_SECRET = (
    "        from kazsocial.modules.conversations.ports import webhook_secret\n"
    "        secret = webhook_secret(self.config)\n"
)
#: Read the setting, which ignores every account's own secret.
_CONFIG_SECRET = '        secret = str(self.config.get("secret") or "")\n'


def _hooked(
    tmp_path: Path, package: str, *, secret: str = _ACCOUNT_SECRET, account: str = "harbour-account",
    network: str = "sample.network", kind: str = "sample.private_note", external: str = "made-up-1",
    said: str | None = "harbour-account", items: str = "",
) -> list:
    """The problems of a webhook network whose intake reports what is given here."""
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package, webhook=True)
    outside._wire_methods(tmp_path, package, ("verify_webhook", "receive"))
    offered = hmac.new(_SECRET.encode(), _BODY, hashlib.sha256).hexdigest()
    (tmp_path / package / "fixtures.py").write_text(
        "SIGNED_WEBHOOK = {\n"
        f"    'secret': {_SECRET!r},\n"
        f"    'body': {_BODY!r},\n"
        f"    'headers': {{'x-made-up': {offered!r}}},\n"
        "    'no_timestamp': 'https://docs.example.test/webhooks',\n"
        "    'external_id': 'made-up-1',\n"
        + (f"    'external_account_id': {said!r},\n" if said else "")
        + "}\n",
        encoding="utf-8",
    )
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    text = text.replace(
        "    async def verify_webhook(self, headers, body):\n        return False\n",
        "    async def verify_webhook(self, headers, body):\n"
        "        import hashlib\n"
        "        import hmac\n"
        + secret
        + "        if not secret:\n"
        "            return False\n"
        "        mine = hmac.new(secret.encode(), bytes(body), hashlib.sha256).hexdigest()\n"
        "        return hmac.compare_digest(mine, str(headers.get('x-made-up') or ''))\n",
    )
    text = text.replace(
        "    async def receive(self, headers, body):\n        return ()\n",
        "    async def receive(self, headers, body):\n"
        "        import json\n"
        "        from datetime import datetime, timezone\n"
        "        from kazsocial.modules.conversations.ports import (\n"
        "            NetworkId, ReceivedInteraction, Visibility,\n"
        "        )\n"
        "        try:\n"
        "            found = json.loads(bytes(body).decode())['id']\n"
        "        except (ValueError, KeyError, TypeError, RecursionError):\n"
        "            return ()\n"
        "        if found != 'made-up-1':\n"
        "            return ()\n"
        + (items or (
            "        return (ReceivedInteraction(\n"
            f"            network=NetworkId({network!r}), external_account_id={account!r},\n"
            f"            kind={kind!r}, external_id={external!r},\n"
            "            external_user_id='made-up-user', visibility=Visibility.PRIVATE,\n"
            "            occurred_at=datetime.now(timezone.utc), text='made up',\n"
            "        ),)\n"
        )),
    )
    assert "{'intake': 'polling'}" in text
    text = text.replace("{'intake': 'polling'}", "{'intake': 'webhook'}")
    adapter.write_text(text, encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    return problems(module, installed)


def _codes(found: list) -> set[str]:
    return {getattr(item, "code", "") for item in found}


_WEBHOOK_CODES = {
    "rejected_its_signed_webhook", "did_not_parse_the_signed_event",
    "signed_event_not_stored", "another_accounts_secret_was_accepted",
}


def test_a_right_webhook_module_has_no_webhook_problem(tmp_path: Path) -> None:
    found = _hooked(tmp_path, "kx_r5_hook_right")
    assert not _codes(found) & _WEBHOOK_CODES, found
    assert not [item for item in found if "webhook" in str(item).lower()], found


def test_a_verifier_that_reads_the_secret_from_config_is_refused(tmp_path: Path) -> None:
    found = _hooked(tmp_path, "kx_r5_hook_config", secret=_CONFIG_SECRET)
    assert "rejected_its_signed_webhook" in _codes(found), found


@pytest.mark.parametrize("wrong", [
    {"network": "other.network"}, {"account": "someone-else"},
    {"kind": "sample.unheard_of"}, {"said": None},
], ids=["network", "account", "kind", "undeclared-account"])
def test_an_intake_that_stores_nothing_is_refused(tmp_path: Path, wrong: dict) -> None:
    package = "kx_r5_store_" + "_".join(
        f"{key}{len(str(value or ''))}" for key, value in wrong.items())
    found = _hooked(tmp_path, package, **wrong)
    assert "signed_event_not_stored" in _codes(found), found


def test_an_item_that_names_no_account_is_the_signing_accounts(tmp_path: Path) -> None:
    """Some platforms never name it: the one secret that verified the body does."""
    found = _hooked(tmp_path, "kx_r5_store_unnamed", account="")
    assert not _codes(found) & _WEBHOOK_CODES, found


# -- finding 16: the check lends what the composition lends ---------------------


def test_the_check_lends_exactly_what_the_composition_lends() -> None:
    from kazsocial.composition import _LENDABLE
    from kazsocial.options.gates import _LENT

    assert {name: set(calls) for name, calls in _LENT.items()} == {
        name: set(calls) for name, calls in _LENDABLE.items()
    }


def _templated(tmp_path: Path, package: str, *, checks: bool) -> list:
    """The problems of a network that sends approved templates in send_private."""
    from kazsocial.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package, method="send_private", role="conversation")
    outside._bodies(tmp_path, package, outside._PORT_FETCH, "        not_wired(self.option_id)\n")
    adapter = tmp_path / package / "adapters" / "network.py"
    text = adapter.read_text(encoding="utf-8")
    start = text.index("    async def send_private(")
    end = text.index("\n    async def ", start + 10)
    body = (
        "    async def send_private(self, ctx, permit, account_id, conversation_external_id, "
        "content):\n"
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazsocial.kernel.effects import EffectResult, Outcome\n"
        "        from kazsocial.kernel.errors import RefusedBeforeEffect\n"
        "        if not permit.allows(\n"
        "            ctx.tenant_id, 'conversations.reply', 'sample.network', str(account_id),\n"
        "            datetime.now(timezone.utc),\n"
        "        ):\n"
        "            raise RefusedBeforeEffect('no permit', reason='permit')\n"
        "        if content.template_id is not None:\n"
        "            found = await self.config['store'].template_name(\n"
        "                ctx, account_id, content.template_id)\n"
        + ("            if found is None:\n"
           "                raise RefusedBeforeEffect('gone', reason='template')\n"
           if checks else "")
        + "        await self.config['http'].request(ctx, 'made-up')\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )
    text = text[:start] + body + text[end:]
    text = text.replace(
        "    option_id = \"sample.network\"\n",
        "    option_id = \"sample.network\"\n"
        "    runtime_needs = {\"store\": (\"template_name\",)}\n",
    )
    adapter.write_text(text, encoding="utf-8")
    module, installed = outside._load(tmp_path, package, "sample.network")
    return problems(module, installed)


def test_a_module_that_resolves_templates_is_not_refused(tmp_path: Path) -> None:
    found = _templated(tmp_path, "kx_r5_tpl_right", checks=True)
    assert not [item for item in found if "template" in str(item) or "send_private" in str(item)], (
        found)


def test_a_module_that_sends_an_unavailable_template_is_refused(tmp_path: Path) -> None:
    found = _templated(tmp_path, "kx_r5_tpl_wrong", checks=False)
    assert "sent_an_unavailable_template" in _codes(found), found


# -- finding 17: a table that holds one row for each organisation ---------------

_ONE_ROW = """
create table wharf_setup (
    tenant_id uuid not null primary key references tenants (id),
    mode text not null check (mode in ('slow', 'fast'))
);
alter table wharf_setup enable row level security;
alter table wharf_setup force row level security;
create policy wharf_setup_tenant on wharf_setup
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
"""


def test_a_one_row_table_for_each_organisation_passes(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    copy = tmp_path / "wharf-network"
    subprocess.run(
        [sys.executable, str(root / "scripts" / "new_module.py"), "network", "wharf",
         "--title-ar", "رصيف", "--into", str(copy)],
        check=True, capture_output=True, cwd=root,
    )
    package = copy / "kazsocial_wharf_network"
    sql = package / "migrations" / "0001_notes.sql"
    text = sql.read_text(encoding="utf-8")
    assert "    unique (tenant_id, id)\n" in text
    # The content table holds one row for each organisation too.
    text = text.replace(
        "    unique (tenant_id, id)\n", "    unique (tenant_id, id),\n    unique (tenant_id)\n")
    sql.write_text(text + _ONE_ROW, encoding="utf-8")
    with (package / "fixtures.py").open("a", encoding="utf-8") as out:
        out.write("\nROWS = {'wharf_setup': {'mode': 'fast'}}\n")
    info = tmp_path / "site" / "kazsocial_wharf_network-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: kazsocial-wharf-network\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(
        "[kazsocial.modules]\nwharf.network = kazsocial_wharf_network\n", encoding="utf-8")
    env = {**os.environ, "PYTHONUTF8": "1",
           "PYTHONPATH": os.pathsep.join([str(info.parent), str(copy)])}
    done = subprocess.run(
        [sys.executable, "-m", "kazsocial.testing", "wharf.network"], cwd=root, env=env,
        capture_output=True, check=False, timeout=900,
    )
    out = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    assert done.returncode == 0 and "No problems." in out, out[-4000:]


# -- finding 18: one derived id and table prefix --------------------------------


def _new_module():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "new_module.py"
    spec = importlib.util.spec_from_file_location("kx_r5_new_module", path)
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def test_a_channel_installs_beside_a_network_of_the_same_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kazsocial.kernel.manifest import load_manifest

    script = _new_module()
    network = tmp_path / "network"
    script.fill("network", "estuary", network, title_ar="مصب")
    info = tmp_path / "site" / "kazsocial_estuary_network-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: kazsocial-estuary-network\nVersion: 0.1.0\n", encoding="utf-8")
    (info / "entry_points.txt").write_text(
        "[kazsocial.modules]\nestuary.network = kazsocial_estuary_network\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(network))
    monkeypatch.syspath_prepend(str(info.parent))
    channel = tmp_path / "channel"
    script.fill("channel", "estuary", channel, title_ar="مصب")
    first = load_manifest(network / "kazsocial_estuary_network" / "module.toml")
    second = load_manifest(channel / "kazsocial_estuary_channel" / "module.toml")
    assert (first.id, tuple(first.table_prefixes)) == ("estuary.network", ("estuary_",))
    assert (second.id, tuple(second.table_prefixes)) == ("estuarych.channel", ("estuarych_",))
    sql = next((channel / "kazsocial_estuary_channel" / "migrations").glob("*.sql"))
    assert "create table estuarych_chats" in sql.read_text(encoding="utf-8")


def test_the_collision_check_reads_the_id_that_is_written(monkeypatch) -> None:
    script = _new_module()
    taken = [("estuarych.channel", "installed", type("M", (), {
        "prefixes": ("other.",), "table_prefixes": ()})())]
    monkeypatch.setattr(script, "_taken", lambda: taken)
    with pytest.raises(SystemExit):
        script._check_free("channel", "estuary", "estuarych.")


# -- finding 19: the short example needs rows that are already there ------------

_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("guide, claim", [
    ("10-developer-guide.md", "starts from an empty database"),
    ("10-developer-guide.ar.md", "يبدأ من قاعدة بيانات فارغة"),
])
def test_the_short_example_lists_the_rows_it_needs(guide: str, claim: str) -> None:
    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    block = text.index("```python runtime")
    before = text[text.rindex("`runtime.desk_for(connection_id)`", 0, block):block]
    assert claim not in before and "From an empty database" not in text[block:block + 400]
    for needed in ("create_tenant", "apply_profile", "create_workspace", "create_connection",
                   "issue_code", "scripts/first_reply.py"):
        assert needed in before, needed


# -- finding 20 and Telegram 2: the printed private flow -------------------------


def _private_flow(guide: str):
    text = (_ROOT / "docs" / guide).read_text(encoding="utf-8")
    blocks = [block for block in re.findall(r"```python\n(.*?)```", text, re.DOTALL)
              if 'action_id="flows.send_private"' in block]
    assert len(blocks) == 1
    names: dict[str, object] = {}
    exec(blocks[0], names)  # noqa: S102 - the guide's own block, as printed
    return names["flow"], text


@pytest.mark.parametrize("guide", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_printed_private_flow_fits_the_network_starter(guide: str) -> None:
    flow, text = _private_flow(guide)
    kinds = (_ROOT / "templates" / "network" / "kazsocial_place_network" / "kinds.py").read_text(
        encoding="utf-8")
    assert f'Declaration("{flow.interaction_kind}"' in kinds
    for needed in ('("conversations.send_private", "send_private", "conversation")',
                   "`conversations.approval.send_private`"):
        assert needed in text, needed


@pytest.mark.parametrize("guide", ["10-developer-guide.md", "10-developer-guide.ar.md"])
def test_the_printed_private_flow_is_stored(resume_ready, guide: str) -> None:  # noqa: F811
    from kazsocial.modules.flows.adapters.postgres import PostgresFlowStore

    flow, _text = _private_flow(guide)

    async def scenario() -> None:
        import test_runtime_repair as repair

        world = await repair._resume_org(resume_ready, hold=False)
        await PostgresFlowStore({"database": resume_ready.app}).create_flow(world.ctx, flow)

    run(scenario())


# -- Reddit 1, 9, 10: the check's stand-ins ------------------------------------


def test_a_modules_own_http_is_the_one_the_check_uses_and_counts() -> None:
    from kazsocial.options.gates import _adapter_config, _RecordingHttp

    class Simulated:
        asked: list = []

        async def request(self, ctx, request):
            self.asked.append(request)
            return "answer"

    mine = Simulated()

    class Adapter:
        @classmethod
        def for_check(cls):
            return {"http": mine}

    recording = _RecordingHttp()
    config = _adapter_config(Adapter, recording)  # type: ignore[arg-type]
    assert config["http"] is mine
    assert run(config["http"].request(None, "made-up")) == "answer"
    assert recording.calls == ["made-up"]


def test_the_runtime_drive_uses_the_modules_own_http() -> None:
    from kazsocial.testing.binding import _config_for

    class Simulated:
        async def request(self, ctx, request):
            return "answer"

    calls: list = []
    config = _config_for((), calls=calls)
    assert "http" in config
    from kazsocial.testing.binding import _take_double

    mine = Simulated()
    _take_double(config, "http", mine, calls)
    assert config["http"] is mine
    assert run(config["http"].request(None, "made-up")) == "answer" and calls == ["made-up"]


def test_the_stand_ins_are_the_ports_own_types() -> None:
    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.conversations.ports import ConnectedAccount, Interaction, NetworkPerson
    from kazsocial.options.gates import _LENT

    store = _LENT["store"]
    account = run(store["get_account"](None, new_id()))
    assert isinstance(account, ConnectedAccount) and account.connected_at.tzinfo
    assert account.external_id == "harbour-account" and account.webhook_secret_ref is None
    assert isinstance(run(store["get_person"](None, new_id())), NetworkPerson)
    assert isinstance(run(store["get_interaction"](None, new_id())), Interaction)


def test_the_stand_in_vault_can_keep_and_drop_a_renewed_token() -> None:
    from kazsocial.modules.security.ports import SecretValue
    from kazsocial.options.gates import _StandInVault

    async def scenario() -> None:
        vault = _StandInVault()
        ref = await vault.put(None, "made-up", SecretValue("new-token"), purpose="made-up")
        assert (await vault.resolve(None, ref)).reveal() == "new-token"
        renewed = await vault.rotate(None, ref, SecretValue("newer-token"))
        assert (await vault.resolve(None, renewed)).reveal() == "newer-token"
        sealed = await vault.seal_value(None, SecretValue("kept"), aad=b"a")
        assert (await vault.open_value(None, sealed, aad=b"a")).reveal() == "kept"
        await vault.delete(None, ref)

    run(scenario())


# -- Reddit 2: a value in ROWS that the check cannot write ----------------------


def test_the_check_writes_ordinary_values_and_names_the_one_it_cannot(monkeypatch) -> None:
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from kazsocial.testing import check

    when = datetime(2026, 1, 2, tzinfo=timezone.utc)
    assert check._sql_text(1.5) == "'1.5'" and check._sql_text(None) == "null"
    assert check._sql_text(when) == "'2026-01-02T00:00:00+00:00'"

    module = SimpleNamespace(id="wharf.network", package="made_up_wharf")
    for value, said in (((1, 2), "tuple"), (b"x", "bytes")):
        fixtures = SimpleNamespace(ROWS={"wharf_rows": {"score": value}})
        monkeypatch.setitem(sys.modules, "made_up_wharf.fixtures", fixtures)
        monkeypatch.setitem(sys.modules, "made_up_wharf", SimpleNamespace())
        found = check._module_fixtures(module, {"wharf_rows": {"score"}})
        text = str(found)
        assert all(part in text for part in ("fixtures.ROWS", "wharf_rows", "score", said)), text


# -- Reddit 3: the install line names the KazSocial environment --------------------


def test_the_install_line_installs_into_the_kazsocial_environment(tmp_path: Path) -> None:
    import subprocess

    done = subprocess.run(
        [sys.executable, str(_ROOT / "scripts" / "new_module.py"), "network", "wharfline",
         "--title-ar", "رصيف", "--into", str(tmp_path / "copy")],
        capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    line = next(one for one in done.stdout.splitlines() if "uv pip install" in one)
    assert "--python python " not in line, line
    named = re.search(r'--python "([^"]+)"', line)
    assert named and Path(named.group(1)).is_file(), line
    own = _ROOT / ".venv"
    assert not own.is_dir() or Path(named.group(1)).is_relative_to(own), line


# -- Telegram 13: the check says what it is doing -------------------------------


def test_the_check_says_what_it_is_doing_before_each_long_step(monkeypatch, capsys) -> None:
    from types import SimpleNamespace

    from kazsocial.testing import check

    def stop(name: str) -> None:
        assert "Starting a disposable PostgreSQL" in capsys.readouterr().out
        raise RuntimeError("made up: stop here")

    monkeypatch.setattr(check, "_start", stop)
    assert check._database((), ())
    module = SimpleNamespace(id="wharf.network")
    monkeypatch.setattr(check, "modules_under_check", lambda *_: ((module,), ()))
    monkeypatch.setattr("kazsocial.kernel.loader.find_plugins", lambda: (module,))
    monkeypatch.setattr("kazsocial.kernel.loader.find_builtin", lambda: ())
    said: list[str] = []
    monkeypatch.setattr(check, "_contract", lambda *_: said.append(capsys.readouterr().out) or [])
    monkeypatch.setattr("kazsocial.testing.profiles.profile_problems", lambda *_: [])
    monkeypatch.setattr("kazsocial.testing.profiles.profile_notice_items", lambda *_: [])
    monkeypatch.setattr(check, "_database", lambda *_: [])
    check._check(())
    assert "Checking wharf.network's code and running it" in said[0], said


# -- Telegram 9: the README leads to the developer guide ------------------------


def test_the_readme_links_the_developer_guide() -> None:
    text = (_ROOT / "README.md").read_text(encoding="utf-8")
    for name in ("docs/09-progress.md", "docs/10-developer-guide.md",
                 "docs/10-developer-guide.ar.md"):
        assert f"]({name})" in text and (_ROOT / name).is_file(), name


# -- Reddit 16 and 18: say why, and say when nothing is wired -------------------


def test_an_event_kind_that_is_a_message_kind_says_so(tmp_path: Path) -> None:
    from kazsocial.testing.network import _inbound_problems

    outside._network(tmp_path, "kx_r5_events")
    module, installed = outside._load(tmp_path, "kx_r5_events", "sample.network")

    class Adapter:
        EVENT_EFFECTS = {"sample.private_note": None, "other.thing": None}

    said = [str(item) for item in _inbound_problems(module, installed, Adapter)]
    assert any("sample.private_note" in item and "also an interaction kind" in item
               for item in said), said
    assert not any("other.thing" in item and "also" in item for item in said), said


@pytest.mark.parametrize("kind, noted", [("stub", True), ("wired", False)])
def test_the_check_says_when_nothing_can_send_or_receive(kind: str, noted: bool) -> None:
    from types import SimpleNamespace

    from kazsocial.kernel.options import Status
    from kazsocial.testing.check import _nothing_wired

    status = Status.STUB if kind == "stub" else Status.WIRED
    anchors = ("py:made_up.adapters.network:Net", "py:made_up.kinds:PUBLIC_ACTIONS")
    options = [SimpleNamespace(status=Status.WIRED, anchor=anchors[1]),
               SimpleNamespace(status=status, anchor=anchors[0])]
    assert bool(_nothing_wired("made.network", options)) is noted


# -- finding 15, follow-up: the check's intake seals a reply token ---------------


def test_the_intake_the_check_drives_can_seal_a_reply_token() -> None:
    from kazsocial.modules.security.ports import SecretValue
    from kazsocial.testing.binding import _Vault

    sealed = run(_Vault({}).seal_value(None, SecretValue("made-up-token"), aad=b"a"))
    assert isinstance(sealed, bytes) and sealed
