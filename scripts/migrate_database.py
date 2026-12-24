"""The migrate step: apply the migrations as the owner, then prepare the application's role.

Run it after every install and upgrade, from a KazSocial checkout that can reach
the database:

    python scripts/migrate_database.py --host 127.0.0.1 \
        --owner-password-file secrets/kazsocial_owner_db_password \
        --app-password-file secrets/kazsocial_app_db_password

It applies the pending migrations and the rules, then creates or updates the
role the runtime connects as (``kazsocial.composition.prepare_runtime_role``).
Both passwords are read from files. Set ``--sslmode`` for a database on another
machine.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from kazsocial import start
from kazsocial.composition import prepare_runtime_role
from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.storage.adapters.postgres import PostgresMigrator


class _Owner:
    """The owner's connection string, kept in memory."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    async def reveal_connection(self, ref: str) -> str:
        del ref
        return self._dsn


def _password(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip("\r\n")


async def migrate(dsn: str, app_role: str, app_password: str) -> None:
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": _Owner(dsn)})
    await start(migrator, migrator)
    await prepare_runtime_role(migrator, app_role, app_password)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", default="5432")
    parser.add_argument("--dbname", default="kazsocial")
    parser.add_argument("--sslmode", default="prefer")
    parser.add_argument("--owner", default="kazsocial_owner")
    parser.add_argument("--owner-password-file", type=Path, required=True)
    parser.add_argument("--app-role", default="kazsocial_app")
    parser.add_argument("--app-password-file", type=Path, required=True)
    args = parser.parse_args(argv)
    from psycopg.conninfo import make_conninfo

    dsn = make_conninfo(
        host=args.host, port=args.port, dbname=args.dbname, sslmode=args.sslmode,
        user=args.owner, password=_password(args.owner_password_file),
    )
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        with asyncio.Runner(loop_factory=factory) as runner:
            runner.run(migrate(dsn, args.app_role, _password(args.app_password_file)))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Migrated, and the application's role is prepared. تم الترحيل، ودور التطبيق جاهز.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
