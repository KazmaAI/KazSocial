"""Deployment: install modes, process roles, high availability, upgrades and the process entry point.

One image runs every role (``python -m kazsocial.config.deployment <role>``). Several API and worker
replicas can run at once; install-wide singletons (the scheduler tick, the event dispatcher, the job
reaper) elect a leader through a lease, so a replica can die without stopping them.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from kazsocial.kernel.errors import not_wired

logger = logging.getLogger(__name__)


class DeploymentMode(StrEnum):
    COMPOSE = "compose"
    KUBERNETES = "kubernetes"
    SYSTEMD = "systemd"
    WINDOWS_SERVICE = "windows_service"
    OFFLINE_BUNDLE = "offline_bundle"
    DEVELOPMENT = "development"


class ProcessRole(StrEnum):
    API = "api"
    WORKER = "worker"
    SCHEDULER = "scheduler"
    DISPATCHER = "dispatcher"
    MIGRATE = "migrate"
    #: One-shot operations (``kazsocial.modules.backups.services.backup.BackupRunner``);
    #: the deploy scripts only call these.
    BACKUP = "backup"
    RESTORE = "restore"
    RESTORE_DRILL = "restore-drill"
    #: Every role in one process, for single-server installs and development.
    ALL = "all"


@dataclass(frozen=True, slots=True)
class HighAvailability:
    """Replica counts and the leader leases of install-wide singletons."""

    api_replicas: int = 2
    worker_replicas: int = 2
    leader_lease_s: float = 15.0
    leader_renew_s: float = 5.0
    #: Singletons that run on the leader only.
    singletons: tuple[str, ...] = (
        "scheduler", "dispatcher", "job_reaper", "retention_sweep", "restore_drill",
    )


@dataclass(frozen=True, slots=True)
class UpgradeStep:
    description: str
    #: Whether replicas of the old version may keep running during this step.
    online: bool = True


class UpgradePlanner:
    """Checks that an upgrade is safe, then runs it: migrations first, then a rolling restart."""

    def check(self, current_version: str, target_version: str) -> list[UpgradeStep]:
        """The steps from *current_version* to *target_version*; refuses skipping a required version."""
        not_wired("deploy.upgrade.check")

    def apply(self, steps: Sequence[UpgradeStep]) -> None:
        """Run the steps: back up, migrate, then replace replicas one at a time."""
        not_wired("deploy.upgrade.apply")


def check_offline_bundle(bundle: Path) -> list[str]:
    """Problems with an offline bundle: missing images or wheels, bad checksums or signatures."""
    not_wired("deploy.offline")


def install_windows_service(
    *, name: str = "KazSocial", roles: Sequence[ProcessRole] = (ProcessRole.ALL,)
) -> None:
    """Register KazSocial as a Windows service that runs as a dedicated, unprivileged account."""
    not_wired("deploy.windows_service")


def graceful_shutdown(*, grace_s: float = 30.0) -> None:
    """Stop taking work, finish or release claimed jobs, flush logs and traces, then exit."""
    not_wired("deploy.graceful_shutdown")


def main(argv: Sequence[str] | None = None) -> int:
    """Run one process role: ``api``, ``worker``, ``scheduler``, ``dispatcher``, ``migrate`` or ``all``."""
    not_wired("deploy.container_image")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
