"""Checks that run with no network and no database.

Floor verdicts are decided here. Nothing in this file opens a socket.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from kazsocial_bluesky_network.kinds import FLOORS
from kazsocial_bluesky_network.settings import SETTINGS

_HOUR = 5000
_DAY = 35000
_REQUESTS = 3000
_SESSIONS_5 = 30
_SESSIONS_DAY = 300
_IMAGE_BYTES = 1_000_000
_IMAGES = 4
_GATE_RULES = 5
_BLOB_BYTES = 52_428_800

_AUTOMATED = frozenset({
    "bluesky.reply",
    "bluesky.quote",
    "bluesky.repost",
    "bluesky.like",
    "bluesky.follow",
    "bluesky.block",
    "bluesky.mute",
    "bluesky.send_private",
})
_CONTENT = frozenset({
    "bluesky.publish",
    "bluesky.reply",
    "bluesky.quote",
    "bluesky.send_private",
})
_CREATE = _AUTOMATED | {"bluesky.publish"}


@dataclass(frozen=True, slots=True)
class FloorVerdict:
    """One floor's answer. ``allowed`` false refuses. An exception is not a pass."""

    id: str
    allowed: bool
    notes: str = ""


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def outward_action(permit: object) -> str:
    """The module's action. KazSocial issued the permit and journals the call.

    This function does not construct a Permit. Return ``refused`` when there
    is no permit. An unknown outcome is not retried here.
    ``NetworkPort.reconcile`` reports done or refused.
    """
    if permit is None:
        return "refused"
    return "action"


def _field(proposed: object, name: str, default: object) -> object:
    if proposed is None:
        return default
    if isinstance(proposed, Mapping):
        return proposed.get(name, default)
    return getattr(proposed, name, default)


def _action(proposed: object) -> str:
    action = _field(proposed, "action", "")
    if not isinstance(action, str) or not action:
        kind = _field(proposed, "kind", "")
        action = kind if isinstance(kind, str) else ""
    return action


def _flag(proposed: object, name: str) -> bool:
    return bool(_field(proposed, name, False))


def _number(proposed: object, name: str, default: int) -> int:
    value = _field(proposed, name, None)
    if value is None:
        return default
    return int(value)


def _points(action: str, proposed: object) -> int:
    given = _field(proposed, "write_points", None)
    if given is not None:
        return int(given)
    if action == "bluesky.delete":
        return 1
    if action in _CREATE:
        return 3
    return 0


def standing_floors() -> tuple[FloorVerdict, ...]:
    """Each declared floor is in force. A profile cannot turn one off."""
    return tuple(
        FloorVerdict(item.id, True, "The floor is in force.")
        for item in FLOORS
    )


def runtime_proposal(proposed: object) -> dict[str, object]:
    """Flags the floors read, taken from one port proposal.

    ``conversations.reply`` is this network's public reply. A person started
    it when the proposal names the interaction. A refusal word in the text
    withdraws the proof that word names. Anything else stays the floor's
    own default.
    """
    action = getattr(proposed, "action", "")
    if not isinstance(action, str):
        action = ""
    if action == "conversations.reply":
        action = "bluesky.reply"
    elif action == "conversations.send_private":
        action = "bluesky.send_private"
    text = getattr(proposed, "text", "")
    folded = text.casefold() if isinstance(text, str) else ""
    person = getattr(proposed, "interaction_id", None) is not None
    bulk = "bulk" in folded
    prohibited = "prohibited" in folded
    infringing = "infringing" in folded
    return {
        "action": action,
        "person_initiated": person and not bulk,
        "bulk": bulk,
        "guidelines_ok": person and not prohibited,
        "prohibited": prohibited,
        "copyright_ok": person and not infringing,
        "infringing": infringing,
        "report_path": person,
        "impersonation": "impersonat" in folded,
        "stores_password": "password" in folded,
        "trains_on_content": "train on" in folded,
        "promised_private": "private-promise" in folded,
        "adult": "adult-content" in folded,
        "labeled": "labeled" in folded,
        "commercial": "sponsored" in folded,
        "disclosed": "disclosed" in folded,
        "deletion_requested": "delete-me" in folded,
        "bypasses_limits": "bypass" in folded,
        "product_brand": "Bluesky-Bot" if "bluesky-" in folded else "",
    }


