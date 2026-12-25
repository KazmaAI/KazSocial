"""Authenticator-app codes: RFC 6238 time-based one-time passwords, seeds sealed by the vault."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import TenantId, UserId, new_id
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.identity.adapters.calls import run, value
from kazsocial.modules.identity.ports import TotpEnrolment, TotpPort
from kazsocial.modules.security.ports import SecretValue

#: The platform organisation (identity migration 0002).
_PLATFORM = UUID("00000000-0000-7000-8000-000000000001")
_STEP = 30
_ENROL_FOR = timedelta(minutes=10)


def code_at(seed: bytes, step: int) -> str:
    """RFC 4226 with SHA-1 and six digits: what authenticator apps compute."""
    digest = hmac.new(seed, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_step(seed: bytes, code: str, now: float) -> int | None:
    """The step within one of *now* whose code this is, else None."""
    if len(code) != 6 or not (code.isascii() and code.isdigit()):
        return None
    current = int(now // _STEP)
    found = None
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(code_at(seed, step), code):
            found = step
    return found


class BuiltinTotp(Adapter, TotpPort):
    """Authenticator-app codes: RFC 6238 time-based one-time passwords, seeds sealed by the vault.

    A seed belongs to a person, not an organisation, so it is sealed under the
    platform organisation and bound to the person. ``config["secrets"]`` is the
    vault.
    """

    option_id = "identity.mfa.totp"

    def _vault(self):
        vault = self.config.get("secrets")
        if vault is None:
            raise ConfigError("Two-step sign-in needs the vault. التحقق بخطوتين يحتاج الخزنة.")
        return vault

    @staticmethod
    def _ctx() -> Context:
        return Context(
            tenant_id=TenantId(_PLATFORM),
            actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="totp",
        )

    async def _row(self, user_id: UserId, pending: bool):
        return await run(
            self, "select id, sealed, created_at from kazsocial_totp(%s, %s)", (user_id, pending))

    async def _seed(self, user_id: UserId, sealed: str) -> bytes:
        opened = await self._vault().open_value(
            self._ctx(), sealed.encode(), aad=f"totp:{user_id}".encode())
        return base64.b32decode(opened.reveal())

    @tenantless
    async def begin_enrolment(self, user_id: UserId, account_label: str) -> TotpEnrolment:
        """The working seed, if any, stays until the new one is confirmed."""
        seed = base64.b32encode(secrets.token_bytes(20)).decode()
        sealed = await self._vault().seal_value(
            self._ctx(), SecretValue(seed), aad=f"totp:{user_id}".encode())
        await run(
            self, "select kazsocial_begin_totp(%s, %s, %s)", (new_id(), user_id, sealed.decode()))
        uri = (
            f"otpauth://totp/KazSocial:{quote(account_label, safe='')}"
            f"?secret={seed}&issuer=KazSocial"
        )
        return TotpEnrolment(uri, datetime.now(timezone.utc) + _ENROL_FOR)

    @tenantless
    async def confirm_enrolment(self, user_id: UserId, code: str) -> bool:
        row = await self._row(user_id, True)
        if row is None or datetime.now(timezone.utc) - row["created_at"] > _ENROL_FOR:
            return False
        step = matching_step(await self._seed(user_id, str(row["sealed"])), code, time.time())
        if step is None:
            return False
        return await value(
            self, "select kazsocial_confirm_totp(%s, %s, %s)", (user_id, row["id"], step)) is True

    @tenantless
    async def verify(self, user_id: UserId, code: str) -> bool:
        """A step is taken once: of two answers with one code, one passes."""
        row = await self._row(user_id, False)
        if row is None:
            return False
        step = matching_step(await self._seed(user_id, str(row["sealed"])), code, time.time())
        if step is None:
            return False
        return await value(
            self, "select kazsocial_use_totp_step(%s, %s)", (row["id"], step)) is True

    @tenantless
    async def enrolled(self, user_id: UserId) -> bool:
        return await self._row(user_id, False) is not None

    @tenantless
    async def remove(self, user_id: UserId) -> None:
        await run(self, "select kazsocial_remove_totp(%s)", (user_id,))
