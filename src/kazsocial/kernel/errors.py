"""Every error KazSocial raises on purpose.

A person or an API caller is shown ``safe_message`` and ``code`` only, never
an exception's own text (docs/03-lessons.md, lesson 7).
"""

from __future__ import annotations

from datetime import datetime

from typing import NoReturn


class KazSocialError(Exception):
    """The base of every deliberate KazSocial error."""

    #: A stable machine code, for APIs, logs and the catalogue of answers.
    code: str = "kazsocial_error"

    def __init__(self, safe_message: str) -> None:
        super().__init__(safe_message)
        self.safe_message = safe_message


class NotWired(KazSocialError):
    """The option is declared and has its place in the code, but is not wired yet."""

    code = "not_wired"

    def __init__(self, option_id: str) -> None:
        super().__init__(f"The option '{option_id}' is declared but not wired yet.")
        self.option_id = option_id


def not_wired(option_id: str) -> NoReturn:
    """Raise :class:`NotWired` for *option_id*: the body of every stub."""
    raise NotWired(option_id)


class RefusedBeforeEffect(KazSocialError):
    """Refused before anything was done, so it is safe to correct and try again.

    ``not_before`` says the same request may be accepted from that time, as
    a rate limit does. A send keeps its reply until then and asks every gate
    again, within ``kernel.effects.MAX_DEFER_S``. Give it only when nothing
    left.
    """

    code = "refused_before_effect"

    def __init__(
        self, safe_message: str, *, reason: str, not_before: datetime | None = None,
    ) -> None:
        super().__init__(safe_message)
        self.reason = reason
        self.not_before = not_before


class CredentialsRefused(RefusedBeforeEffect):
    """The platform refused the account's credentials, so nothing was done.

    An adapter raises this from any call, and only when the platform itself
    answered that the sign-in is no longer good (a revoked or expired token).
    A network fault, a timeout or a permission missing for one action is not
    this. The account is then marked as needing a new sign-in.
    """

    code = "credentials_refused"

    def __init__(self, safe_message: str) -> None:
        super().__init__(safe_message, reason="credentials_refused")


class ConsentWithdrawn(CredentialsRefused):
    """The account's owner withdrew consent, and the platform itself said so.

    Everything a refused sign-in does, and more: the account is disconnected,
    and what its people wrote and who they are is erased. Never raise it for a
    token that expired or a sign-in the platform did not call withdrawn.
    """

    code = "consent_withdrawn"


class NotRecorded(KazSocialError):
    """What a platform said could not be kept, so the send is not finished.

    Its journal row stays as started: the lease ends and reconciliation asks the
    platform again. To a caller it is a step that could not tell.
    """

    code = "not_recorded"
    reason = "could_not_tell"


class UnknownOutcome(KazSocialError):
    """An outward action may or may not have happened.

    It is never retried blindly: it is checked at the other side, or shown to
    a person (docs/03-lessons.md, lesson 3).
    """

    code = "unknown_outcome"

    def __init__(self, safe_message: str, *, effect_id: str = "") -> None:
        super().__init__(safe_message)
        self.effect_id = effect_id


class NotPermitted(KazSocialError):
    """The actor does not hold the permission the action needs."""

    code = "not_permitted"

    def __init__(self, permission: str) -> None:
        super().__init__("You do not have permission to do this.")
        self.permission = permission


class ContentGone(RefusedBeforeEffect):
    """The platform says the message being answered no longer exists.

    A send raises it only for that definite answer: never for a timeout or an
    unclear reply, and never for a person who merely blocked the account.
    Nothing was sent, and the message's stored words are cleared as a reported
    deletion clears them.
    """

    def __init__(self, safe_message: str) -> None:
        super().__init__(safe_message, reason="content_gone")


class PolicyRefused(KazSocialError):
    """A policy of the organisation refused the action."""

    code = "policy_refused"

    def __init__(self, safe_message: str, *, policy_id: str) -> None:
        super().__init__(safe_message)
        self.policy_id = policy_id


class QuotaExceeded(KazSocialError):
    """A quota (X API plan, model budget, plan limit) is used up."""

    code = "quota_exceeded"

    def __init__(self, safe_message: str, *, quota: str) -> None:
        super().__init__(safe_message)
        self.quota = quota


class KillSwitchEngaged(KazSocialError):
    """The stop-all switch is on for this scope, so nothing is posted or sent."""

    code = "kill_switch_engaged"

    def __init__(self, scope: str) -> None:
        super().__init__("Posting is stopped for this account by the stop-all switch.")
        self.scope = scope


class NoTenant(KazSocialError):
    """Work with no tenant reads nothing and writes nothing."""

    code = "no_tenant"

    def __init__(self) -> None:
        super().__init__("No organisation is bound to this work, so it was refused.")


class ConfigError(KazSocialError):
    """The configuration is missing or invalid."""

    code = "config_error"

    def __init__(self, safe_message: str, problems: tuple[object, ...] = ()) -> None:
        super().__init__(safe_message)
        self.problems = problems

class DeliveryNotStarted(ConfigError):
    """The request was not sent: the transport failed before any byte left.

    Only this error, or :class:`RefusedBeforeEffect`, lets a send be recorded
    as a refusal. A connection that was never opened is proven; anything else
    is not.
    """

    code = "delivery_not_started"

    def __init__(self, safe_message: str, *, reason: str = "") -> None:
        super().__init__(safe_message)
        self.reason = reason


class DeliveryUnknown(ConfigError):
    """The request was sent and its answer was not read: it may have happened.

    A timeout, a dropped connection, an oversized or unreadable response. It
    is never a refusal, and it keeps the answer slot until it is reconciled.
    """

    code = "delivery_unknown"
