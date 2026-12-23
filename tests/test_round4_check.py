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
