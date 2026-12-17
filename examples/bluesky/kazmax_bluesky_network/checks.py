"""Checks that run with no network and no database.

The developer guide quotes the blocks below. Each block runs on its own.
"""

from __future__ import annotations


def vault_reference(value: object) -> bool:
    """True when value is a vault reference. A raw token is not."""
    if not isinstance(value, str):
        return False
    if any(character.isspace() for character in value):
        return False
    rest = value.removeprefix("secret://")
    return rest != value and bool(rest)


def demo_vault() -> None:
    """A vault reference is secret://. A raw token is refused."""
    assert vault_reference("secret://bluesky/made-up") is True
    assert vault_reference("secret://") is False
    assert vault_reference("s3cret") is False
    assert vault_reference("") is False


demo_vault()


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

    networks = (Declaration("bluesky.network", B("Bluesky", "bluesky شبكة")),)
    floors = (
        Declaration(
            "bluesky.floor.no_spam",
            B("No spam", "لا إزعاج"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "bluesky.network"
    assert floors[0].id.startswith("bluesky.")


demo_kinds()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazmax.kernel.errors import NotWired, not_wired

    try:
        not_wired("bluesky.network")
    except NotWired as exc:
        assert exc.option_id == "bluesky.network"
    else:
        raise AssertionError("a stub must raise NotWired")


demo_stub()
