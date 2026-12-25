"""KazSocial: an AI agent on X with memory, controlled from chat apps.

Every option the framework will ever offer is declared from day 0 in
:mod:`kazsocial.options` and has its place in the code. An option is either
*wired* (it works) or a *stub* (its contract and class exist, and calling it
raises :class:`kazsocial.kernel.errors.NotWired`). Wiring an option never changes
the core: see ``docs/06-architecture.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__version__ = "0.0.0"


def _say(en: str, ar: str) -> str:
    return f"{en} {ar}"


_REGISTRIES = _say(
    "The registries could not be built, so KazSocial will not serve.",
    "تعذر بناء السجلات، ولن يعمل KazSocial.",
)
_MIGRATIONS = _say(
    "The migrations failed, so KazSocial will not serve.",
    "فشل الترحيل، ولن يعمل KazSocial.",
)
_RULES = _say(
    "The rules were not installed, so KazSocial will not serve.",
    "لم تُثبَّت القواعد، ولن يعمل KazSocial.",
)
_WINDOW = _say(
    "A request timeout meets a stale delivery, so KazSocial will not serve.",
    "مهلة الطلب تبلغ التسليم البائد، ولن يعمل KazSocial.",
)
_LAYER = _say(
    "A network or a channel is not on its layer, so KazSocial will not serve.",
    "شبكة أو قناة ليست في طبقتها، ولن يعمل KazSocial.",
)
_SDK = _say(
    "Two modules claim one vendor SDK, so KazSocial will not serve.",
    "وحدتان تدّعيان حزمة SDK واحدة، ولن يعمل KazSocial.",
)
_NETWORK_ID = _say(
    "A network id does not end in .network, so KazSocial will not serve.",
    "معرف شبكة لا ينتهي بـ .network، ولن يعمل KazSocial.",
)
_SHAPE = _say(
    "A call does not match its port, so KazSocial will not serve.",
    "استدعاء لا يطابق منفذه، ولن يعمل KazSocial.",
)


@dataclass(frozen=True, slots=True)
class Started:
    """A start that finished. Only this object means the process may serve."""

    registries: object
    modules: tuple[object, ...]
    applied: tuple[object, ...]
    #: Network and channel adapters constructed from the installed modules.
    adapters: object | None = None


async def start(migrations: object, db: object) -> Started:
    """Build the registries, apply the migrations, then install the rules.

    A request timeout that meets the stale delivery mark refuses the start
    first. The registries come from the installed modules, including the
    ``kazsocial.modules`` entry points. ``MigrationRunner.upgrade`` runs before
    ``install_rules``. Any failed step raises ``StartRefused``. The caller
    must not serve unless this function returns.
    """
    from kazsocial.kernel import loader
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import StartRefused, install_rules_at_start
    from kazsocial.modules.storage.services.migrations import MigrationRunner

    modules = loader.find_modules()
    from kazsocial.kernel.gates import collect_port_methods, readiness_problems
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.modules.conversations.ports import NetworkPort

    try:
        problems = readiness_problems(
            modules, collect_port_methods(modules, (NetworkPort, ChannelPort)),
        )
    except Exception as exc:
        raise StartRefused(_SHAPE) from exc
    if problems:
        codes = {getattr(item, "code", "") for item in problems}
        if "request_window" in codes:
            raise StartRefused(_WINDOW) from ConfigError(problems[0])
        if "wrong_port_signature" in codes:
            raise StartRefused(_SHAPE) from ConfigError(problems[0])
        if "sdk_has_two_owners" in codes:
            found = next(p for p in problems if getattr(p, "code", "") == "sdk_has_two_owners")
            raise StartRefused(_SDK) from ConfigError(found)
        if "network_id_suffix" in codes:
            found = next(p for p in problems if getattr(p, "code", "") == "network_id_suffix")
            raise StartRefused(_NETWORK_ID) from ConfigError(found)
        raise StartRefused(_LAYER) from ConfigError(problems[0])
    try:
        registries = registries_at_start(modules)
    except ConfigError as exc:
        raise StartRefused(_REGISTRIES) from exc
    runner = MigrationRunner(migrations)
    try:
        applied = await runner.upgrade()
    except Exception as exc:
        raise StartRefused(_MIGRATIONS) from exc
    try:
        await install_rules_at_start(db, modules)
    except Exception as exc:
        raise StartRefused(_RULES) from exc
    from kazsocial.modules.runtime.services.registry import build_registry

    adapters = build_registry(tuple(modules), registries, {"database": db})
    return Started(registries, tuple(modules), tuple(applied), adapters)


async def migrate_database(
    *,
    host: str,
    port: str,
    dbname: str,
    sslmode: str,
    owner: str,
    owner_password_file: str | Path,
    app_role: str,
    app_password_file: str | Path,
) -> None:
    """The migrate step: apply the migrations as the owner, then prepare the application's role.

    The image's ``migrate`` role and ``scripts/migrate_database.py`` both run
    this. Both passwords are read from files and stay in memory. Every fault is
    a ``ConfigError`` of one bilingual line that holds neither of them.
    """
    import asyncio

    from kazsocial.composition import prepare_runtime_role
    from kazsocial.kernel.errors import ConfigError, KazSocialError
    from kazsocial.modules.storage.adapters.postgres import PostgresMigrator, connection_string

    async def password(path: str | Path) -> str:
        try:
            value = await asyncio.to_thread(Path(path).read_text, encoding="utf-8")
        except (OSError, UnicodeError):
            raise ConfigError(_say(
                f"The password file {path} cannot be read. It must be UTF-8 and readable by the "
                "user this step runs as (10001 in the image).",
                f"تعذرت قراءة ملف كلمة المرور {path}. يجب أن يكون بترميز UTF-8 وأن يقرأه مستخدم "
                "هذه الخطوة (10001 في الصورة).",
            )) from None
        value = value.strip("\r\n")
        if not value:
            raise ConfigError(_say(
                f"The password file {path} is empty.", f"ملف كلمة المرور {path} فارغ."))
        return value

    secrets = [await password(owner_password_file), await password(app_password_file)]

    class _Owner:
        """The owner's connection string, kept in memory."""

        async def reveal_connection(self, ref: str) -> str:
            del ref
            return connection_string(
                host=host, port=port, dbname=dbname, sslmode=sslmode,
                user=owner, password=secrets[0],
            )

    def refusal(message: str) -> ConfigError:
        for secret in secrets:
            message = message.replace(secret, "****")
        return ConfigError(" ".join(message.split()))

    preparing = False
    try:
        migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": _Owner()})
        # Asked first, so that a wrong address or password is said as itself.
        await migrator.fetch_text("select 1")
        await start(migrator, migrator)
        preparing = True
        await prepare_runtime_role(migrator, app_role, secrets[1])
    except KazSocialError as exc:
        said = [str(exc)]
        if isinstance(exc.__cause__, KazSocialError):
            said.append(str(exc.__cause__))
        if preparing:
            said.append(_say(
                "An installation made by an earlier init script needs "
                "deploy/postgres/upgrade-roles.sql run once, as a superuser.",
                "التثبيت الذي أنشأه سكربت تهيئة سابق يحتاج تشغيل "
                "deploy/postgres/upgrade-roles.sql مرة واحدة بصلاحية المستخدم الخارق.",
            ))
        raise refusal(" ".join(said)) from None
    except Exception as exc:
        # An unexpected error's own text may hold anything, so only its kind is told.
        raise refusal(_say(
            f"The migrate step failed ({type(exc).__name__}).",
            f"فشلت خطوة الترحيل ({type(exc).__name__}).",
        )) from None


