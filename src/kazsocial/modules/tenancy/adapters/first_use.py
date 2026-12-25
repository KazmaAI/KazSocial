"""The first organisation, made once from the page or from the operator.

The code the server prints is kept only as a hash. Two creates at the same
moment take one lock, and the second stores nothing. The caller's
``set_password`` stores the owner's password after the row exists.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.tenancy.adapters.tenancy_postgres import _KINDS, _address, _slug
from kazsocial.modules.tenancy.ports import Tenant, TenantRequest, TenantStatus
from kazsocial.modules.tenancy.services.roles import BUILTIN_ROLES

_LOCK = "KZ014"
_CODE = "KZ015"


class FirstOrganisation:
    """Creates the installation's one first organisation. The database owner only."""

    def __init__(self, database, profiles: frozenset[str] = frozenset(), region: str = "") -> None:
        self.database = database
        self.profiles = profiles
        self.region = region or "local"
        #: ``(tenant_id, profile_id)`` after the row is stored. The profile is applied there.
        self.prepared = None
        #: ``(user_id, password)`` after the row is stored. The sign-in store does the hashing.
        self.set_password = None

    async def open(self) -> bool:
        """False once any organisation exists. The page is then closed."""
        return not await self._exists()

    async def issue(self) -> str | None:
        """A new code, or None when an organisation already exists. Shown once, by the caller."""
        code = secrets.token_urlsafe(18)
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        stored = await self._value(
            "select kazsocial_put_setup_code(%s, %s, %s)", (new_id(), digest, expires))
        return code if stored else None

    async def create(self, request: TenantRequest, code: str, password: str, profile_id: str) -> Tenant:
        """The page's way: the code, then the organisation and its owner's password."""
        if self.profiles and profile_id not in self.profiles:
            raise ConfigError(
                "That profile is not one of this installation. هذا الملف ليس من ملفات هذا التثبيت.")
        if not str(code or "").strip() or not password or len(password) > 1024:
            raise ConfigError("Give the code and a password. أعط الرمز وكلمة المرور.")
        tenant, user = await self._make(
            request, code=hashlib.sha256(code.encode("utf-8")).hexdigest())
        if self.set_password is not None:
            await self.set_password(user, password)
        if self.prepared is not None:
            await self.prepared(tenant.id, profile_id)
        return tenant

    async def create_operator(self, request: TenantRequest) -> Tenant:
        """The command's way: no code. The same lock, so it cannot make a second."""
        tenant, _user = await self._make(request, code=None)
        return tenant

    async def _exists(self) -> bool:
        return bool(await self._value("select kazsocial_an_organisation_exists()"))

    async def _value(self, sql: str, params: tuple = ()):
        ctx = Context(
            tenant_id=new_id(), actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="first")

        async def work(session):
            return await session.fetch_value(sql, params)

        return await self.database.transaction(ctx, work)

    async def _make(self, request: TenantRequest, *, code: str | None) -> tuple[Tenant, object]:
        kind = _KINDS.get(request.kind)
        if kind is None:
            raise ConfigError("That kind of organisation is not stored. هذا النوع غير مدعوم.")
        name = request.name.strip()
        if not name:
            raise ConfigError("An organisation needs a name. الجهة تحتاج اسمًا.")
        email, folded = _address(request.owner_email)
        tenant, user, member = new_id(), new_id(), new_id()
        slug = request.slug if request.slug is not None else _slug(name, f"org-{tenant.hex[-12:]}")
        name_ar = request.name_ar.strip() or name
        roles = json.dumps([
            {
                "key": role.key, "name_en": role.title.en, "name_ar": role.title.ar,
                "description_en": role.description.en, "description_ar": role.description.ar,
                "permissions": sorted(role.permissions),
            }
            for role in BUILTIN_ROLES if role.key != "operator"
        ], ensure_ascii=False)
        ctx = Context(
            tenant_id=TenantId(tenant), actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id=f"first-{tenant.hex[:8]}")

        async def work(session):
            await session.execute("select kazsocial_lock_first_organisation()")
            if code is not None:
                await session.execute("select kazsocial_take_setup_code(%s)", (code,))
            await session.execute(
                "select kazsocial_create_organisation(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "%s::jsonb, 'owner', %s)",
                (
                    tenant, slug, name, name_ar, kind, request.default_locale.value, self.region,
                    user, email, folded, member, roles, ctx.trace_id,
                ),
            )
        try:
            await self.database.transaction(ctx, work)
        except Exception as exc:
            state = getattr(exc, "sqlstate", None)
            if state == _LOCK:
                raise PolicyRefused(
                    "An organisation is already there. توجد جهة من قبل.",
                    policy_id="first_organisation.closed") from None
            if state == _CODE:
                raise PolicyRefused(
                    "That code cannot be used. لا يمكن استخدام هذا الرمز.",
                    policy_id="first_organisation.code") from None
            raise
        return Tenant(
            id=TenantId(tenant), name=name, slug=slug, kind=request.kind,
            status=TenantStatus.ACTIVE, name_ar=name_ar,
            default_locale=request.default_locale, data_region=self.region,
        ), user
