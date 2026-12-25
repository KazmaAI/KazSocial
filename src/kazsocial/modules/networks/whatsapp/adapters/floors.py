"""One verdict for every floor, from the facts storage gives and two settings. Pure.

A rule about the words of a reply cannot be judged from anything stored, so a
person judges it: ``needs_person``. A rule about the organisation is its own
stored statement. Anything missing refuses.
"""

from __future__ import annotations

from kazsocial.modules.conversations.ports import FloorVerdict, ProposedAction

from ..kinds import FLOORS, INTERACTION_KINDS

_ANSWERABLE = frozenset(item.id for item in INTERACTION_KINDS)
#: About what the reply says.
_WORDS = frozenset({
    "whatsapp.floor.no_general_assistant", "whatsapp.floor.no_impersonation",
    "whatsapp.floor.no_sensitive_identifiers", "whatsapp.floor.no_health",
    "whatsapp.floor.no_forward_chat",
})


def verdicts(proposed: object, contact: object, acknowledged: object) -> tuple[FloorVerdict, ...]:
    """The verdict of each floor on *proposed*."""
    answered = (
        isinstance(proposed, ProposedAction)
        and proposed.interaction_id is not None and proposed.person_id is not None
        and getattr(proposed, "answered_kind", "") in _ANSWERABLE
    )
    # Inside the window, answering the person is the service case. Outside it, a
    # send is proactive, and no opt-in for it is stored anywhere.
    in_window = answered and getattr(proposed, "reply_window_open", None) is True
    stated = acknowledged == "yes"
    allowed = {
        "whatsapp.floor.opt_in": in_window,
        "whatsapp.floor.customer_window": in_window,
        "whatsapp.floor.template_approved": in_window,
        "whatsapp.floor.opt_out": answered and getattr(proposed, "person_blocked", None) is False,
        "whatsapp.floor.human_escalation": isinstance(contact, str) and bool(contact.strip()),
        "whatsapp.floor.data_for_messaging": answered,
        "whatsapp.floor.prohibited_use": stated,
        "whatsapp.floor.government_use": stated,
    }
    found = []
    for floor in FLOORS:
        yes = bool(allowed.get(floor.id, False))
        found.append(FloorVerdict(
            floor.id, yes,
            None if yes else floor.title,
            needs_person=floor.id in _WORDS and stated and in_window,
        ))
    return tuple(found)
