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


if __name__ == "guide_example":
    demo_secret()


def demo_resolve() -> None:
    """Resolve a vault reference. The store method is resolve, not reveal."""
    from kazmax.modules.security.ports import SecretRef, SecretValue, parse_secret_uri

    ref = parse_secret_uri("secret://00000000-0000-7000-8000-0000000000aa")
    assert isinstance(ref, SecretRef)
    assert ref.uri() == "secret://00000000-0000-7000-8000-0000000000aa"
    value = SecretValue("s3cret")
    assert value.reveal() == "s3cret"
    assert "s3cret" not in repr(value)


if __name__ == "guide_example":
    demo_resolve()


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


if __name__ == "guide_example":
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


if __name__ == "guide_example":
    demo_stub()


def outward_action(permit: object, ctx: object, action: str, network: str, account: str) -> str:
    """The module's action. KazmaX issued the permit and journals the call.

    This function does not construct a Permit. It uses Permit.allows for the
    tenant, the action, the network, the account and the expiry. Return
    ``refused`` when the permit does not cover this call. An unknown outcome
    is not retried here. ``NetworkPort.reconcile`` raises NotWired until wired.
    """
    from datetime import datetime, timezone

    from kazmax.kernel.permit import Permit

    tenant = getattr(ctx, "tenant_id", None)
    if not isinstance(permit, Permit) or tenant is None:
        return "refused"
    if permit.allows(tenant, action, network, account, datetime.now(timezone.utc)):
        return "action"
    return "refused"


def demo_journal() -> None:
    """No permit refuses. A permit that does not match refuses.

    A covering permit acts, and the runtime issues it: this block does not
    construct one.
    """
    from uuid import uuid4

    from kazmax.kernel.ids import TenantId

    tenant = TenantId(uuid4())

    class Ctx:
        tenant_id = tenant

    assert outward_action(None, Ctx(), "place.publish", "place.network", "account") == "refused"
    assert outward_action(object(), Ctx(), "place.publish", "place.network", "account") == "refused"


if __name__ == "guide_example":
    demo_journal()


def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazmax.kernel.i18n import Bilingual as B
    from kazmax.kernel.registry import Declaration

    like = Declaration("place.like", B("Like", "إعجاب"))
    assert like.id != "place.publish"
    assert "." in like.id


if __name__ == "guide_example":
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


if __name__ == "guide_example":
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


if __name__ == "guide_example":
    demo_capabilities()


def demo_results() -> None:
    """fetch_new returns FetchResult. An action returns EffectResult."""
    from uuid import uuid4

    from kazmax.kernel.effects import EffectResult, Outcome
    from kazmax.modules.conversations.ports import FetchResult

    page = FetchResult(interactions=())
    assert page.cursor is None
    refused = EffectResult(outcome=Outcome.REFUSED, effect_id=uuid4())
    assert refused.external_id is None
    unknown = EffectResult(outcome=Outcome.UNKNOWN, effect_id=uuid4(), detail="timed out")
    assert unknown.outcome is Outcome.UNKNOWN


if __name__ == "guide_example":
    demo_results()


def demo_response() -> None:
    """HttpClientPort.request returns OutboundResponse."""
    from kazmax.modules.security.ports import OutboundResponse

    response = OutboundResponse(
        status=200, headers={"x-ratelimit-remaining": "9"}, body=b"{}",
    )
    assert response.status == 200
    assert response.headers["x-ratelimit-remaining"] == "9"
    assert response.body == b"{}"


if __name__ == "guide_example":
    demo_response()


def demo_reason() -> None:
    """FloorVerdict.reason is a Bilingual or None."""
    from kazmax.kernel.i18n import Bilingual
    from kazmax.modules.conversations.ports import FloorVerdict

    silent = FloorVerdict("place.floor.one_rule", True)
    assert silent.reason is None
    refused = FloorVerdict(
        "place.floor.one_rule", False, Bilingual("Not allowed.", "غير مسموح."),
    )
    assert refused.reason is not None
    assert refused.reason.ar == "غير مسموح."


if __name__ == "guide_example":
    demo_reason()


def demo_setting_limit() -> None:
    """Read the organisation's limit through the port, and refuse past it.

    ``build_runtime`` puts the reader in ``config["settings"]``. This block
    builds one over a stand-in database that stored 20 for one organisation.
    """
    import asyncio
    from types import SimpleNamespace
    from uuid import uuid4

    from kazmax.kernel.context import Actor, ActorKind, Context
    from kazmax.kernel.errors import RefusedBeforeEffect
    from kazmax.kernel.i18n import Bilingual
    from kazmax.kernel.ids import TenantId
    from kazmax.kernel.registry import Registered, Registries, RegistryKind
    from kazmax.modules.profiles.adapters.settings import OrganisationSettings

    def organisation() -> Context:
        return Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="limit",
        )

    stricter, other = organisation(), organisation()

    class Stored:
        """The runtime passes the real database instead."""

        async def transaction(self, ctx, work):
            class Session:
                async def fetch_value(self, sql, args):
                    del sql
                    return "20" if args[0] == stricter.tenant_id else None

            return await work(Session())

    declared = SimpleNamespace(
        title=Bilingual("Longest reply", "أطول رد"), minimum=1, maximum=500, default=500,
    )
    registries = Registries((
        Registered(RegistryKind.SETTINGS, "place.reply.max_chars", "place.network", declared),
    ))
    settings = OrganisationSettings(
        {"database": Stored(), "module_id": "place.network"}, registries=registries,
    )

    async def reply(ctx, text: str) -> str:
        limit = await settings.value(ctx, "place.reply.max_chars")
        if len(text) > limit:
            raise RefusedBeforeEffect("Too long. أطول من الحد.", reason="reply_too_long")
        return "send it"

    assert asyncio.run(settings.value(stricter, "place.reply.max_chars")) == 20
    assert asyncio.run(reply(other, "x" * 21)) == "send it"  # nothing stored: 500
    try:
        asyncio.run(reply(stricter, "x" * 21))
    except RefusedBeforeEffect as exc:
        assert exc.reason == "reply_too_long"
    else:
        raise AssertionError("past the organisation's limit")


if __name__ == "guide_example":
    demo_setting_limit()
