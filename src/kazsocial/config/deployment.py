"""Deployment: install modes, process roles, high availability, upgrades and the process entry point.

One image runs every role (``python -m kazsocial.config.deployment <role>``). Several API and worker
replicas can run at once; install-wide singletons (the scheduler tick, the event dispatcher, the job
reaper) elect a leader through a lease, so a replica can die without stopping them.
"""

from __future__ import annotations

import asyncio
import getpass
import logging
import os
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import entry_points
from pathlib import Path

from kazsocial.config.settings import DatabaseSettings
from kazsocial.kernel.errors import ConfigError, KazSocialError, not_wired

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


# -- the configuration file -----------------------------------------------------

#: The sections of the file and the keys each may hold. Secrets are never values:
#: a key ending in ``_file`` names a file, one ending in ``_ref`` a vault reference.
_SECTIONS: dict[str, tuple[str, ...]] = {
    "database": (
        "host", "port", "name", "sslmode", "user", "password_file", "owner_user",
        "owner_password_file",
    ),
    "secrets": ("master_key_file",),
    "objects": ("folder", "max_mb"),
    "scanner": ("host", "port"),
    "web": (
        "listen_host", "listen_port", "certificate_file", "certificate_key_file",
        "trusted_proxies",
    ),
    "mail": ("host", "port", "security", "sender", "username", "password_ref"),
    "models": ("allow_private",),
    "organisation": ("id", "residency_region"),
    "instagram": ("app_id", "app_secret_ref", "verify_token_ref"),
    "messenger": ("app_id", "app_secret_ref", "verify_token_ref"),
}
_NUMBERS = ("port", "listen_port", "max_mb")
_SECRET_WORDS = ("password", "token", "secret", "key")


def _read_config(path: Path) -> tuple[dict, list[str]]:
    """The file and what is wrong with its shape. A value is never repeated."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return {}, [f"The file {path} cannot be read. تعذرت قراءة الملف {path}."]
    except tomllib.TOMLDecodeError:
        return {}, [f"The file {path} is not valid TOML. الملف {path} ليس TOML صحيحا."]
    problems: list[str] = []
    for name, value in data.items():
        if name == "public_url":
            continue
        if name not in _SECTIONS or not isinstance(value, dict):
            problems.append(f"Unknown entry '{name}'. مدخل غير معروف '{name}'.")
            continue
        for key, item in value.items():
            where = f"{name}.{key}"
            if any(word in key for word in _SECRET_WORDS) and not key.endswith(("_file", "_ref")):
                problems.append(
                    f"'{where}' holds a secret: give a file or a secret:// reference. "
                    f"‏'{where}' يحمل سرا: أعط ملفا أو مرجع secret://.")
            elif key not in _SECTIONS[name]:
                problems.append(f"Unknown entry '{where}'. مدخل غير معروف '{where}'.")
            elif key in _NUMBERS and (not isinstance(item, int) or isinstance(item, bool)):
                problems.append(f"'{where}' is a number, without quotes. ‏'{where}' رقم بلا تنصيص.")
            elif key == "allow_private" and not isinstance(item, bool):
                problems.append(f"'{where}' is true or false. ‏'{where}' إما true أو false.")
            elif key == "trusted_proxies" and not isinstance(item, list):
                problems.append(f"'{where}' is a list. ‏'{where}' قائمة.")
            elif key.endswith("_ref") and not str(item).startswith("secret://"):
                problems.append(
                    f"'{where}' is a secret:// reference. ‏'{where}' مرجع secret://.")
    return data, problems


def check_config(path: Path) -> list[str]:
    """What is missing or wrong in the file at *path*, in English and Arabic."""
    data, problems = _read_config(path)
    database = data.get("database", {}) if isinstance(data.get("database"), dict) else {}
    secrets = data.get("secrets", {}) if isinstance(data.get("secrets"), dict) else {}

    def need(value: object, name: str) -> None:
        if not value:
            problems.append(f"'{name}' is missing. ‏'{name}' مفقود.")

    need(data.get("public_url"), "public_url")
    if data.get("public_url") and not str(data["public_url"]).startswith("https://"):
        problems.append(
            "public_url must start with https:// for the web service and Telegram. "
            "يجب أن يبدأ public_url بـ https:// لخدمة الويب وتيليجرام.")
    files = (
        (database.get("password_file"), "database.password_file", 1),
        (database.get("owner_password_file"), "database.owner_password_file", 1),
        (secrets.get("master_key_file"), "secrets.master_key_file", 32),
    )
    for value, name, least in files:
        need(value, name)
        if not value:
            continue
        try:
            size = Path(str(value)).stat().st_size
        except OSError:
            size = 0
        if size < least:
            problems.append(
                f"The file of '{name}' is missing or too short. ملف '{name}' مفقود أو قصير.")
    return problems


#: The operator's commands and the options each takes. No option holds a secret.
_COMMANDS: dict[str, tuple[str, ...]] = {
    "check": (),
    "migrate": (),
    "first-org": ("name", "name-ar", "email", "kind", "profile", "language"),
    "set-password": ("link-file", "password-file"),
    "add-secret": ("name", "secret-file"),
    "add-model": (
        "type", "name", "model", "embedding-model", "url", "region", "local", "secret-file"),
    "add-bot": ("name", "secret-file"),
    "add-x-app": ("name", "client-id", "secret-file", "plan"),
    "set-web-risk-key": ("secret-file",),
    "web-risk-off": (),
    "add-account": (
        "network", "phone-id", "messaging-id", "handle", "secret-file", "app-secret-file",
        "verify-token-file",
    ),
    "evaluate": ("questions", "yes"),
    "purge-organisation": ("organisation",),
    "restore-forgets": (),
    "worker": (),
    "api": (),
    "all": (),
}


def _options(command: str, given: Sequence[str]) -> dict[str, str] | None:
    """``--name value`` pairs the command takes; None for anything else."""
    allowed = (*_COMMANDS[command], "config")
    if len(given) % 2:
        return None
    found: dict[str, str] = {}
    for flag, value in zip(given[::2], given[1::2], strict=True):
        if not flag.startswith("--") or flag[2:] not in allowed or flag[2:] in found:
            return None
        found[flag[2:]] = value
    return found


def _operate(command: str, path: str, options: dict[str, str]) -> int:
    """Run *command* with the file at *path*; the step is the composition's."""
    if command == "check":
        problems = check_config(Path(path))
        for problem in problems:
            logger.error("%s", problem)
        if problems:
            return 1
    data, problems = _read_config(Path(path))
    if problems:
        return _refuse(" ".join(problems), "")
    found = entry_points(group=_STEPS, name="operator")
    if not found:
        return _refuse(
            "This command is not installed: install the KazSocial package.",
            "هذا الأمر غير مثبت: ثبّت حزمة KazSocial.",
        )
    try:
        found_step = next(iter(found)).load()
        found_step(command, data, options, getpass.getpass, _show)
    except KazSocialError as exc:
        return _refuse(str(exc), "")
    except KeyboardInterrupt:
        return 0
    except Exception as exc:  # its own text may hold anything, so only its kind is told
        return _refuse(
            f"The command failed ({type(exc).__name__}).",
            f"فشل الأمر ({type(exc).__name__}).",
        )
    return 0


