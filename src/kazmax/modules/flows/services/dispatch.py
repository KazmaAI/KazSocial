"""The one dispatcher for an outward network action.

The action's method and argument role come from the network module's
``ACTION_METHODS``. This file does not name a platform. The call is
``governor.decide``, ``governor.permit``, the effect journal, this function,
then the publication row. An unknown outcome stays unknown here. Settling it
is ``EffectService.record_reconciliation``, which maps the network's
``EffectResult`` onto the journal's ``Reconciliation``.
"""

from __future__ import annotations

from kazmax.kernel.errors import RefusedBeforeEffect


async def perform_network(
    adapter, method: str, role: str, ctx, permit, interaction, audience, content, conversations,
):
    """Call the adapter method the network declared for this action."""
    fn = getattr(adapter, method, None)
    if fn is None:
        raise RefusedBeforeEffect(
            "The adapter has no such method. المحول بلا هذه الدالة.",
            reason="runtime.dispatch",
        )
    account_id = interaction.account_id
    if role == "in_reply_to":
        return await fn(ctx, permit, account_id, interaction.external_id, content)
    if role == "person":
        person = await conversations.get_person(ctx, audience)
        return await fn(ctx, permit, account_id, person.external_user_id, content)
    if role == "conversation":
        external = await _conversation_external(conversations, ctx, interaction)
        return await fn(ctx, permit, account_id, external, content)
    if role == "new":
        return await fn(ctx, permit, account_id, content)
    if role == "external":
        return await fn(ctx, permit, account_id, interaction.external_id)
    raise RefusedBeforeEffect(
        "The action role is not one this runtime calls. دور الإجراء غير معروف.",
        reason="runtime.dispatch",
    )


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
