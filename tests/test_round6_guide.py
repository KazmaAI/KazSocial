"""Round 6: what an outside developer could not learn from the guide or the check."""

from __future__ import annotations

import importlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {
    "en": ROOT / "docs" / "10-developer-guide.md",
    "ar": ROOT / "docs" / "10-developer-guide.ar.md",
}

# -- the module check says what it called (items 14 and 17) -------------------

_PERMIT = """        from datetime import datetime, timezone
        from types import SimpleNamespace
        from uuid import uuid4
        from kazsocial.kernel.effects import EffectResult, Outcome
        from kazsocial.kernel.errors import RefusedBeforeEffect
        if not permit.allows(
            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),
            datetime.now(timezone.utc),
        ):
            return EffectResult(Outcome.REFUSED, uuid4())
        import json
        seen = await self.config["http"].request(ctx, SimpleNamespace(
            method="GET", url="https://example.invalid/rooms/r1/members?access_token=hidden",
            body=b"private words"))
"""

_RETURNS = _PERMIT + """        if not json.loads(seen.body).get("member"):
            return EffectResult(Outcome.REFUSED, uuid4(), detail="the person left the room")
        await self.config["http"].request(ctx, SimpleNamespace(
            method="PUT", url="https://example.invalid/rooms/r1/send", body=b"private words"))
        return EffectResult(Outcome.DONE, uuid4())
"""

_RAISES = _PERMIT + """        if not json.loads(seen.body).get("member"):
            raise RefusedBeforeEffect("The room is closed.", reason="room_closed")
        return EffectResult(Outcome.DONE, uuid4())
"""

_OWN_CLIENT = """
    @classmethod
    def for_check(cls):
        from types import SimpleNamespace

        class Own:
            async def request(self, ctx, request):
                return SimpleNamespace(status=200, headers={}, body=b'{"member": false}')

        return {"http": Own()}
"""

_BY_REQUEST = """
    @classmethod
    def for_check(cls):
        from kazsocial_place_network.simulator import PlaceAnswers

        return {"http": PlaceAnswers({
            ("GET", "/rooms/r1/members"): {"member": True},
            ("PUT", "/rooms/r1/send"): {"id": "made-up"},
        })}
"""


def _checked(tmp_path: Path, package: str, reply: str, extra: str = "") -> list:
    from kazsocial.testing.network import problems
    from test_outside_conformance import (
        _PORT_FETCH, _actions, _bodies, _load, _network, _wire_methods,
    )

    _network(tmp_path, package)
    _wire_methods(tmp_path, package, ("fetch_new", "reply"))
    _actions(tmp_path, package)
    _bodies(tmp_path, package, _PORT_FETCH, reply)
    if extra:
        adapter = tmp_path / package / "adapters" / "network.py"
        adapter.write_text(adapter.read_text(encoding="utf-8") + extra, encoding="utf-8")
    module, installed = _load(tmp_path, package, "sample.network")
    return list(problems(module, installed))


def _arabic(found: list) -> str:
    """The Arabic of each problem that has one: a plain sentence has none."""
    return " ".join(getattr(item, "ar", "") for item in found)


@pytest.mark.parametrize(("name", "reply", "code", "detail"), [
    ("returned", _RETURNS, "refused", "the person left the room"),
    ("raised", _RAISES, "room_closed", "The room is closed."),
])
def test_a_call_that_does_not_complete_names_the_client_requests_and_refusal(
    tmp_path: Path, name: str, reply: str, code: str, detail: str,
) -> None:
    found = [item for item in _checked(tmp_path, f"kx_r6g_{name}", reply)
             if "reply" in item and ("complete" in item or "raised" in item)]
    assert found, "the refusal is not reported"
    text = " ".join(found)
    for needed in ("check's stand-in client", "GET /rooms/r1/members", code, detail):
        assert needed in text, (needed, text)
        assert needed == "check's stand-in client" or needed in _arabic(found)
    for secret in ("access_token", "hidden", "private words", "PUT /rooms"):
        assert secret not in text and secret not in _arabic(found), secret


def test_the_message_says_when_the_client_is_the_modules_own(tmp_path: Path) -> None:
    found = [item for item in _checked(tmp_path, "kx_r6g_own", _RETURNS, _OWN_CLIENT)
             if "does not complete" in item]
    assert found
    assert "your for_check client" in found[0], found[0]
    assert "stand-in" not in found[0], found[0]


def test_answers_by_request_from_the_starter_let_the_same_send_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "templates" / "network"))
    found = _checked(tmp_path, "kx_r6g_ways", _RETURNS, _BY_REQUEST)
    assert not [item for item in found if "reply" in item], found


# -- the terms notice says what is missing (item 13) --------------------------


def _starter(dest: Path, kind: str, name: str) -> Path:
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "new_module.py"), kind, name,
         "--title-ar", "ريشة", "--into", str(dest)],
        capture_output=True, check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return dest


