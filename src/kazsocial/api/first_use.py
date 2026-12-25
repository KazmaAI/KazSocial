"""The page that makes the first organisation. It is closed once one exists.

The code and the password are taken once. Neither is written back or logged.
"""

from __future__ import annotations

from kazsocial.api.handlers import _need, route
from kazsocial.api.http import ApiError, reply
from kazsocial.kernel.errors import PolicyRefused
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.tenancy.ports import TenantKind, TenantRequest


@route("GET", "first-organisation")
async def first_open(deps, r):
    """``open`` is false once an organisation exists. The code is not in the answer."""
    service = _need(deps, r, "first_use")
    return reply({"open": await service.open()})


@route("POST", "first-organisation", secret_body=True)
async def first_create(deps, r):
    service = _need(deps, r, "first_use")
    password, again = r.text("password", 1024), r.text("again", 1024)
    if password != again:
        raise ApiError(400, "field.password")
    try:
        kind = TenantKind(r.text("kind", 40))
        locale = Locale(r.text("language", 8))
    except ValueError:
        raise ApiError(400, "field.kind") from None
    try:
        tenant = await service.create(TenantRequest(
            name=r.text("name", 200), kind=kind, owner_email=r.text("email", 320),
            name_ar=r.text("name_ar", 200), default_locale=locale,
        ), r.text("code", 200), password, r.text("profile", 80))
    except PolicyRefused as exc:
        if exc.policy_id == "first_organisation.closed":
            raise ApiError(409, "first_organisation.closed") from None
        if exc.policy_id == "first_organisation.code":
            raise ApiError(403, "first_organisation.code") from None
        raise
    return reply({"id": tenant.id}, 201)
