"""Ways of proving that an email domain belongs to the organisation."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.tenancy.ports import DomainStatus, DomainVerifierPort, TenantDomain


class DnsTxtDomainCheck(Adapter, DomainVerifierPort):
    """A TXT record under the domain, read through DNS (resolved off the event loop).

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.domain.dns_txt"

    async def challenge(self, ctx: Context, domain: TenantDomain) -> str:
        self._not_wired()

    async def check(self, ctx: Context, domain: TenantDomain) -> DomainStatus:
        self._not_wired()


class HttpFileDomainCheck(Adapter, DomainVerifierPort):
    """A file at https://<domain>/.well-known/, fetched through a pinned request.

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.domain.http_file"

    async def challenge(self, ctx: Context, domain: TenantDomain) -> str:
        self._not_wired()

    async def check(self, ctx: Context, domain: TenantDomain) -> DomainStatus:
        self._not_wired()


class AdminEmailDomainCheck(Adapter, DomainVerifierPort):
    """A code sent to an administrative address at the domain (admin@, hostmaster@).

    Stub: every method raises ``NotWired`` until it is wired.
    """

    option_id = "tenancy.domain.admin_email"

    async def challenge(self, ctx: Context, domain: TenantDomain) -> str:
        self._not_wired()

    async def check(self, ctx: Context, domain: TenantDomain) -> DomainStatus:
        self._not_wired()
