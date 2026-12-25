"""A person's own account: profile, password, address, second factors, linked sign-ins, export, deletion."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, NotPermitted, PolicyRefused, not_wired
from kazsocial.kernel.context import ActorKind
from kazsocial.modules.identity.ports import (
    CredentialId,
    ExternalIdentity,
    OneTimeTokenPort,
    PasskeyCredential,
    PasskeyPort,
    PasswordPolicy,
    PasswordPort,
    RecoveryCodePort,
    SessionStore,
    TotpEnrolment,
    TotpPort,
    User,
    UserStore,
)
from kazsocial.modules.security.ports import RateLimiterPort, RateRule
from kazsocial.modules.tenancy.ports import MemberStore

#: Tries at one's own password or code.
_OWN = RateRule("identity.account.check", 10, 900)


class AccountService:
    """What a signed-in person does to their own account."""

    def __init__(
        self,
        users: UserStore,
        passwords: PasswordPort,
        tokens: OneTimeTokenPort,
        sessions: SessionStore,
        totp: TotpPort,
        passkeys: PasskeyPort,
        recovery: RecoveryCodePort,
        members: MemberStore | None = None,
        limiter: RateLimiterPort | None = None,
    ) -> None:
        self.members = members
        self.limiter = limiter
        self.users = users
        self.passwords = passwords
        self.tokens = tokens
        self.sessions = sessions
        self.totp = totp
        self.passkeys = passkeys
        self.recovery = recovery

    async def profile(self, ctx: Context) -> User:
        """The signed-in person's account."""
        return await self._me(ctx)

    async def second_step_on(self, ctx: Context) -> bool:
        """Whether an authenticator app is set up."""
        return await self.totp.enrolled((await self._me(ctx)).id)

    async def organisations(self, ctx: Context) -> tuple:
        """The organisations the signed-in person is a member of."""
        return await self.users.tenants_of((await self._me(ctx)).id)

    async def update_profile(self, ctx: Context, changes: Mapping[str, object]) -> User:
        """Change one's display name and language."""
        if set(changes) - {"display_name", "locale"}:
            raise PolicyRefused(
                "Only the name and the language change here. يتغير الاسم واللغة فقط هنا.",
                policy_id="identity.profile",
            )
        user = await self._me(ctx)
        return await self.users.update_user(user.id, changes)

    async def change_password(self, ctx: Context, current: str, new: str) -> None:
        """Change one's password; every session ends, this one too."""
        user = await self._me(ctx)
        await self._counted(ctx, user)
        if not await self.passwords.verify_password(user.id, current):
            raise PolicyRefused(
                "The current password is wrong. كلمة المرور الحالية خاطئة.",
                policy_id="identity.password_wrong",
            )
        problems = await self.passwords.strength_problems(new, PasswordPolicy())
        if problems:
            raise PolicyRefused(" ".join(problems), policy_id="identity.password_strength")
        if await self.passwords.used_before(user.id, new, PasswordPolicy().history):
            raise PolicyRefused(
                "That password was used before. استُخدمت كلمة المرور هذه من قبل.",
                policy_id="identity.password_history",
            )
        await self.passwords.set_password(user.id, new)

    async def change_email(self, ctx: Context, new_email: str) -> None:
        """Start an address change; the new address must confirm it and the old one is told."""
        not_wired("identity.account.email")

    async def confirm_email_change(self, token: str) -> bool:
        """Finish an address change from the link mailed to the new address."""
        not_wired("identity.account.email")

    async def enrol_totp(self, ctx: Context) -> TotpEnrolment:
        """Start adding an authenticator app. Refused while one is in use, so a
        taken session cannot swap it."""
        user = await self._me(ctx)
        if await self.totp.enrolled(user.id):
            raise PolicyRefused(
                "An authenticator app is already set up. تطبيق المصادقة مضبوط بالفعل.",
                policy_id="identity.already_there",
            )
        return await self.totp.begin_enrolment(user.id, user.email)

    async def confirm_totp(self, ctx: Context, code: str) -> bool:
        """Finish adding an authenticator app."""
        user = await self._me(ctx)
        await self._counted(ctx, user)
        return await self.totp.confirm_enrolment(user.id, code)

    async def remove_totp(self, ctx: Context, password: str, code: str) -> None:
        """Turn the second step off: the password and a current code, both.

        No organisation policy that requires a second step is enforced yet
        (the access policies are stubs), so none is asked here.
        """
        user = await self._me(ctx)
        await self._counted(ctx, user)
        if not await self.totp.enrolled(user.id):
            raise PolicyRefused(
                "No authenticator app is set up. لا يوجد تطبيق مصادقة مضبوط.",
                policy_id="identity.not_found",
            )
        if not (await self.passwords.verify_password(user.id, password)
                and await self.totp.verify(user.id, code)):
            raise PolicyRefused(
                "The password or the code is wrong. كلمة المرور أو الرمز خطأ.",
                policy_id="identity.password_wrong",
            )
        await self.totp.remove(user.id)

    async def passkey_options(self, ctx: Context) -> Mapping[str, object]:
        """Options for registering a new passkey."""
        not_wired("identity.account.passkeys")

    async def add_passkey(
        self, ctx: Context, response: Mapping[str, object], label: str
    ) -> PasskeyCredential:
        """Register a passkey or security key."""
        not_wired("identity.account.passkeys")

    async def remove_passkey(self, ctx: Context, credential_id: CredentialId) -> None:
        """Remove a passkey."""
        not_wired("identity.account.passkeys")

    async def new_recovery_codes(self, ctx: Context) -> tuple[str, ...]:
        """Replace one's recovery codes; shown once. Only with an authenticator app."""
        user = await self._me(ctx)
        if not await self.totp.enrolled(user.id):
            raise PolicyRefused(
                "Set up an authenticator app first. اضبط تطبيق المصادقة أولا.",
                policy_id="identity.not_found",
            )
        return await self.recovery.generate(user.id)

    async def linked_identities(self, ctx: Context) -> tuple[ExternalIdentity, ...]:
        """The providers one can sign in with."""
        not_wired("identity.account.linked_identities")

    async def unlink_identity(self, ctx: Context, provider: str, subject: str) -> None:
        """Unlink a provider, unless it is the only way in."""
        not_wired("identity.account.linked_identities")

    async def export_my_data(self, ctx: Context) -> UUID:
        """Start an export of what KazSocial keeps about the signed-in person; return the job id."""
        not_wired("identity.account.export")

    async def delete_my_account(self, ctx: Context) -> None:
        """Delete one's own account, confirmed by a mailed link.

        Organisations keep their records as their own rules say.
        """
        not_wired("identity.account.delete")

    async def _me(self, ctx: Context) -> User:
        """The person behind the acting member."""
        if ctx.actor.kind is not ActorKind.MEMBER or self.members is None:
            raise NotPermitted("identity.account")
        member = await self.members.get_member(ctx, ctx.actor.id)
        user = await self.users.get_user(member.user_id)
        if user is None or user.disabled:
            raise NotPermitted("identity.account")
        return user

    async def _counted(self, ctx: Context, user: User) -> None:
        if self.limiter is None:
            raise ConfigError("This needs a rate limiter. هذا يحتاج محدد المعدل.")
        if not (await self.limiter.hit(ctx, _OWN, str(user.id))).allowed:
            raise PolicyRefused(
                "Too many tries. Try again later. محاولات كثيرة. حاول لاحقا.",
                policy_id="identity.rate_limited",
            )
