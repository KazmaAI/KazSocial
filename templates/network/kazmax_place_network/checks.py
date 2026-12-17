"""Checks that run with no network and no database.

The developer guide quotes the blocks below. Each block runs on its own.
"""

from __future__ import annotations


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is missing or blank."""
    return not bool(secret and secret.strip())


def demo_secret() -> None:
    """An empty secret is refused. A real secret is not treated as empty."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False


demo_secret()


def demo_kinds() -> None:
    """A network id is a dotted id under the module prefix."""
    from kazmax.kernel.i18n import Bilingual as B
    from kazmax.kernel.registry import Declaration

    networks = (Declaration("place.network", B("Place", "مكان")),)
    floors = (
        Declaration(
            "place.floor.one_rule",
            B("One rule", "قاعدة واحدة"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "place.network"
    assert floors[0].id.startswith("place.")


demo_kinds()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazmax.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.network")
    except NotWired as exc:
        assert exc.option_id == "place.network"
    else:
        raise AssertionError("a stub must raise NotWired")


demo_stub()