def test_a_missing_terms_record_names_the_profile_the_notice_and_the_parts(
    tmp_path: Path,
) -> None:
    from kazsocial.kernel.loader import find_builtin, find_plugins
    from kazsocial.testing.profiles import profile_problems

    dest = _starter(tmp_path / "module", "network", "reed")
    package = "kazsocial_reed_network"
    profile = dest / package / "profiles" / "reed.profile.toml"
    text = profile.read_text(encoding="utf-8").split("[[notices]]")[0]
    profile.write_text(
        text
        + '[[notices]]\nen = "Read on 17 December 2026."\nar = "قُرئت الشروط."\n'
        + 'source = "https://example.com/terms"\n'
        + '[[notices]]\nen = "The terms were read."\nar = "تاريخ القراءة 17 ديسمبر 2026."\n'
        + 'source = "docs/terms.md"\n',
        encoding="utf-8",
    )
    sys.path.insert(0, str(dest))
    try:
        importlib.invalidate_caches()
        found = find_plugins([SimpleNamespace(name="reed.network", value=package)])
        problems = profile_problems(found[0], tuple(find_builtin()) + found)
    finally:
        sys.path.remove(str(dest))
    said = [item for item in problems if item.code == "platform_terms"]
    assert len(said) == 1, problems
    english, arabic = said[0].do_en, said[0].do_ar
    for needed in (
        "reed.profile", "notice 1 lacks: a date in the Arabic text",
        "notice 2 lacks: a date in the English text, an https page in source",
        "terms_read",
    ):
        assert needed in english, (needed, english)
    assert "reed.profile" in arabic and "1" in arabic and "2" in arabic
    assert "both texts" in said[0].do_en


# -- the starter's samples come away in pairs (item 1) ------------------------


@pytest.mark.parametrize(("kind", "gone"), [
    ("network", ("kazsocial_{name}_network/simulator.py", "tests/test_simulator.py")),
    ("network", ("kazsocial_{name}_network/http_call.py",)),
    ("channel", ("kazsocial_{name}_channel/simulator.py", "tests/test_simulator.py")),
    ("channel", ("kazsocial_{name}_channel/http_call.py",)),
])
def test_deleting_a_sample_leaves_the_other_tests_passing(
    tmp_path: Path, kind: str, gone: tuple[str, ...],
) -> None:
    name = "sedge"
    dest = _starter(tmp_path / "module", kind, name)
    for item in gone:
        path = dest / item.format(name=name)
        assert path.is_file(), item
        path.unlink()
    prefix = f"{name}ch" if kind == "channel" else name
    meta = tmp_path / "site" / f"kazsocial_{name}_{kind}-0.1.0.dist-info"
    meta.mkdir(parents=True)
    (meta / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: kazsocial-{name}-{kind}\nVersion: 0.1.0\n", encoding="utf-8")
    (meta / "entry_points.txt").write_text(
        f"[kazsocial.modules]\n{prefix}.{kind} = kazsocial_{name}_{kind}\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(dest), str(meta.parent)]))
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=dest, env=env, capture_output=True, check=False, timeout=300,
    )
    out = done.stdout.decode("utf-8", "replace")
    assert done.returncode == 0, out[-3000:]


# -- the guide lists the records from the code (items 8 and 18) ---------------


def _generator():
    spec = importlib.util.spec_from_file_location(
        "gen_guide_contracts_r6", ROOT / "scripts" / "gen_guide_contracts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("block", ["received", "outgoing", "account", "journal-record"])
def test_both_guides_print_the_record_from_the_code(block: str) -> None:
    generator = _generator()
    for lang, path in generator.GUIDES.items():
        assert generator.block(block, lang) in generator._read(path).replace("\r\n", "\n"), lang


def test_the_tables_hold_every_field() -> None:
    from dataclasses import fields

    from kazsocial.modules.conversations.ports import (
        ConnectedAccount, OutgoingContent, ReceivedInteraction,
    )
    from kazsocial.modules.effects.ports import EffectRecord

    for block, record in (
        ("received", ReceivedInteraction), ("outgoing", OutgoingContent),
        ("account", ConnectedAccount), ("journal-record", EffectRecord),
    ):
        text = _generator().block(block, "en")
        for item in fields(record):
            assert f"| `{item.name}` |" in text, (block, item.name)


#: One phrase per answered item that both guides must carry.
_ANSWERS = (
    ("conversations.person.blocked",),      # 3
    ("PlaceAnswers",),                      # 14, 17
    ("for_check",),
    ("conv_publications",),                 # 15
    ('purpose="network"',),                 # 9
    ('runtime_needs = {"journal": ("get",)}',),  # 8
    ("test_simulator.py",),                 # 1
)


@pytest.mark.parametrize("phrase", [item[0] for item in _ANSWERS])
def test_both_guides_answer(phrase: str) -> None:
    for lang, path in GUIDES.items():
        assert phrase in path.read_text(encoding="utf-8"), (lang, phrase)


def test_the_account_value_example_keeps_a_value_and_reads_it_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "templates" / "network"))
    importlib.import_module("kazsocial_place_network.checks").demo_account_value()