def _show(text: str) -> None:
    """For the terminal only: a one-time link is never logged."""
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _migrate_from(path: str) -> int:
    """The ``migrate`` step with the database of the configuration file."""
    data, problems = _read_config(Path(path))
    if problems:
        return _refuse(" ".join(problems), "")
    database = data.get("database", {})
    for name, key in (
        ("PASSWORD_FILE", "owner_password_file"), ("APP_PASSWORD_FILE", "password_file"),
        ("HOST", "host"), ("PORT", "port"), ("NAME", "name"), ("SSLMODE", "sslmode"),
        ("USER", "owner_user"), ("APP_USER", "user"),
    ):
        if database.get(key):
            os.environ[f"KAZSOCIAL_DATABASE__{name}"] = str(database[key])
    return _migrate()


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
    """Run one command: ``<command> [--config FILE] [--name value]...``.

    ``KAZSOCIAL_CONFIG`` names the file when ``--config`` does not. Without a
    file ``migrate`` reads the environment, as the container image does. An
    argument is never repeated back, and no secret is taken as an argument.
    """
    given = list(sys.argv[1:] if argv is None else argv)
    known = dict.fromkeys([*_COMMANDS, *(role.value for role in ProcessRole)])
    options = None
    if given and given[0] in known:
        options = _options(given[0], given[1:]) if given[0] in _COMMANDS else (
            {} if len(given) == 1 else None)
    if options is None:
        commands = ", ".join(known)
        return _refuse(
            f"Give one command and its own options: {commands}.",
            f"أعطِ أمراً واحداً وخياراته: {commands}.", 2)
    command = given[0]
    path = options.pop("config", None) or os.environ.get("KAZSOCIAL_CONFIG")
    if command not in _COMMANDS:
        role = ProcessRole(command)
        option = _ROLE_OPTIONS.get(role)
        return _refuse(
            f"The role '{command}' is not wired yet (option {option}).",
            f"الدور '{command}' غير موصول بعد (الخيار {option}).",
        )
    if command == "migrate":
        return _migrate() if path is None else _migrate_from(path)
    if not path:
        return _refuse(
            f"'{command}' needs the configuration file: --config FILE.",
            f"‏'{command}' يحتاج ملف الإعداد: --config FILE.",
        )
    return _operate(command, path, options)


def run() -> None:
    """The ``kazsocial-deployment`` command."""
    _to_console()
    sys.exit(main())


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
    run()
