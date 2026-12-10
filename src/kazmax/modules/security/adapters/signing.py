"""Request signatures for webhooks."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.security.ports import RequestSignerPort, SecretRef


class HmacSha256Signer(Adapter, RequestSignerPort):
    """HMAC-SHA256 signatures. Stub: every method raises NotWired.

    Standard Webhooks headers (webhook-id, webhook-timestamp, webhook-signature); constant-time
    comparison; several signatures during a secret rotation.
    """

    option_id = "security.signing.hmac_sha256"

    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str, timestamp: datetime
    ) -> dict[str, str]:
        self._not_wired()

    async def verify(
        self,
        ctx: Context,
        secret: SecretRef,
        headers: Mapping[str, str],
        body: bytes,
        *,
        tolerance_s: int = 300,
    ) -> bool:
        self._not_wired()


class Ed25519Signer(Adapter, RequestSignerPort):
    """Ed25519 signatures. Stub: every method raises NotWired.

    Asymmetric webhook signatures (Standard Webhooks v1a) through cryptography; receivers verify with a
    public key.
    """

    option_id = "security.signing.ed25519"

    async def sign(
        self, ctx: Context, secret: SecretRef, body: bytes, *, message_id: str, timestamp: datetime
    ) -> dict[str, str]:
        self._not_wired()

    async def verify(
        self,
        ctx: Context,
        secret: SecretRef,
        headers: Mapping[str, str],
        body: bytes,
        *,
        tolerance_s: int = 300,
    ) -> bool:
        self._not_wired()
