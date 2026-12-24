"""Deployment: install modes, process roles, high availability, upgrades and the process entry point.

One image runs every role (``python -m kazsocial.config.deployment <role>``). Several API and worker
replicas can run at once; install-wide singletons (the scheduler tick, the event dispatcher, the job
reaper) elect a leader through a lease, so a replica can die without stopping them.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import entry_points
from pathlib import Path

from kazsocial.config.settings import DatabaseSettings
from kazsocial.kernel.errors import ConfigError, not_wired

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


#: The option that says whether a role is wired. ``all`` has none of its own.
_ROLE_OPTIONS = {
    ProcessRole.API: "deploy.roles.api",
    ProcessRole.WORKER: "deploy.roles.worker",
    ProcessRole.SCHEDULER: "deploy.roles.scheduler",
    ProcessRole.DISPATCHER: "deploy.roles.dispatcher",
    ProcessRole.BACKUP: "deploy.backup.postgres",
    ProcessRole.RESTORE: "deploy.restore",
    ProcessRole.RESTORE_DRILL: "deploy.restore_drill",
}
#: The variable that names the owner's password file, and the application's.
_PASSWORD_FILES = ("KAZSOCIAL_DATABASE__PASSWORD_FILE", "KAZSOCIAL_DATABASE__APP_PASSWORD_FILE")
#: Where the composition root declares the step: this package may not import it.
_STEPS = "kazsocial.deployment"


def _migrate() -> int:
    """The ``migrate`` role: the database's settings, then the one shared step."""
    missing = [name for name in _PASSWORD_FILES if not os.environ.get(name)]
    if missing:
        names = ", ".join(missing)
        return _refuse(f"The migrate step needs {names}.", f"خطوة الترحيل تحتاج {names}.")
    found = entry_points(group=_STEPS, name="migrate")
    if not found:
        return _refuse(
            "The migrate step is not installed: install the KazSocial package.",
            "خطوة الترحيل غير مثبتة: ثبّت حزمة KazSocial.",
        )
    defaults = DatabaseSettings()

    def setting(name: str, default: object) -> str:
        return os.environ.get(f"KAZSOCIAL_DATABASE__{name}") or str(default)

    step = next(iter(found)).load()
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(step(
                host=setting("HOST", defaults.host),
                port=setting("PORT", defaults.port),
                dbname=setting("NAME", defaults.name),
                sslmode=setting("SSLMODE", defaults.sslmode),
                # This step alone signs in as the owner, so it is its default here.
                owner=setting("USER", "kazsocial_owner"),
                owner_password_file=os.environ[_PASSWORD_FILES[0]],
                app_role=setting("APP_USER", defaults.app_user),
                app_password_file=os.environ[_PASSWORD_FILES[1]],
            ))
    except ConfigError as exc:
        logger.error("%s", exc)
        return 1
    logger.info("Migrated, and the application's role is prepared. تم الترحيل، ودور التطبيق جاهز.")
    return 0


def _refuse(en: str, ar: str, code: int = 1) -> int:
    logger.error("%s %s", en, ar)
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """Run one process role. ``migrate`` is wired; every other role says that it is not.

    The one argument is the role. It is never repeated back, and no password is
    taken as an argument.
    """
    given = list(sys.argv[1:] if argv is None else argv)
    if len(given) != 1 or given[0] not in {role.value for role in ProcessRole}:
        roles = ", ".join(role.value for role in ProcessRole)
        return _refuse(f"Give one role: {roles}.", f"أعطِ دوراً واحداً: {roles}.", 2)
    role = ProcessRole(given[0])
    if role is ProcessRole.MIGRATE:
        return _migrate()
    option = _ROLE_OPTIONS.get(role)
    named = f" (option {option})" if option else ""
    named_ar = f" (الخيار {option})" if option else ""
    return _refuse(
        f"The role '{role.value}' is not wired yet{named}. Only migrate runs.",
        f"الدور '{role.value}' غير موصول بعد{named_ar}. لا يعمل إلا migrate.",
    )


def _to_console() -> None:
    """The process's own lines: what succeeded on stdout, what failed on stderr, the message alone."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    done, failed = logging.StreamHandler(sys.stdout), logging.StreamHandler(sys.stderr)
    done.addFilter(lambda record: record.levelno < logging.ERROR)
    failed.setLevel(logging.ERROR)
    logger.addHandler(done)
    logger.addHandler(failed)
    logger.setLevel(logging.INFO)
    logger.propagate = False


if __name__ == "__main__":
    _to_console()
    sys.exit(main(sys.argv[1:]))
