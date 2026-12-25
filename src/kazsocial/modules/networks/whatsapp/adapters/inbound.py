"""A webhook body as interactions. Pure. A malformed event is dropped alone.

Shapes from developers.facebook.com/documentation/business-messaging/whatsapp/
webhooks/reference (messages/text, status, system, revoke, edit, unsupported),
calling/user-initiated-calls and webhooks/reference/user_preferences, read
25 December 2026.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from kazsocial.modules.conversations.ports import NetworkId, ReceivedInteraction, Visibility

#: A message or a call opens the customer service window for this long.
WINDOW = timedelta(hours=24)
_MEDIA = ("image", "video", "document")


def _str(value: object) -> str:
    """*value* when it is a non-empty string. Anything else drops the event."""
    if not isinstance(value, str) or not value:
        raise ValueError("not a non-empty string")
    return value


def _when(value: object) -> datetime:
    """Unix seconds, as a string or a number. A time ahead of now counts as now."""
    at = datetime.fromtimestamp(int(value), timezone.utc)  # type: ignore[call-overload]
    return min(at, datetime.now(timezone.utc))


def _words(message: dict) -> str | None:
    """What the person wrote, or None when this message has no words to read."""
    kind = message.get("type")
    if kind == "text":
        return _str(message["text"]["body"])
    if kind == "button":
        return _str(message["button"]["text"])
    if kind == "interactive":
        reply = message["interactive"]
        if reply.get("type") in ("button_reply", "list_reply"):
            return _str(reply[reply["type"]]["title"])
    if kind in _MEDIA:
        caption = message[kind].get("caption")
        return caption if isinstance(caption, str) and caption else None
    return None


def _item(phone: str, kind: str, external: str, user: str, at: datetime, **more: object):
    return ReceivedInteraction(
        network=NetworkId("whatsapp.network"), external_account_id=phone, kind=kind,
        external_id=external, external_user_id=user, occurred_at=at,
        visibility=Visibility.PRIVATE, **more,  # type: ignore[arg-type]
    )


def _names(value: dict, user: str) -> dict[str, str]:
    """The display name and username the delivery gives for *user*."""
    for contact in value.get("contacts") or ():
        if isinstance(contact, dict) and user in (contact.get("user_id"), contact.get("wa_id")):
            profile = contact.get("profile")
            profile = profile if isinstance(profile, dict) else {}
            found = {"display_name": profile.get("name"), "handle": profile.get("username")}
            return {key: item for key, item in found.items() if isinstance(item, str)}
    return {}


def _message(phone: str, value: dict, message: dict) -> ReceivedInteraction | None:
    kind = _str(message.get("type"))
    # A reaction is not a message. A changed user id has no event in the core.
    # Groups are not handled.
    if kind in ("reaction", "system") or message.get("group_id"):
        return None
    user = _str(message.get("from_user_id") or message.get("from"))
    external, at = _str(message.get("id")), _when(message.get("timestamp"))
    if kind == "revoke":
        gone = _str(message["revoke"]["original_message_id"])
        return _item(phone, "whatsapp.revoke", gone, user, at)
    more: dict[str, object] = {"conversation_external_id": user, **_names(value, user)}
    if kind == "edit":
        edit = message["edit"]
        more["edited_at"], more["edit_external_id"] = at, external
        external = _str(edit["original_message_id"])
        text = _words(edit["message"])
    else:
        more["reply_window_ends_at"] = at + WINDOW
        text = _words(message)
    said = message["edit"]["message"] if kind == "edit" else message
    if said.get("type") not in ("text", "button", "interactive"):
        more["has_attachment"] = True
    if text is None:
        more["unreadable"] = True
    else:
        more["text"] = text
    return _item(phone, "whatsapp.message", external, user, at, **more)


def _call(phone: str, value: dict, call: dict) -> ReceivedInteraction | None:
    """A call the person started. It opens the window and has no words."""
    if call.get("event") != "connect" or call.get("direction") != "USER_INITIATED":
        return None
    user = _str(call.get("from_user_id") or call.get("from"))
    at = _when(call.get("timestamp"))
    return _item(
        phone, "whatsapp.call", _str(call.get("id")), user, at, unreadable=True,
        conversation_external_id=user, reply_window_ends_at=at + WINDOW, **_names(value, user),
    )


def _status(phone: str, value: dict, status: dict) -> ReceivedInteraction | None:
    """Only a failure changes anything: sent, delivered, read and played keep nothing."""
    del value
    if status.get("status") != "failed":
        return None
    errors = status.get("errors")
    error = errors[0] if isinstance(errors, list) and errors else {}
    error = error if isinstance(error, dict) else {}
    # The code and the title only: details may name the recipient.
    reason = " ".join(
        str(part) for part in (error.get("code"), error.get("title"))
        if isinstance(part, str | int)
    )
    user = status.get("recipient_user_id") or status.get("recipient_id")
    return _item(
        phone, "whatsapp.delivery_failed", _str(status.get("id")),
        user if isinstance(user, str) else "", _when(status.get("timestamp")), text=reason,
    )


def _preference(phone: str, value: dict, preference: dict) -> ReceivedInteraction | None:
    said = preference.get("value")
    if preference.get("category") != "marketing_messages" or said not in ("stop", "resume"):
        return None
    user = _str(preference.get("user_id") or preference.get("wa_id"))
    at = _when(preference.get("timestamp"))
    return _item(
        phone, f"whatsapp.marketing_{said}", f"{user}:{said}:{int(at.timestamp())}", user, at)


_READERS = {
    "messages": (("messages", _message), ("statuses", _status)),
    "calls": (("calls", _call),),
    "user_preferences": (("user_preferences", _preference),),
}
_BROKEN = (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError)


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def reports(body: bytes) -> tuple[ReceivedInteraction, ...]:
    """Every readable event of one delivery, or nothing."""
    try:
        data = json.loads(
            bytes(body).decode("utf-8"),
            parse_int=lambda digits: int(digits) if len(digits) < 20 else None,
        )
        if data["object"] != "whatsapp_business_account":
            return ()
        entries = _list(data["entry"])
    except (ValueError, KeyError, TypeError, RecursionError):
        return ()
    found: list[ReceivedInteraction] = []
    for entry in entries:
        for change in _list(entry.get("changes") if isinstance(entry, dict) else None):
            try:
                readers = _READERS.get(change["field"], ())
                value = change["value"]
                phone = _str(value["metadata"]["phone_number_id"])
            except _BROKEN:
                continue
            for key, read in readers:
                for raw in _list(value.get(key)):
                    try:
                        item = read(phone, value, raw)
                    except _BROKEN:
                        continue
                    if item is not None:
                        found.append(item)
    return tuple(found)
