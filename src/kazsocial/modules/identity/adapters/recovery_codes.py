"""Single-use recovery codes, kept as digests."""

from __future__ import annotations

import base64
import hashlib
import secrets

from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import UserId
from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.modules.identity.adapters.calls import run, value
from kazsocial.modules.identity.ports import RecoveryCodePort


def _new() -> str:
    """80 random bits, as four groups of four."""
    text = base64.b32encode(secrets.token_bytes(10)).decode().lower()
    return "-".join(text[i:i + 4] for i in range(0, 16, 4))


def _digest(code: str) -> str:
    """As typed or not: case, spaces and dashes are ignored."""
    plain = "".join(code.lower().split()).replace("-", "")
    return hashlib.sha256(plain.encode("utf-8", "surrogatepass")).hexdigest()


class BuiltinRecoveryCodes(Adapter, RecoveryCodePort):
    """Single-use recovery codes, kept as digests."""

    option_id = "identity.mfa.recovery_codes"

    @tenantless
    async def generate(self, user_id: UserId, count: int = 10) -> tuple[str, ...]:
        if not 1 <= count <= 20:
            raise ConfigError("1 to 20 codes. من 1 إلى 20 رمزا.")
        codes = tuple(_new() for _ in range(count))
        await run(
            self, "select kazsocial_replace_recovery_codes(%s, %s::text[])",
            (user_id, [_digest(code) for code in codes]),
        )
        return codes

    @tenantless
    async def redeem(self, user_id: UserId, code: str) -> bool:
        """The delete is the spending, so a code works once."""
        return await value(
            self, "select kazsocial_redeem_recovery_code(%s, %s)",
            (user_id, _digest(code[:64])),
        ) is True

    @tenantless
    async def remaining(self, user_id: UserId) -> int:
        return int(await value(self, "select kazsocial_recovery_codes_left(%s)", (user_id,)))
