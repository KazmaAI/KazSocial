"""The module check supplies the settings reader an adapter is told to use."""

from __future__ import annotations

import asyncio

from kazsocial.testing.binding import _also_strict, _config_for


def test_the_binding_supplies_declared_defaults_and_tries_the_strictest(sample_tree) -> None:
    """A reader answers the declared default, then the strictest bounded value."""
    sample_tree.add("river.network", files={
        "settings.py": (
            "from types import SimpleNamespace\n"
            "SETTINGS = (\n"
            "    SimpleNamespace(id='river.reply.max_chars', default=500, minimum=1, maximum=500),\n"
            "    SimpleNamespace(id='river.contact.email', default=None),\n"
            ")\n"
        ),
    })
    config = _config_for(sample_tree.modules())
    reader = config["settings"]
    assert asyncio.run(reader.value(None, "river.reply.max_chars")) == 500
    assert asyncio.run(reader.value(None, "river.contact.email")) is None

    seen: list[object] = []

    async def drive() -> None:
        seen.append(await reader.value(None, "river.reply.max_chars"))

    asyncio.run(_also_strict(reader, drive))
    assert seen == [500, 1]
