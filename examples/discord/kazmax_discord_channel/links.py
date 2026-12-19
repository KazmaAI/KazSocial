"""One-time link codes for staff members.

A code links one member once. The second redeem fails. The database stores a
hash of the code, never the code itself.
"""

from __future__ import annotations

import hashlib
import uuid


def hash_code(code: str) -> str:
    """The stored form of a code. The code itself is never stored."""
    if not isinstance(code, str) or not code:
        raise ValueError("empty code")
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


class LinkCodes:
    """In-memory one-time codes. The simulator and the tests use it."""

    def __init__(self) -> None:
        self._codes: dict[str, str] = {}

    def issue(self, member: str) -> str:
        """A fresh code for one member. Another member gets another code."""
        if not isinstance(member, str) or not member.strip():
            raise ValueError("unknown member")
        if member in self._codes.values():
            raise ValueError("code already outstanding")
        code = uuid.uuid4().hex
        self._codes[code] = member
        return code

    def redeem(self, code: str) -> str:
        """The member, once. A second redeem of the same code fails."""
        member = self._codes.pop(code, "")
        if not member:
            raise ValueError("unknown code")
        return member
