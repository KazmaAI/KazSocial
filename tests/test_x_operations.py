"""The X API operation catalogue: every operation has an Arabic title and an option."""

from __future__ import annotations

import json
import re
import socket
from pathlib import Path

import pytest

from kazmax.kernel.i18n import Bilingual
from kazmax.options.anchors import ID_PATTERN
from kazmax.options.areas import x as x_area
from kazmax.options.model import Area

X_ADAPTERS = Path(x_area.__file__).resolve().parents[2] / "adapters" / "x"
_ARABIC_LETTER = re.compile("[ء-ي]")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("X tests must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _operations() -> list[dict[str, object]]:
    return json.loads((X_ADAPTERS / "operations.json").read_text(encoding="utf-8"))["operations"]


def _titles() -> dict[str, str]:
    return json.loads((X_ADAPTERS / "operations_ar.json").read_text(encoding="utf-8"))


def _missing_titles(operations: list[dict[str, object]], titles: dict[str, str]) -> list[str]:
    """Operations with no usable Arabic title: absent, empty, without Arabic, or the English copied."""
    out = []
    for op in operations:
        title = titles.get(str(op["id"]), "")
        if not _ARABIC_LETTER.search(title) or title.strip() == str(op["summary"]).strip():
            out.append(str(op["id"]))
    return out


def test_catalogue_is_x_openapi_2_175_with_276_operations() -> None:
    data = json.loads((X_ADAPTERS / "operations.json").read_text(encoding="utf-8"))
    assert data["spec_version"] == "2.175"
    ids = [op["id"] for op in data["operations"]]
    assert len(ids) == 276
    assert len(set(ids)) == 276
    assert len({op["tag"] for op in data["operations"]}) == 24


def test_every_operation_has_a_real_arabic_title() -> None:
    operations, titles = _operations(), _titles()
    assert _missing_titles(operations, titles) == []
    assert set(titles) == {str(op["id"]) for op in operations}, "titles for operations X does not have"
    assert len(set(titles.values())) == len(titles), "two operations share one Arabic title"


def test_missing_title_check_catches_gaps() -> None:
    # Negative control: the check above must notice a missing, Latin-only or copied title.
    operations = [
        {"id": "a", "summary": "Get A"}, {"id": "b", "summary": "Get B"}, {"id": "c", "summary": "C"},
    ]
    titles = {"a": "جلب أ", "b": "Get B"}
    assert _missing_titles(operations, titles) == ["b", "c"]


def test_every_operation_has_its_option() -> None:
    by_id = {opt.id: opt for opt in x_area.OPTIONS}
    titles = _titles()
    for op in _operations():
        op_id = str(op["id"])
        option = by_id.get(x_area.x_api_option_id(op_id))
        assert option is not None, f"no option for {op_id}"
        assert option.anchor == f"xop:{op_id}"
        assert option.area is Area.X_API
        assert option.title == Bilingual(str(op["summary"]), titles[op_id])
        assert option.notes.startswith(f"{op['method']} {op['path']}; auth: ")
        assert "; scopes: " in option.notes


def test_operation_option_ids_are_snake_case_and_distinct() -> None:
    ids = [x_area.x_api_option_id(str(op["id"])) for op in _operations()]
    assert len(set(ids)) == len(ids)
    for option_id in ids:
        assert ID_PATTERN.fullmatch(option_id), option_id
    assert x_area.x_api_option_id("getUsersMe") == "x.api.get_users_me"
    assert x_area.x_api_option_id("streamLikesSample10") == "x.api.stream_likes_sample10"
    assert x_area.x_api_option_id("getOpenApiSpec") == "x.api.get_open_api_spec"


def test_single_auth_operations_require_their_sign_in() -> None:
    by_id = {opt.id: opt for opt in x_area.OPTIONS}
    for op in _operations():
        option = by_id[x_area.x_api_option_id(str(op["id"]))]
        auth = list(op.get("auth") or [])  # type: ignore[call-overload]
        if len(auth) == 1:
            expected = {"user": "x.auth.oauth1", "oauth2": "x.auth.oauth2_pkce", "app": "x.auth.app_bearer"}
            assert option.requires == (expected[auth[0]],)
        else:
            assert option.requires == ()
