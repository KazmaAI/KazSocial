"""Secret scanners."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.security.ports import SecretFinding, SecretScannerPort


class BuiltinSecretScanner(Adapter, SecretScannerPort):
    """Built-in secret scanner. Stub: every method raises NotWired.

    The token shapes declared in kazsocial.modules.security.ports; linear patterns only.
    """

    option_id = "security.secret_scan.builtin"

    async def scan_text(self, ctx: Context, text: str) -> list[SecretFinding]:
        self._not_wired()

    async def scan_bytes(self, ctx: Context, data: bytes, *, filename: str = "") -> list[SecretFinding]:
        self._not_wired()

    async def rules_version(self) -> str:
        self._not_wired()


class GitleaksScanner(Adapter, SecretScannerPort):
    """Gitleaks secret scanner. Stub: every method raises NotWired.

    The gitleaks binary (stdin mode) run off the event loop with a time bound.
    """

    option_id = "security.secret_scan.gitleaks"

    async def scan_text(self, ctx: Context, text: str) -> list[SecretFinding]:
        self._not_wired()

    async def scan_bytes(self, ctx: Context, data: bytes, *, filename: str = "") -> list[SecretFinding]:
        self._not_wired()

    async def rules_version(self) -> str:
        self._not_wired()
