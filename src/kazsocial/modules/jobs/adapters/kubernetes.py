"""Kubernetes leases."""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.jobs.ports import Lease, LeasePort


class KubernetesLeases(Adapter, LeasePort):
    """Kubernetes leases. Stub: every method raises NotWired.

    coordination.k8s.io/v1 Lease objects for leader election between pods.
    """

    option_id = "jobs.leases.kubernetes"

    async def acquire(self, ctx: Context, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def renew(self, ctx: Context, lease: Lease, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def release(self, ctx: Context, lease: Lease) -> None:
        self._not_wired()

    async def current(self, ctx: Context, name: str) -> Lease | None:
        self._not_wired()

    async def acquire_leader(self, name: str, holder: str, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def renew_leader(self, lease: Lease, *, ttl_s: float) -> Lease | None:
        self._not_wired()

    async def release_leader(self, lease: Lease) -> None:
        self._not_wired()
