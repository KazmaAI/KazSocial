"""Passkeys and security keys: W3C WebAuthn Level 3 and FIDO2, through the webauthn package."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.kernel.ids import UserId
from kazsocial.kernel.base import Adapter
from kazsocial.modules.identity.ports import CredentialId, PasskeyCredential, PasskeyPort


class WebAuthnPasskeys(Adapter, PasskeyPort):
    """Passkeys and security keys: W3C WebAuthn Level 3 and FIDO2, through the webauthn package.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "identity.passkeys"

    async def registration_options(self, user_id: UserId) -> Mapping[str, object]:
        self._not_wired()

    async def finish_registration(
        self, user_id: UserId, response: Mapping[str, object], label: str
    ) -> PasskeyCredential:
        self._not_wired()

    async def authentication_options(self, user_id: UserId | None) -> Mapping[str, object]:
        self._not_wired()

    async def finish_authentication(self, response: Mapping[str, object]) -> UserId | None:
        self._not_wired()

    async def list_passkeys(self, user_id: UserId) -> tuple[PasskeyCredential, ...]:
        self._not_wired()

    async def rename_passkey(self, credential_id: CredentialId, label: str) -> None:
        self._not_wired()

    async def remove_passkey(self, credential_id: CredentialId) -> None:
        self._not_wired()
