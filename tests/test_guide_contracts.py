"""The channel contract tables in the developer guide come from the code.

``scripts/gen_guide_contracts.py --write`` updates them; this fails when a
guide is behind the classes it documents.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = ROOT / "scripts" / "gen_guide_contracts.py"


def _generator():
    spec = importlib.util.spec_from_file_location("gen_guide_contracts", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_guide_contract_tables_match_the_code() -> None:
    """Both guides print the current ChannelPort contracts."""
    generator = _generator()
    behind = []
    for lang, path in generator.GUIDES.items():
        text = generator._read(path)
        if generator.guide_with_blocks(text, lang) != text:
            behind.append(path.name)
    assert behind == [], behind


#: What each answered channel question must leave in each guide. Code names are
#: shared; the one phrase per language is the sentence itself.
_ANCHORS = {
    "en": (
        "ApprovalDesk.issue_code", "PostgresChannelLinks", "ChannelLinkStore",
        "channel_approval_cards.draft_id", "approval_decisions",
        "public key", "bot_token", "SecretStorePort.resolve", "RequestSignerPort",
        "ApprovalDesk.receive", "WebhookReply", "handshake",
        "profile does not set them", "no table option", "None is optional",
        "database.read(ctx, work)", "database.transaction(ctx, work)",
        "endpoint", "A refused card", "TERMS.md",
    ),
    "ar": (
        "ApprovalDesk.issue_code", "PostgresChannelLinks", "ChannelLinkStore",
        "channel_approval_cards.draft_id", "approval_decisions",
        "مفتاح علني", "bot_token", "SecretStorePort.resolve", "RequestSignerPort",
        "ApprovalDesk.receive", "WebhookReply", "handshake",
        "يضبطهما: القناة ترسل البطاقات", "ولا خيار جدول", "لا شيء منها اختياري",
        "database.read(ctx, work)", "database.transaction(ctx, work)",
        "endpoint", "بطاقة مرفوضة", "TERMS.md",
    ),
}


def test_the_guides_answer_the_channel_questions() -> None:
    """Both guides answer the Discord builder's questions, in their own language."""
    generator = _generator()
    for lang, path in generator.GUIDES.items():
        text = generator._read(path)
        missing = [anchor for anchor in _ANCHORS[lang] if anchor not in text]
        assert missing == [], (path.name, missing)


def test_a_marked_default_is_listed_whatever_its_name() -> None:
    """The generator does not know one method's name. The port marks it."""
    import inspect

    from kazsocial.modules.conversations.ports import NetworkPort

    generator = _generator()
    assert "text_length" not in inspect.getsource(generator.port_methods)
    assert "text_length" in generator.port_methods(NetworkPort)

    class Box:
        def skipped(self) -> None:
            """A default the contract does not name."""

        def kept(self) -> int:
            """A default the port marks."""
            return 1

    Box.kept.__kazsocial_contract__ = True  # type: ignore[attr-defined]
    assert generator.port_methods(Box) == ["kept"]
