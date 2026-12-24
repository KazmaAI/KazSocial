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
    from kazsocial.modules.security.ports import SecretRef, SecretValue, parse_secret_uri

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
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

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
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.network")
    except NotWired as exc:
        assert exc.option_id == "place.network"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "guide_example":
    demo_stub()


def outward_action(permit: object, ctx: object, action: str, network: str, account: str) -> str:
    """The module's action. KazSocial issued the permit and journals the call.

    This function does not construct a Permit. It uses Permit.allows for the
    tenant, the action, the network, the account and the expiry. Return
    ``refused`` when the permit does not cover this call. An unknown outcome
    is not retried here. ``NetworkPort.reconcile`` raises NotWired until wired.
    """
    from datetime import datetime, timezone

    from kazsocial.kernel.permit import Permit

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

    from kazsocial.kernel.ids import TenantId

    tenant = TenantId(uuid4())

    class Ctx:
        tenant_id = tenant

    assert outward_action(None, Ctx(), "place.publish", "place.network", "account") == "refused"
    assert outward_action(object(), Ctx(), "place.publish", "place.network", "account") == "refused"


if __name__ == "guide_example":
    demo_journal()


def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    like = Declaration("place.like", B("Like", "إعجاب"))
    assert like.id != "place.publish"
    assert "." in like.id


if __name__ == "guide_example":
    demo_like()


def demo_verdict() -> None:
    """A floor answers with FloorVerdict. A proposal names the action."""
    from kazsocial.modules.conversations.ports import FloorVerdict, ProposedAction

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
    """reply_window None means not stated; only False means there is no window."""
    from kazsocial.modules.conversations.ports import NetworkCapabilities, NetworkId

    caps = NetworkCapabilities(
        network=NetworkId("place.network"),
        public_posts=True,
        public_replies=True,
        private_messages=True,
        deletes=True,
        reply_window=None,
    )
    assert caps.reply_window is None
    assert caps.public_posts is True


if __name__ == "guide_example":
    demo_capabilities()


def demo_results() -> None:
    """fetch_new returns FetchResult. An action returns EffectResult."""
    from uuid import uuid4

    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.modules.conversations.ports import FetchResult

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
    from kazsocial.modules.security.ports import OutboundResponse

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
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.modules.conversations.ports import FloorVerdict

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
    stands in for it: one organisation stored 20, and 500 is the default.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import RefusedBeforeEffect
    from kazsocial.kernel.ids import TenantId

    def organisation() -> Context:
        return Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="limit",
        )

    stricter, other = organisation(), organisation()

    class Stored:
        """The runtime passes the real reader instead."""

        async def value(self, ctx, setting_id):
            assert setting_id == "place.reply.max_chars"
            return 20 if ctx.tenant_id == stricter.tenant_id else 500

    settings = Stored()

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


def demo_account_value() -> None:
    """One account's own value that is not a secret, such as its server's address.

    It goes in the vault. Your table keeps the reference, keyed by the account.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

    class Vault:
        """Stands in for ``config["secrets"]``: the same two calls."""

        def __init__(self) -> None:
            self.held: dict[object, SecretValue] = {}

        async def put(self, ctx, name, value, *, purpose):
            ref = SecretRef(SecretRefId(uuid4()))
            self.held[ref.id] = value
            return ref

        async def resolve(self, ctx, ref):
            return self.held[ref.id]

    async def run() -> None:
        secrets, account_id = Vault(), uuid4()
        ref = await secrets.put(
            None, f"place-server-{account_id}",
            SecretValue("https://example.invalid"), purpose="network")
        stored = ref.uri()  # this string goes in your table
        assert stored.startswith("secret://")
        value = await secrets.resolve(None, ref)
        assert value.reveal() == "https://example.invalid"

    asyncio.run(run())


if __name__ == "guide_example":
    demo_account_value()