def proposal_verdicts(proposed: object) -> tuple[FloorVerdict, ...]:
    """One verdict per floor. Missing proof refuses the floors that need it."""
    action = _action(proposed)
    known = bool(action)
    content = action in _CONTENT
    points = _points(action, proposed)
    requests = _number(proposed, "requests_per_5_min", 1 if known else 0)
    sessions = _number(proposed, "session_creates", 0)
    image_bytes = _number(proposed, "image_bytes", 0)
    image_count = _number(proposed, "image_count", 0)
    blob_bytes = _number(proposed, "blob_bytes", 0)
    gate_rules = _number(proposed, "thread_gate_rules", 0)
    brand = _field(proposed, "product_brand", "")
    brand_text = brand if isinstance(brand, str) else ""
    age = _field(proposed, "age", None)
    local_minimum = _field(proposed, "local_minimum_age", None)

    def spam() -> bool:
        if not known:
            return False
        if _flag(proposed, "bulk"):
            return False
        if action in _AUTOMATED and not _flag(proposed, "person_initiated"):
            return False
        mentions = _number(proposed, "mentions", 0)
        if action == "bluesky.publish" and mentions and not _flag(proposed, "person_initiated"):
            return False
        return True

    def safety() -> bool:
        if _flag(proposed, "prohibited") or _flag(proposed, "evades_ban"):
            return False
        if content and not _flag(proposed, "guidelines_ok"):
            return False
        if not known:
            return False
        return True

    def infringement() -> bool:
        if _flag(proposed, "infringing"):
            return False
        if content and not _flag(proposed, "copyright_ok"):
            return False
        if not known:
            return False
        return True

    def consent() -> bool:
        private = action == "bluesky.send_private" or _flag(proposed, "private_text")
        if not known:
            return False
        if private and not _flag(proposed, "consent"):
            return False
        if _flag(proposed, "opted_out") and action == "bluesky.send_private":
            return False
        return True

    def public_posts() -> bool:
        if not known:
            return False
        if _flag(proposed, "promised_private"):
            return False
        return True

    def deletion() -> bool:
        if not known:
            return False
        if _flag(proposed, "deletion_requested") and action != "bluesky.delete":
            return False
        return True

    def rates() -> bool:
        if _flag(proposed, "bypasses_limits"):
            return False
        if points > _HOUR or points > _DAY:
            return False
        if requests > _REQUESTS:
            return False
        if sessions > _SESSIONS_5 or sessions > _SESSIONS_DAY:
            return False
        return True

    def sizes() -> bool:
        if image_bytes > _IMAGE_BYTES or image_count > _IMAGES:
            return False
        if blob_bytes > _BLOB_BYTES or gate_rules > _GATE_RULES:
            return False
        return True

    def password() -> bool:
        return not _flag(proposed, "stores_password")

    def adult() -> bool:
        if not known:
            return False
        if _flag(proposed, "adult") and not _flag(proposed, "labeled"):
            return False
        return True

    def commercial() -> bool:
        if not known:
            return False
        if _flag(proposed, "commercial") and not _flag(proposed, "disclosed"):
            return False
        return True

    def impersonation() -> bool:
        if not known:
            return False
        if _flag(proposed, "impersonation") and not _flag(proposed, "parody_labeled"):
            return False
        return True

    def training() -> bool:
        return not _flag(proposed, "trains_on_content")

    def age_ok() -> bool:
        if age is None:
            return known
        if int(age) < 13:
            return False
        if local_minimum is not None and int(age) < int(local_minimum):
            return False
        return True

    def abuse() -> bool:
        return not _flag(proposed, "bypasses_limits")

    def trademark() -> bool:
        if not known:
            return False
        return "Bluesky-" not in brand_text

    def reports() -> bool:
        if content and not _flag(proposed, "report_path"):
            return False
        if not known:
            return False
        return True

    answers = {
        "bluesky.floor.no_spam": spam,
        "bluesky.floor.no_impersonation": impersonation,
        "bluesky.floor.community_safety": safety,
        "bluesky.floor.no_infringement": infringement,
        "bluesky.floor.private_consent": consent,
        "bluesky.floor.posts_are_public": public_posts,
        "bluesky.floor.delete_on_request": deletion,
        "bluesky.floor.rate_limits": rates,
        "bluesky.floor.stated_maxima": sizes,
        "bluesky.floor.no_account_password": password,
        "bluesky.floor.label_adult": adult,
        "bluesky.floor.disclose_commercial": commercial,
        "bluesky.floor.no_training": training,
        "bluesky.floor.minimum_age": age_ok,
        "bluesky.floor.no_api_abuse": abuse,
        "bluesky.floor.trademark": trademark,
        "bluesky.floor.reports": reports,
    }
    missing = [item.id for item in FLOORS if item.id not in answers]
    if missing:
        raise RuntimeError("no verdict for " + ", ".join(missing))
    return tuple(FloorVerdict(item.id, answers[item.id](), item.notes) for item in FLOORS)


