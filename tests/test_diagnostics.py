"""Each diagnostic code has its own English and Arabic, and fields are not parsed."""

from __future__ import annotations

from kazsocial.kernel.diagnostics import CODES, note
from kazsocial.testing.check import explain
from kazsocial.testing.support import _action_option_involves


def test_every_code_has_its_own_text() -> None:
    """The index names every code, and each one has both languages and a remedy."""
    assert "unclassified" in CODES
    seen: set[str] = set()
    for code, spec in CODES.items():
        assert code not in seen
        seen.add(code)
        made = note(code, f"sample: {code}")
        assert made.code == code
        assert made.ar == spec.ar
        assert made.do_en == spec.do_en
        assert made.do_ar == spec.do_ar
        assert made.ar.strip()
        assert made.do_en.strip()
        assert made.do_ar.strip()
        assert made.ar != str(made)
        shown = explain(made)
        assert shown.code == code
        assert shown.ar == spec.ar


def test_a_problem_the_check_writes_carries_a_code() -> None:
    """A free sentence stays unclassified. A sentence the check writes carries a code.

    An unexpected exception stays a free sentence. The check does not invent a
    code by reading the English.
    """
    import re
    from pathlib import Path

    shown = explain("a person wrote this sentence")
    assert shown.code == "unclassified"
    root = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "testing"
    pattern = re.compile(
        r"""(?:\bappend|\breturn)\b.*(?:f?["']\{module\.id\}:|f?["'][A-Z]|\[f?["'][A-Z])"""
    )
    names = {"binding.py", "channel.py", "network.py", "profiles.py", "support.py", "deletion.py"}
    bare: list[str] = []
    for path in sorted(root.glob("*.py")):
        if path.name not in names:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "note(" in line or "coded(" in line:
                continue
            if not pattern.search(line):
                continue
            # An unexpected exception stays a free sentence. It is unclassified.
            if any(token in line for token in ("{exc}", "{type(exc)", "could not")):
                continue
            bare.append(f"{path.name}:{number}: {line.strip()}")
    assert bare == []


def test_a_bare_sentence_is_not_matched() -> None:
    """Searching the English is not how a code is chosen."""
    shown = explain("river.network: no floors")
    assert shown.code == "unclassified"
    assert shown.ar != CODES["no_floors"].ar


def test_a_collision_passes_owner_and_claimant_as_fields() -> None:
    """The claimant is a field. The same English without fields does not count."""
    item = note(
        "action_claimed",
        "demo: action kind demo.reply owner=demo claimant=other options=demo.reply",
        owner="demo",
        claimant="other",
        options="demo.reply",
    )
    assert item.fields["owner"] == "demo"
    assert item.fields["claimant"] == "other"
    assert _action_option_involves(item, "other")
    plain = "demo: action kind demo.reply owner=demo claimant=other options=demo.reply"
    assert not _action_option_involves(plain, "other")


def test_a_webhook_failure_is_not_the_option_id_remedy() -> None:
    """NotWired from verify_webhook is its own code."""
    shown = explain(note(
        "webhook_raised",
        "MastodonNetwork.verify_webhook: a webhook check raised NotWired",
    ))
    assert shown.code == "webhook_raised"
    assert shown.ar != CODES["raised_notwired"].ar
    assert "option_id" not in shown.do_en
