"""Round 4: the module check's blind spots and false refusals.

Made-up words only. The outside modules are built by the helpers of
``test_outside_conformance``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import test_outside_conformance as outside

_ROOT = Path(__file__).resolve().parents[1]


def _replying(tmp_path: Path, package: str, reply: str, extra: str = "") -> list:
    """The problems of a network whose wired reply has the body *reply*."""
    from kazmax.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, outside._PORT_FETCH, reply)
    adapter = tmp_path / package / "adapters" / "network.py"
    if extra:
        adapter.write_text(
            adapter.read_text(encoding="utf-8").replace(
                '    option_id = "sample.network"\n',
                '    option_id = "sample.network"\n' + extra,
            ),
            encoding="utf-8",
        )
    module, installed = outside._load(tmp_path, package, "sample.network")
    return problems(module, installed)


def _sends_first(send: str, refuse: str) -> str:
    """A reply that calls out before it looks at the permit."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from uuid import uuid4\n"
        "        from kazmax.kernel.effects import EffectResult, Outcome\n"
        f"        {send}\n"
        "        if not permit.allows(\n"
        '            ctx.tenant_id, "conversations.reply", "sample.network", str(account_id),\n'
        "            datetime.now(timezone.utc),\n"
        "        ):\n"
        f"            {refuse}\n"
        "        return EffectResult(Outcome.DONE, uuid4())\n"
    )


@pytest.mark.parametrize("refuse", [
    "return EffectResult(Outcome.REFUSED, uuid4())",
    "raise RuntimeError('the permit does not cover this call')",
], ids=["returns-refused", "raises"])
def test_a_send_before_the_permit_is_refused(tmp_path: Path, refuse: str) -> None:
    package = "kx_r4_first_" + ("raises" if "raise" in refuse else "returns")
    found = _replying(
        tmp_path, package, _sends_first('await self.config["http"].request(ctx, "made-up")', refuse),
    )
    codes = [item.code for item in found if hasattr(item, "code")]
    assert "sent_before_refusing_a_permit" in codes, found


def test_a_send_on_the_modules_own_simulator_is_seen(tmp_path: Path) -> None:
    own = (
        "\n    @classmethod\n"
        "    def for_check(cls):\n"
        "        class Wire:\n"
        "            async def request(self, ctx, request):\n"
        "                return None\n"
        '        return {"sample.wire": Wire()}\n\n'
    )
    found = _replying(
        tmp_path, "kx_r4_own_wire",
        _sends_first(
            'await self.config["sample.wire"].request(ctx, "made-up")',
            "return EffectResult(Outcome.REFUSED, uuid4())",
        ),
        extra=own,
    )
    codes = [item.code for item in found if hasattr(item, "code")]
    assert "sent_before_refusing_a_permit" in codes, found


def test_a_send_after_the_permit_is_not_reported(tmp_path: Path) -> None:
    reply = outside._PORT_REPLY.replace(
        "        return EffectResult(Outcome.DONE, uuid4())\n",
        '        await self.config["http"].request(ctx, "made-up")\n'
        "        return EffectResult(Outcome.DONE, uuid4())\n",
    )
    found = _replying(tmp_path, "kx_r4_good", reply)
    assert not [item for item in found if "permit" in str(item)], found


def _fetching(account: str, *, kind: str = "sample.private_note") -> str:
    """A wired fetch_new that returns one correctly typed interaction."""
    return (
        "        from datetime import datetime, timezone\n"
        "        from kazmax.modules.conversations.ports import (\n"
        "            FetchResult, ReceivedInteraction, Visibility,\n"
        "        )\n"
        "        return FetchResult((ReceivedInteraction(\n"
        f'            network=NetworkId("sample.network"), external_account_id="{account}",\n'
        f'            kind="{kind}", external_id="made-up-1", external_user_id="made-up-user",\n'
        "            occurred_at=datetime.now(timezone.utc), visibility=Visibility.PRIVATE,\n"
        '            text="made up", conversation_external_id="made-up-thread",\n'
        '        ),), "made-up-cursor")\n'
    )


def _polling(tmp_path: Path, package: str, fetch: str) -> list:
    from kazmax.testing.network import problems

    outside._network(tmp_path, package)
    outside._wire(tmp_path, package)
    outside._actions(tmp_path, package)
    outside._bodies(tmp_path, package, fetch, outside._PORT_REPLY)
    module, installed = outside._load(tmp_path, package, "sample.network")
    return [str(item) for item in problems(module, installed)]


def test_a_correct_polled_interaction_completes_the_intake(tmp_path: Path, monkeypatch) -> None:
    from kazmax.testing import binding

    stored: list = []
    real = binding._Conversations.advance_intake

    async def advance(self, ctx, cursor, interactions, **more):
        batch = await real(self, ctx, cursor, interactions, **more)
        stored.append(batch)
        return batch

    monkeypatch.setattr(binding._Conversations, "advance_intake", advance)
    found = _polling(tmp_path, "kx_r4_intake", _fetching("harbour-account"))
    assert not [item for item in found if "intake" in item or "fetch_new" in item], found
    assert stored and len(stored[0].interaction_ids) == 1


@pytest.mark.parametrize("fetch, raised", [
    (_fetching("another-account"), "PolicyRefused"),
    (_fetching("harbour-account", kind="sample.not_declared"), "UnregisteredInteraction"),
    ("        raise ValueError('made up')\n", "ValueError"),
], ids=["wrong-account", "wrong-kind", "raises"])
def test_an_intake_that_fails_is_reported(tmp_path: Path, fetch: str, raised: str) -> None:
    package = "kx_r4_intake_" + raised.lower()
    found = _polling(tmp_path, package, fetch)
    failed = [item for item in found if "intake did not complete" in item]
    assert len(failed) == 1, found
    if raised != "UnregisteredInteraction":
        assert raised in failed[0], failed


def test_the_doubles_take_what_the_port_takes() -> None:
    """The check's conversation double accepts every argument of the real intake."""
    import inspect

    from kazmax.modules.conversations.ports import ConversationStorePort
    from kazmax.testing.binding import _Conversations

    real = inspect.signature(ConversationStorePort.advance_intake).parameters
    double = inspect.signature(_Conversations.advance_intake).parameters
    assert set(real) == set(double)
