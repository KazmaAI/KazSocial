"""Paths and module paths named in the agent docs exist.

The architecture, the conventions and AGENTS.md are checked. A backtick that
is a repository path must be a file or a directory. A backtick that is a
``kazsocial`` module, or a module plus an attribute, must import.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    ROOT / "AGENTS.md",
    ROOT / "docs" / "06-architecture.md",
    ROOT / "docs" / "07-conventions.md",
    ROOT / "docs" / "10-developer-guide.md",
    ROOT / "docs" / "10-developer-guide.ar.md",
)
_TICK = re.compile(r"`([^`\n]+)`")
_PATH = re.compile(r"^(?:src|docs|tests|scripts|deploy|templates)/[A-Za-z0-9_./-]+$")
_MODULE = re.compile(r"^kazsocial(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")
_LINK = re.compile(r"\(((?:\.\./)?(?:src|docs|tests|scripts|deploy|templates)/[^)\s]+)\)")
_FENCE = re.compile(r"```python runnable\n(.*?)```", re.DOTALL)


def _tokens() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in DOCS:
        text = path.read_text(encoding="utf-8")
        where = path.relative_to(ROOT).as_posix()
        for token in _TICK.findall(text):
            found.append((where, token.strip()))
        for link in _LINK.findall(text):
            found.append((where, link.removeprefix("../")))
    return found


def _path_ok(token: str) -> bool:
    return (ROOT / token).exists()


def _module_ok(token: str) -> bool:
    parts = token.split(".")
    for cut in range(len(parts), 0, -1):
        name = ".".join(parts[:cut])
        try:
            obj = importlib.import_module(name)
        except ImportError:
            continue
        for attr in parts[cut:]:
            if not hasattr(obj, attr):
                return False
            obj = getattr(obj, attr)
        return True
    return False


def test_the_guide_names_every_networkport_parameter_and_outbound_field() -> None:
    """Both guides list NetworkPort parameters and OutboundRequest fields."""
    import inspect
    from dataclasses import fields

    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.modules.security.ports import OutboundRequest

    guides = [
        (ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8"),
        (ROOT / "docs" / "10-developer-guide.ar.md").read_text(encoding="utf-8"),
    ]
    for name in sorted(NetworkPort.__abstractmethods__):
        params = inspect.signature(getattr(NetworkPort, name)).parameters
        for guide in guides:
            assert name in guide, name
            for param in params:
                if param == "self":
                    continue
                assert param in guide, (name, param)
    for item in fields(OutboundRequest):
        for guide in guides:
            assert item.name in guide, item.name
    from kazsocial.kernel.effects import EffectResult
    from kazsocial.modules.conversations.ports import (
        FloorVerdict, NetworkCapabilities, ProposedAction,
    )
    for cls in (FloorVerdict, ProposedAction, NetworkCapabilities, EffectResult):
        for item in fields(cls):
            for guide in guides:
                assert item.name in guide, (cls.__name__, item.name)


def test_guide_examples_run_and_come_from_the_templates() -> None:
    """Each runnable Python fence is copied from a starter and runs."""
    bodies = [
        path.read_text(encoding="utf-8")
        for path in (ROOT / "templates").rglob("*.py")
    ]
    for guide in (ROOT / "docs" / "10-developer-guide.md",
                  ROOT / "docs" / "10-developer-guide.ar.md"):
        blocks = _FENCE.findall(guide.read_text(encoding="utf-8"))
        assert blocks, guide.name
        for block in blocks:
            assert any(block in body for body in bodies), block[:60]
            exec(block, {"__name__": "guide_example"})


def test_doc_paths_and_module_paths_exist() -> None:
    missing = []
    for where, token in _tokens():
        if _PATH.fullmatch(token) and not _path_ok(token):
            missing.append(f"{where}: {token}")
        elif _MODULE.fullmatch(token) and not _module_ok(token):
            missing.append(f"{where}: {token}")
    assert missing == []


def test_the_guides_do_not_instruct_what_the_check_refuses() -> None:
    """No guide tells a stub to act first, or a pure method to raise NotWired.

    A pure method answers the closed value: False, None, or (). Both
    languages say so.
    """
    guides = {
        "en": (ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8"),
        "ar": (ROOT / "docs" / "10-developer-guide.ar.md").read_text(encoding="utf-8"),
    }
    refused = {
        "en": (
            "then raise `NotWired`", "stays unwired",
            "After the secret and the required headers are present, a stub raises",
        ),
        "ar": (
            "ثم يرفع\n`NotWired`", "يبقى غير موصول",
            "الرؤوس اللازمة، الوهمي يرفع",
        ),
    }
    for language, text in guides.items():
        for phrase in refused[language]:
            assert phrase not in text, (language, phrase)
    required = {
        "en": (
            "`verify_webhook` is pure", "It never raises `NotWired`",
            "outward stub, such as `send_card`",
        ),
        "ar": ("`verify_webhook` نقية", "لا ترفع `NotWired` أبدا", "أبق `NotWired` لوهمي صادر"),
    }
    for language, phrases in required.items():
        for phrase in phrases:
            assert phrase in guides[language], (language, phrase)
    matrix = {
        "en": ("| Pure method | The closed answer |", "| `verify_webhook` |",
               "| `handshake`, `accept_challenge` |", "| `parse_webhook`, `receive` |"),
        "ar": ("| الطريقة النقية | الجواب المغلق |", "| `verify_webhook` |",
               "| `handshake`، `accept_challenge` |", "| `parse_webhook`، `receive` |"),
    }
    for language, rows in matrix.items():
        for row in rows:
            assert row in guides[language], (language, row)


def test_the_guides_walk_through_intake_and_name_each_private_send_check() -> None:
    """Both guides have the steps, in their own language.

    The runtime proves each step; this reads the two guides so neither falls
    behind the other, or behind the code.
    """
    en = (ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8")
    ar = (ROOT / "docs" / "10-developer-guide.ar.md").read_text(encoding="utf-8")
    for word in ("fetch_new", "observe_person", "advance_intake", "Host.poll"):
        assert word in en, word
        assert word in ar, word
    assert "first matching flow" in en
    assert "أول تدفق مطابق" in ar
    for word in ("opted out", "reply window", "template"):
        assert word in en, word
    for word in ("لم ينسحب", "نافذة الرد", "قالب"):
        assert word in ar, word


def test_the_five_guide_sentences_agree() -> None:
    """Codex 37: the five sentences say the same thing in both guides.

    Manifests stay manifests. The class name ``Option`` stays. ``body``
    defaults to ``None``. A record annotation is two backticks, not quotation
    marks. A channel declares no network id, and may still declare the rest.
    """
    en = re.sub(r"\s+", " ", (ROOT / "docs" / "10-developer-guide.md").read_text(encoding="utf-8"))
    ar = re.sub(r"\s+", " ", (ROOT / "docs" / "10-developer-guide.ar.md").read_text(encoding="utf-8"))
    assert "1. The kernel: manifests, the loader, registries, `Permit`, and the gates." in en
    assert "1. النواة: ملفات البيان، والمحمّل، والسجلات، و`Permit`، والبوابات." in ar
    assert "`options.py` is one `Option` per capability." in en
    assert "`options.py` هو `Option` واحد لكل قدرة." in ar
    assert "`body` defaults to `None`." in en
    assert "`body` أصله `None`." in ar
    assert "two backtick characters on each side" in en
    assert "علامتي backtick على كل جانب" in ar
    assert "علامتي اقتباس" not in ar
    assert "A staff channel declares no network id, no interaction kind and no floor." in en
    assert "قناة الموظفين لا تعلن معرّف شبكة ولا نوع تفاعل ولا قاعدة." in ar
    assert "لا تعلن شيئا للقناة" not in ar


def test_the_guides_name_the_journal_reconciliation_contract() -> None:
    """Codex 28: both guides say how a reconcile answer enters the journal."""
    for name in ("10-developer-guide.md", "10-developer-guide.ar.md"):
        text = (ROOT / "docs" / name).read_text(encoding="utf-8")
        assert "journal_reconciliation" in text, name
        assert "kazsocial.modules.effects.ports" in text, name
        assert "unknown" in text, name
