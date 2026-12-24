"""The send's side of a reply token. It lives in the ports, where a sender may import it."""

from __future__ import annotations

from kazsocial.modules.conversations.ports import take_reply_token

__all__ = ["take_reply_token"]
