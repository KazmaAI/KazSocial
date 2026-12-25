"""The one dispatcher for an outward network action.

The action's method and argument role come from the network module's
``ACTION_METHODS``. This file does not name a platform. The call is
``governor.decide``, ``governor.permit``, the effect journal, this function,
then the publication row. An unknown outcome stays unknown here. Settling it
is ``EffectService.record_reconciliation``, which maps the network's
``EffectResult`` onto the journal's ``Reconciliation``.
"""

from __future__ import annotations

import logging

from kazsocial.kernel import callguard
from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import DeliveryNotStarted, DeliveryUnknown, RefusedBeforeEffect

logger = logging.getLogger(__name__)

#: What a call is recorded as when its adapter reports something the guard saw
#: to be untrue.
_UNSURE = (
    "The call may have sent something, so its outcome is unknown. "
    "ربما أرسل النداء شيئا، فنتيجته غير معروفة."
)
_NOT_SENT = "The send was stopped before anything left. أوقف الإرسال قبل خروج شيء."


async def network_target(role: str, ctx, interaction, audience, conversations) -> tuple:
    """What the role passes besides the account. It reads, and sends nothing.

    The send path reads it before the effect journal is claimed, so a read that
    fails leaves nothing behind. A role nothing calls, or a private send with no
    thread id, is refused.
    """
    if role in ("in_reply_to", "external"):
        return (interaction.external_id,)
    if role == "person":
        person = await conversations.get_person(ctx, audience)
        return (person.external_user_id,)
    if role == "conversation":
        return (await _conversation_external(conversations, ctx, interaction),)
    if role == "new":
        return ()
    raise RefusedBeforeEffect(
        "The action role is not one this runtime calls. دور الإجراء غير معروف.",
        reason="runtime.dispatch",
    )


async def perform_network(
    adapter, method: str, role: str, ctx, permit, interaction, audience, content, conversations,
    *, target: tuple | None = None, still_allowed,
):
    """Call the adapter method the network declared for this action.

    This is the one place a permit goes to an adapter, so the call runs under
    ``kernel.callguard``. What the guard saw overrides what the adapter
    reports: a refused request is never recorded as sent, and a write with no
    answer is never recorded as "nothing was done". ``still_allowed`` is the
    question asked before a delivery write leaves (``callguard.during``).
    """
    fn = getattr(adapter, method, None)
    if fn is None:
        raise RefusedBeforeEffect(
            "The adapter has no such method. المحول بلا هذه الدالة.",
            reason="runtime.dispatch",
        )
    if target is None:
        target = await network_target(role, ctx, interaction, audience, conversations)
    account_id = interaction.account_id
    said = () if role == "external" else (content,)
    with callguard.during(permit, still_allowed) as guard:
        try:
            result = await fn(ctx, permit, account_id, *target, *said)
        except (RefusedBeforeEffect, DeliveryNotStarted) as exc:
            # Either claim lets the send be tried again.
            if (guard.broke and guard.wrote) or not guard.refusal_stands:
                raise DeliveryUnknown(_UNSURE) from exc
            raise
    if guard.broke:
        if guard.wrote:
            raise DeliveryUnknown(_UNSURE)
        raise RefusedBeforeEffect(_NOT_SENT, reason="could_not_tell")
    if getattr(result, "outcome", None) == Outcome.REFUSED and not guard.refusal_stands:
        raise DeliveryUnknown(_UNSURE)
    if getattr(result, "outcome", None) == Outcome.DONE and not guard.saw_write:
        # Sent from a queue or worker of the module's own, or with another
        # client: the guard cannot see it. Only said, since a client may do so.
        logger.warning(
            "%s on %s reported done, and no write passed the core's HTTP client",
            permit.action, permit.network)
    return result


async def _conversation_external(conversations, ctx, interaction) -> str:
    """The private thread's id. It is not the person's id."""
    if interaction.conversation_id is None:
        raise RefusedBeforeEffect(
            "The private conversation has no id. المحادثة الخاصة بلا معرّف.",
            reason="runtime.dispatch",
        )
    thread = await conversations.get_conversation(ctx, interaction.conversation_id)
    if not thread.external_id:
        raise RefusedBeforeEffect(
            "The private conversation has no id. المحادثة الخاصة بلا معرّف.",
            reason="runtime.dispatch",
        )
    return thread.external_id
