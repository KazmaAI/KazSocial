"""A stopped Docker is one sentence, and the module is not called faulty."""

from __future__ import annotations

from kazsocial.testing import check as checker

_STOPPED = (
    'error during connect: Get "http://%2F%2F.%2Fpipe%2Fdocker_engine": '
    "The system cannot find the file specified"
)


def test_a_stopped_docker_is_one_sentence_and_not_a_module_fault(
    monkeypatch, capsys,
) -> None:
    def stopped(_name: str) -> None:
        raise RuntimeError(_STOPPED)

    monkeypatch.setattr(checker, "_start", stopped)
    checker._state["notice"] = ""
    found = checker._database_body("kazsocial-module-check-gone", (), ())
    notice = checker._state["notice"]
    assert found == []
    assert "\n" not in notice
    assert "Docker is stopped, so this check did not run." in notice
    assert "Docker متوقف، لذا لم يُنفَّذ هذا الفحص." in notice
    assert "docker_engine" not in notice
    assert "fault" not in notice.lower()
    assert "problem" not in notice.lower()

    def missing(_name: str) -> None:
        raise RuntimeError("Unable to find image 'pgvector/pgvector:pg18' locally")

    monkeypatch.setattr(checker, "_start", missing)
    checker._state["notice"] = ""
    image = checker._database_body("kazsocial-module-check-gone", (), ())
    assert image
    assert checker._state["notice"] == ""

    sentence = notice

    def fake(_argv: object) -> list[object]:
        checker._state["notice"] = sentence
        return []

    monkeypatch.setattr(checker, "check", fake)
    # Not a fault of the module, and not a pass either: a build must not go green.
    assert checker.main([]) == checker.DID_NOT_RUN == 3
    printed = capsys.readouterr().out.strip()
    assert printed == sentence
    assert "No problems" not in printed
    assert "problem:" not in printed
