"""A network added later shows in the screens by itself. The one here is made up."""

from __future__ import annotations

from pathlib import Path

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.conversations.ports import ConnectField, ConnectForm
from kazsocial.modules.conversations.services.accounts import AccountConnectService
from kazsocial.modules.runtime.services.registry import AdapterRegistry
from test_start import run
from test_web_api import _app, _call

SCREEN = Path(__file__).resolve().parents[1] / "src/kazsocial/ui/web/pages/networks.js"


class MadeUpNetwork:
    CONNECT = ConnectForm(keys=(
        ConnectField("external_id", Bilingual("Box number", "رقم الصندوق")),
        ConnectField("token", Bilingual("Token", "الرمز"), secret=True),
    ))


class Store:
    def __init__(self, on: bool) -> None:
        self.on = on

    async def network_open(self, ctx, module_id):
        return self.on


def _service(on: bool = True) -> AccountConnectService:
    registry = AdapterRegistry(
        {"made.network": MadeUpNetwork()}, {}, {}, {},
        {"made.network": ("made", Bilingual("Made up", "مختلقة"))})
    return AccountConnectService(registry, Store(on), None)


def test_a_new_network_is_listed_with_what_it_asks() -> None:
    async def scenario() -> None:
        status, _, body = await _call(_app(account_connect=_service()), "GET", "/v1/networks")
        assert status == 200
        only = body["items"][0]
        assert only["id"] == "made.network" and only["sign_in"] is False
        assert [(k["name"], k["secret"]) for k in only["keys"]] == [
            ("external_id", False), ("token", True)]

    run(scenario())


def test_a_network_of_a_module_that_is_off_is_not_listed() -> None:
    async def scenario() -> None:
        _, _, body = await _call(_app(account_connect=_service(on=False)), "GET", "/v1/networks")
        assert body["items"] == []

    run(scenario())


def test_the_screen_names_no_platform() -> None:
    words = SCREEN.read_text(encoding="utf-8").casefold()
    for platform in ("whatsapp", "instagram", "messenger", "telegram", "x.network"):
        assert platform not in words, platform