def operate(command: str, config: dict, args: dict, ask, show) -> None:
    """The deployment's operator commands. ``api`` and ``all`` serve until stopped."""
    import asyncio
    import logging
    import signal
    import sys
    import threading

    from kazsocial.composition import commands

    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None

    def run(name: str, stop=None) -> None:
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(commands.operate(name, config, args, ask, show, stop))

    if command not in ("worker", "api", "all"):
        run(command)
        return
    # A wrong or missing database is said before anything starts.
    with asyncio.Runner(loop_factory=factory) as runner:
        runner.run(commands.check_schema(config))
        if command in ("api", "all"):
            runner.run(commands.print_setup_code(config))
    logs = asyncio.run(commands.start_logging(config))
    if command == "worker":
        try:
            run(command)
        finally:
            logs.close()
        return
    from kazsocial.adapters.server_uvicorn import serve
    from kazsocial.api.handlers import Deps
    from kazsocial.api.http import Application

    web = config.get("web", {})
    application = Application(Deps(**commands.web_parts(config)))
    stop = threading.Event()
    worker = None
    if command == "all":
        # The worker has its own loop and its own parts, beside the web service.
        def work() -> None:
            try:
                run("worker", stop)
            except Exception as exc:  # noqa: BLE001 - its own text may hold anything
                logging.getLogger("kazsocial.deployment").error(
                    "The worker stopped (%s): nothing is sent until a restart. "
                    "توقف العامل (%s): لا يُرسل شيء حتى إعادة التشغيل.",
                    type(exc).__name__, type(exc).__name__)

        worker = threading.Thread(target=work, daemon=True)
        worker.start()

    def keep_watch() -> None:
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(commands.keep_watch(config, stop))

    watcher = threading.Thread(target=keep_watch, daemon=True)
    watcher.start()
    # The server hands a stop signal back when it has shut down. Without a handler of
    # our own SIGTERM would end the process here, in the middle of the worker's send.
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        serve(
            application, host=web.get("listen_host", "127.0.0.1"),
            port=int(web.get("listen_port", 8080)), certfile=web.get("certificate_file"),
            keyfile=web.get("certificate_key_file"))
    finally:
        stop.set()
        if worker is not None:
            worker.join(timeout=90)
        watcher.join(timeout=10)
        logs.close()
