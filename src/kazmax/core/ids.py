"""Identifiers: UUID version 7 everywhere, typed per kind.

Version 7 sorts by creation time, which keeps database indexes compact.
Areas declare their own kinds next to their ports, the same way:
``XAccountId = NewType("XAccountId", UUID)``.
"""

from __future__ import annotations

import os
import time
from typing import NewType
from uuid import UUID

TenantId = NewType("TenantId", UUID)
OrgUnitId = NewType("OrgUnitId", UUID)
WorkspaceId = NewType("WorkspaceId", UUID)
UserId = NewType("UserId", UUID)
MemberId = NewType("MemberId", UUID)

_TS_MASK = (1 << 48) - 1


def new_id() -> UUID:
    """A new UUID version 7 (RFC 9562): 48 bits of Unix milliseconds, then random bits."""
    millis = time.time_ns() // 1_000_000
    value = ((millis & _TS_MASK) << 80) | int.from_bytes(os.urandom(10), "big")
    value = (value & ~(0xF << 76)) | (0x7 << 76)  # version 7
    value = (value & ~(0x3 << 62)) | (0x2 << 62)  # RFC 9562 variant
    return UUID(int=value)
