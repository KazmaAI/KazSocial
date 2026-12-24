"""Checks that run with no network and no database.

The developer guide quotes the secret block. It is the same check a network uses.
Slack's own rules that can be decided without a call live here too. A platform
method still raises ``NotWired``.
"""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.modules.security.ports import (
    SignatureEncoding,
    SignatureScheme,
    verify_signed_request,
)

SIGNATURE_HEADER = "X-Slack-Signature"
TIMESTAMP_HEADER = "X-Slack-Request-Timestamp"
_FIVE_MINUTES = 300
_VAULT_PREFIX = "secret://"

#: Slack signs ``v0:{timestamp}:{body}`` with HMAC-SHA256, hex, in a ``v0=``
#: header, and sends the timestamp in its own header (verifying-requests page).
SLACK_SCHEME = SignatureScheme(
    signature_header=SIGNATURE_HEADER,
    timestamp_header=TIMESTAMP_HEADER,
    message_id_header=None,
    signed="v0:{timestamp}:{body}",
    signature_encoding=SignatureEncoding.HEX,
    signature_prefix="v0=",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)


def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def header_text(headers: Mapping[str, str], name: str) -> str | None:
    """The header value. Letter case of the name is ignored.

    ``None`` means the header is absent. An empty string means it is present
    and blank. Slack says the letter case of a header name is not significant.
    """
    target = name.casefold()
    for key, value in headers.items():
        if str(key).casefold() == target:
            return value if isinstance(value, str) else ""
    return None


def version_shown(shown: str, offered: str) -> bool:
    """True only when both versions are present and they are the same text.

    An approval is bound to the draft version on the card. A blank version
    is not a version. A different version is refused. This function does not
    record a decision.
    """
    if not isinstance(shown, str) or not isinstance(offered, str):
        return False
    if not shown.strip() or not offered.strip():
        return False
    return shown == offered


def slack_signature(secret: str, timestamp: str, body: bytes) -> str:
    """Slack's v0 signature: HMAC-SHA256 of ``v0:{timestamp}:{body}``.

    The verifying-requests page shows this string, read 2026-12-17.
    """
    import hashlib
    import hmac

    base = b"v0:" + str(timestamp).encode() + b":" + body
    digest = hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()
    return "v0=" + digest


def slack_signature_ok(headers: Mapping[str, str], body: bytes, secret: str, now: int) -> bool:
    """True only for a current signature, through the security module's helper.

    An empty secret, a missing, repeated or blank header, a bad signature and
    a timestamp outside five minutes are false. The helper compares in
    constant time and stores nothing: a second presentation of the same bytes
    also verifies, and the desk that decides the card refuses the replay.
    """
    return verify_signed_request(
        SLACK_SCHEME, secret, headers, body, now=now, tolerance_s=_FIVE_MINUTES,
    )


def timestamp_within_window(timestamp: str, now: int) -> bool:
    """True when ``timestamp`` is within five minutes of ``now``.

    The verifying-requests page shows this bound as the recipe, read
    2026-12-17. A value that is not an integer is refused.
    """
    if isinstance(timestamp, bool) or isinstance(now, bool):
        return False
    try:
        seen = int(timestamp)
        current = int(now)
    except (TypeError, ValueError):
        return False
    return abs(current - seen) <= _FIVE_MINUTES


def another_post_allowed(already_sent: int) -> bool:
    """True when this second does not already contain a post.

    ``chat.postMessage`` generally allows one message per second per channel
    (read 2026-12-17). The same page allows short bursts and names a workspace
    ceiling only as several hundred per minute. Neither burst figure is a
    number, so this stricter reading allows no second post in the same second.
    """
    if isinstance(already_sent, bool) or not isinstance(already_sent, int):
        return False
    return already_sent < 1


def message_max_chars() -> int:
    """The declared maximum. A profile cannot raise it."""
    from kazsocial_slack_channel.settings import SETTINGS

    for setting in SETTINGS:
        if setting.id == "slack.message.max_chars" and setting.maximum is not None:
            return setting.maximum
    raise RuntimeError("slack.message.max_chars has no maximum")


def text_within_limit(text: str) -> bool:
    """True when ``text`` is at or under the declared character maximum."""
    return isinstance(text, str) and len(text) <= message_max_chars()


def is_vault_reference(value: str) -> bool:
    """True when ``value`` is a ``secret://`` reference and not the secret."""
    if not isinstance(value, str) or not value.startswith(_VAULT_PREFIX):
        return False
    rest = value[len(_VAULT_PREFIX):]
    if not rest or any(character.isspace() for character in value):
        return False
    return "://" not in rest


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, SIGNATURE_HEADER) is True
    assert header_absent({SIGNATURE_HEADER: ""}, SIGNATURE_HEADER) is False
    assert header_text({}, SIGNATURE_HEADER) is None
    assert header_text({"x-slack-signature": ""}, SIGNATURE_HEADER) == ""


if __name__ == "__main__":
    demo_secret()


def demo_rules() -> None:
    """Version, replay, rate, length and the vault reference."""
    assert version_shown("v1", "v1") is True
    assert version_shown("v1", "v2") is False
    assert version_shown("  ", "v1") is False
    assert timestamp_within_window("1000", 1000) is True
    assert timestamp_within_window("1000", 1301) is False
    assert another_post_allowed(0) is True
    assert another_post_allowed(1) is False
    assert text_within_limit("a") is True
    assert text_within_limit("a" * (message_max_chars() + 1)) is False
    assert is_vault_reference("secret://slack/signing") is True
    assert is_vault_reference("secret://") is False
    assert is_vault_reference("not-a-real-secret") is False


if __name__ == "__main__":
    demo_rules()


def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("slack.channel")
    except NotWired as exc:
        assert exc.option_id == "slack.channel"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "__main__":
    demo_stub()