def limits_match_settings() -> bool:
    """The verdict ceilings are the setting maxima. Neither number is invented."""
    found = {item.id: item.maximum for item in SETTINGS}
    return (
        found["bluesky.write.points_per_hour"] == _HOUR
        and found["bluesky.write.points_per_day"] == _DAY
        and found["bluesky.api.requests_per_5_min"] == _REQUESTS
        and found["bluesky.session.per_5_min"] == _SESSIONS_5
        and found["bluesky.session.per_day"] == _SESSIONS_DAY
        and found["bluesky.image.max_bytes"] == _IMAGE_BYTES
        and found["bluesky.post.max_images"] == _IMAGES
        and found["bluesky.thread_gate.max_rules"] == _GATE_RULES
        and found["bluesky.blob.max_bytes"] == _BLOB_BYTES
    )


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret.

    The header name here is made up. Bluesky documents no inbound webhook header.
    """
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, "x-example-secret") is True
    assert header_absent({"x-example-secret": ""}, "x-example-secret") is False


if __name__ == "__main__":
    demo_secret()


def demo_kinds() -> None:
    """A network id is a dotted id under the module prefix."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    networks = (Declaration("bluesky.network", B("Bluesky", "بلوسكاي")),)
    floors = (
        Declaration(
            "bluesky.floor.no_spam",
            B("No automated or bulk interactions", "لا تفاعل آلي أو جماعي"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "bluesky.network"
    assert floors[0].id.startswith("bluesky.")


if __name__ == "__main__":
    demo_kinds()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("bluesky.network")
    except NotWired as exc:
        assert exc.option_id == "bluesky.network"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "__main__":
    demo_stub()


def demo_journal() -> None:
    """No permit refuses. A given permit is the action, and it is not built here."""
    assert outward_action(None) == "refused"
    assert outward_action(object()) == "action"


if __name__ == "__main__":
    demo_journal()


def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    like = Declaration("bluesky.like", B("Like", "إعجاب"))
    assert like.id != "bluesky.publish"
    assert "." in like.id


if __name__ == "__main__":
    demo_like()


def demo_verdicts() -> None:
    """A missing proposal refuses. One reviewed post is allowed. A bulk like is not."""
    refused = proposal_verdicts(None)
    assert any(item.allowed is False for item in refused)
    post = proposal_verdicts({
        "action": "bluesky.publish",
        "guidelines_ok": True,
        "copyright_ok": True,
        "report_path": True,
    })
    assert all(item.allowed for item in post)
    like = proposal_verdicts({
        "action": "bluesky.like",
        "bulk": True,
        "person_initiated": True,
    })
    spam = next(item for item in like if item.id == "bluesky.floor.no_spam")
    assert spam.allowed is False
    assert limits_match_settings()


if __name__ == "__main__":
    demo_verdicts()
