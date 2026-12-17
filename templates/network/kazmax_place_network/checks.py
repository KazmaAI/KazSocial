"""Checks that run with no network and no database.

The developer guide quotes the blocks below. Each block runs on its own.
"""

from __future__ import annotations


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, "x-place-secret") is True
    assert header_absent({"x-place-secret": ""}, "x-place-secret") is False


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


def outward_action(permit: object) -> str:
    """The module's action. KazmaX issued the permit and journals the call.

    This function does not construct a Permit. Return ``refused`` when there
    is no permit. An unknown outcome is not retried here.
    ``NetworkPort.reconcile`` reports done or refused.
    """
    if permit is None:
        return "refused"
    return "action"


def demo_journal() -> None:
    """No permit refuses. A given permit is the action, and it is not built here."""
    assert outward_action(None) == "refused"
    assert outward_action(object()) == "action"


demo_journal()


def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazmax.kernel.i18n import Bilingual as B
    from kazmax.kernel.registry import Declaration

    like = Declaration("place.like", B("Like", "إعجاب"))
    assert like.id != "place.publish"
    assert "." in like.id


demo_like()


def demo_verdict() -> None:
    """A floor answers with FloorVerdict. A proposal names the action."""
    from kazmax.modules.conversations.ports import FloorVerdict, ProposedAction

    verdict = FloorVerdict("place.floor.one_rule", False)
    assert verdict.floor_id == "place.floor.one_rule"
    assert verdict.allowed is False
    assert verdict.reason is None
    proposed = ProposedAction("place.publish", "account")
    assert proposed.action == "place.publish"
    assert proposed.text == ""


demo_verdict()


def demo_capabilities() -> None:
    """reply_window false means this network has no reply window."""
    from kazmax.modules.conversations.ports import NetworkCapabilities, NetworkId

    caps = NetworkCapabilities(
        network=NetworkId("place.network"),
        public_posts=True,
        public_replies=True,
        private_messages=True,
        deletes=True,
        reply_window=False,
    )
    assert caps.reply_window is False
    assert caps.public_posts is True


demo_capabilities()
