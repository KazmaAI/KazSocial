"""Checks that run with no network and no database.

The developer guide quotes the blocks below. Each block runs on its own.
"""

from __future__ import annotations

from collections.abc import Mapping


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
    assert header_absent({}, "authorization") is True
    assert header_absent({"authorization": ""}, "authorization") is False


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

    networks = (Declaration("mastodon.network", B("Mastodon", "ماستودون")),)
    floors = (
        Declaration(
            "mastodon.floor.engaged_first",
            B("Reply only after a mention", "الرد بعد الإشارة فقط"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "mastodon.network"
    assert floors[0].id.startswith("mastodon.")


if __name__ == "guide_example":
    demo_kinds()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazmax.kernel.errors import NotWired, not_wired

    try:
        not_wired("mastodon.network")
    except NotWired as exc:
        assert exc.option_id == "mastodon.network"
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
    """No permit refuses. A permit that does not match refuses. A covering one acts."""
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from kazmax.kernel.ids import TenantId
    from kazmax.kernel.permit import Permit

    tenant = TenantId(uuid4())
    now = datetime.now(timezone.utc)
    permit = Permit(
        id=uuid4(), tenant_id=tenant, action="mastodon.publish", network="mastodon.network",
        account="account", decision_id=uuid4(), issued_at=now, expires_at=now + timedelta(seconds=30),
    )

    class Ctx:
        tenant_id = tenant

    assert outward_action(None, Ctx(), "mastodon.publish", "mastodon.network", "account") == "refused"
    assert outward_action(object(), Ctx(), "mastodon.publish", "mastodon.network", "account") == "refused"
    assert outward_action(permit, Ctx(), "mastodon.publish", "mastodon.network", "other") == "refused"
    assert outward_action(permit, Ctx(), "mastodon.publish", "mastodon.network", "account") == "action"


if __name__ == "guide_example":
    demo_journal()


def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazmax.kernel.i18n import Bilingual as B
    from kazmax.kernel.registry import Declaration

    like = Declaration("mastodon.like", B("Like", "إعجاب"))
    assert like.id != "mastodon.publish"
    assert "." in like.id


if __name__ == "guide_example":
    demo_like()


def demo_verdict() -> None:
    """A floor answers with FloorVerdict. A proposal names the action."""
    from kazmax.modules.conversations.ports import FloorVerdict, ProposedAction

    verdict = FloorVerdict("mastodon.floor.engaged_first", False)
    assert verdict.floor_id == "mastodon.floor.engaged_first"
    assert verdict.allowed is False
    assert verdict.reason is None
    proposed = ProposedAction("mastodon.publish", "account")
    assert proposed.action == "mastodon.publish"
    assert proposed.text == ""


if __name__ == "guide_example":
    demo_verdict()


def demo_capabilities() -> None:
    """reply_window None means not stated; only False means there is no window."""
    from kazmax.modules.conversations.ports import NetworkCapabilities, NetworkId

    caps = NetworkCapabilities(
        network=NetworkId("mastodon.network"),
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


_SENDS = frozenset({
    "mastodon.reply", "mastodon.send_private", "mastodon.publish",
})


def stored_setting(ctx: object, key: str) -> str:
    """Text stored for one setting. A missing read is empty.

    The guide says a floor refuses when the stored value is empty, and that
    a missing read is the same refusal. It does not name the attribute.
    This reads ``ctx.settings``, a mapping of id to text.
    """
    settings = getattr(ctx, "settings", None)
    if not isinstance(settings, Mapping):
        return ""
    value = settings.get(key, "")
    if not isinstance(value, str):
        return ""
    return value


def floor_rows(ctx: object, proposed: object) -> tuple[tuple[str, bool, object], ...]:
    """One verdict row per floor. A missing proposal refuses every floor."""
    from kazmax.kernel.i18n import Bilingual as B

    from kazmax_mastodon_network.kinds import FLOORS

    if proposed is None:
        reason = B("A missing answer refuses.", "الإجابة الناقصة ترفض.")
        return tuple((item.id, False, reason) for item in FLOORS)
    action = str(getattr(proposed, "action", "") or "")
    interaction = str(getattr(proposed, "interaction_id", "") or "")
    text = str(getattr(proposed, "text", "") or "")
    bot = stored_setting(ctx, "mastodon.account.bot")
    rules = stored_setting(ctx, "mastodon.server.rules_ack")
    rows: list[tuple[str, bool, object]] = []
    for item in FLOORS:
        allowed, reason = _one(item.id, action, interaction, text, bot, rules)
        rows.append((item.id, allowed, reason))
    return tuple(rows)


def floors_allow(ctx: object, proposed: object) -> bool:
    """True only when every floor allows the proposal."""
    return all(allowed for _floor_id, allowed, _reason in floor_rows(ctx, proposed))


def _one(
    floor_id: str, action: str, interaction: str, text: str, bot: str, rules: str,
) -> tuple[bool, object]:
    from kazmax.kernel.i18n import Bilingual as B

    if floor_id == "mastodon.floor.engaged_first":
        if action not in _SENDS:
            return True, None
        if action != "mastodon.publish" and interaction.strip():
            return True, None
        return False, B("Reply only after a mention.", "الرد بعد الإشارة فقط.")
    if floor_id == "mastodon.floor.no_uninvited_mention":
        if "@" in text or "\uff20" in text:
            return False, B("The text mentions someone.", "النص يشير إلى شخص.")
        return True, None
    if floor_id == "mastodon.floor.bot_flag":
        if bot == "true":
            return True, None
        return False, B("The bot flag is not recorded.", "وسم الحساب الآلي غير مسجل.")
    if floor_id == "mastodon.floor.server_rules":
        if rules.strip():
            return True, None
        return False, B("This server's rules are not recorded.", "قواعد هذا الخادم غير مسجلة.")
    return False, B("Unknown floor.", "قاعدة غير معروفة.")
