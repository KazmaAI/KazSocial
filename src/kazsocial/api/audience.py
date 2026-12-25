"""The people an account knows, and one person. The service checks the rights on the account."""

from __future__ import annotations

from kazsocial.api import common
from kazsocial.api.handlers import _need, route
from kazsocial.api.http import plain, reply
from kazsocial.kernel.errors import NotPermitted
from kazsocial.modules.privacy.ports import DataSubject, SubjectKind

_PURPOSES = ("audience_memory", "store_private_text")


@route("GET", "audience")
async def people(deps, r):
    service = _need(deps, r, "audience")
    account = common.given(r, "account_id", required=False)
    if account is None:  # the menu asks only whether the screen is open to this member
        await service.may_open(r.ctx)
        return reply({"items": [], "next_cursor": None})
    return reply(await service.list(
        r.ctx, account, r.page(), r.query.get("q", "")[:100]))


@route("GET", "audience/{id}", asks=("privacy.view",))
async def person(deps, r):
    """With their consent for each purpose, for who holds ``privacy.view``."""
    found = await _need(deps, r, "audience").person(r.ctx, r.id())
    consent = None
    if deps.consent is not None:
        subject = DataSubject(
            SubjectKind.AUDIENCE_PERSON, f"{found.person.network}:{found.external_user_id}")
        try:
            consent = {
                purpose: await deps.consent.has_consent(r.ctx, subject, purpose)
                for purpose in _PURPOSES}
        except NotPermitted:
            consent = None
    return reply({**plain(found), "consent": consent})
