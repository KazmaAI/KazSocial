"""Round 6: the container image installs itself and its migrate role is real.

The image is built from the shipped Dockerfile, the database is made by the
shipped compose file and init script, and the migrate role runs in containers.
These tests need Docker with compose, and Helm. A missing tool is a failure.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path
from uuid import uuid4

import pytest

from kazsocial.config import deployment

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "deploy" / "compose" / "docker-compose.yml"
CHART = ROOT / "deploy" / "helm" / "kazsocial"

#: Made-up passwords, with a space and quotes, which a connection string must carry.
PASSWORDS = {
    "postgres_password": "made-up-super",
    "kazsocial_owner_db_password": "made up 'owner' pw",
    "kazsocial_app_db_password": "made up 'app' pw",
    "kazsocial_dispatcher_db_password": "made-up-dispatcher",
    "kazsocial_master_key": "made-up-master-key",
}


def _arabic(text: str) -> bool:
    return any("\u0600" <= letter <= "\u06ff" for letter in text)


def _run(*args: str, env: dict[str, str] | None = None, timeout: float = 420) -> subprocess.CompletedProcess:
    return subprocess.run(
        list(args), capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, check=False, timeout=timeout,
    )


def _ok(done: subprocess.CompletedProcess) -> str:
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    return done.stdout


# -- the entry point, without a container ----------------------------------------

@pytest.mark.parametrize("role, option", [
    ("api", "deploy.roles.api"), ("worker", "deploy.roles.worker"),
    ("scheduler", "deploy.roles.scheduler"), ("dispatcher", "deploy.roles.dispatcher"),
    ("backup", "deploy.backup.postgres"), ("restore", "deploy.restore"),
    ("restore-drill", "deploy.restore_drill"), ("all", "all"),
])
def test_every_other_role_refuses_as_not_wired(role, option, caplog) -> None:
    assert deployment.main([role]) != 0
    (record,) = caplog.records
    said = record.getMessage()
    assert record.levelno == logging.ERROR
    assert "not wired" in said and option in said and _arabic(said)


def test_an_argument_is_refused_and_not_repeated(caplog) -> None:
    for argv in (["migrate", "made-up-secret"], ["made-up-secret"], []):
        caplog.clear()
        assert deployment.main(argv) != 0
        assert "made-up-secret" not in caplog.text and _arabic(caplog.text)


def test_migrate_without_a_password_file_says_so(monkeypatch, caplog) -> None:
    for name in list(os.environ):
        if name.startswith("KAZSOCIAL_"):
            monkeypatch.delenv(name)
    assert deployment.main(["migrate"]) != 0
    said = caplog.text
    assert "KAZSOCIAL_DATABASE__PASSWORD_FILE" in said and _arabic(said)


def test_every_dependency_is_locked_with_hashes() -> None:
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for requirement in declared["project"]["dependencies"]:
        assert re.search(rf"(?m)^{re.escape(requirement)}\b.*\\\n\s+--hash=sha256:", lock), requirement
    pins = re.findall(r"(?m)^[a-z0-9][^\n]*$", lock)
    assert pins and all("==" in pin and pin.endswith("\\") for pin in pins), pins


# -- the compose file and the chart ----------------------------------------------

def test_the_compose_file_parses() -> None:
    _ok(_run("docker", "compose", "-f", str(COMPOSE), "config", "-q"))


def _render(*sets: str) -> str:
    assert shutil.which("helm"), "helm is not on this machine, so the chart was not rendered"
    return _ok(_run("helm", "template", "made", str(CHART), *[part for item in sets
                                                              for part in ("--set", item)]))


def _job(rendered: str) -> str:
    jobs = [part for part in rendered.split("\n---") if "kind: Job" in part]
    assert len(jobs) == 1
    return jobs[0]


def test_the_chart_runs_the_migrate_job_before_anything_serves() -> None:
    job = _job(_render())
    assert "helm.sh/hook: pre-install,pre-upgrade" in job
    assert 'args: ["migrate"]' in job
    for wanted in ("KAZSOCIAL_DATABASE__APP_PASSWORD_FILE", "KAZSOCIAL_DATABASE__SSLMODE",
                   "KAZSOCIAL_DATABASE__PORT", "kazsocial-db-owner", "kazsocial-db-app"):
        assert wanted in job, wanted
    assert "PGSSLROOTCERT" not in job
    with_ca = _job(_render("database.sslRootCertSecret=made-ca"))
    assert "PGSSLROOTCERT" in with_ca and "made-ca" in with_ca


# -- the image, the init script and the migrate role -----------------------------

@pytest.fixture(scope="module")
def image():
    tag = f"kazsocial-r6:{uuid4().hex[:8]}"
    _ok(_run("docker", "build", "--quiet", "--tag", tag, str(ROOT), timeout=600))
    try:
        yield tag
    finally:
        _run("docker", "image", "rm", "-f", tag)


class _Install:
    """One compose installation, from a copy of the shipped deploy files."""

    def __init__(self, folder: Path, image: str) -> None:
        shutil.copytree(ROOT / "deploy", folder / "deploy")
        self.file = folder / "deploy" / "compose" / "docker-compose.yml"
        self.secrets = self.file.parent / "secrets"
        self.secrets.mkdir()
        self.secrets.chmod(0o755)
        for name, value in PASSWORDS.items():
            self.secret(name, value)
        self.project = f"kazsocial-r6-{uuid4().hex[:8]}"
        self.env = dict(os.environ, KAZSOCIAL_IMAGE=image, KAZSOCIAL_PORT="127.0.0.1:0")

    def secret(self, name: str, value: str) -> None:
        path = self.secrets / name
        path.write_text(value + "\n", encoding="utf-8")
        path.chmod(0o644)

    def compose(self, *args: str) -> subprocess.CompletedProcess:
        return _run("docker", "compose", "-p", self.project, "-f", str(self.file), *args, env=self.env)

    def migrate(self) -> subprocess.CompletedProcess:
        return self.compose("run", "--rm", "-T", "migrate")

    def sql(self, statement: str) -> str:
        return _ok(self.compose(
            "exec", "-T", "postgres", "psql", "-v", "ON_ERROR_STOP=1", "-At",
            "-U", "postgres", "-d", "kazsocial", "-c", statement)).strip()

    def as_app(self, statement: str) -> subprocess.CompletedProcess:
        return self.compose(
            "exec", "-T", "-e", f"PGPASSWORD={PASSWORDS['kazsocial_app_db_password']}", "postgres",
            "psql", "-h", "127.0.0.1", "-At", "-U", "kazsocial_app", "-d", "kazsocial", "-c", statement)

    def snapshot(self) -> tuple[str, ...]:
        dump = _ok(self.compose("exec", "-T", "postgres", "pg_dump", "-U", "postgres",
                                "--schema-only", "kazsocial"))
        schema = "\n".join(line for line in dump.splitlines()
                           if not line.startswith(("\\restrict", "\\unrestrict")))
        counts = self.sql(
            "select string_agg(c.relname || '=' || (xpath('/row/n/text()', query_to_xml("
            "format('select count(*) as n from %I', c.relname), false, true, '')))[1]::text, ',' "
            "order by c.relname) from pg_class c where c.relkind = 'r' "
            "and c.relnamespace = 'public'::regnamespace")
        return (schema, counts, self.sql("select * from schema_migrations order by source, version"),
                self.sql("select rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls "
                         "from pg_roles where rolname like 'kazsocial%' order by 1"))


def _no_password(done: subprocess.CompletedProcess, *more: str) -> None:
    for value in (*PASSWORDS.values(), *more):
        assert value not in done.stdout + done.stderr


#: Every table whose rights differ from the supported ones: all four on an
#: organisation's table, reading only on a shared one, nothing on the owner's.
_WRONG_RIGHTS = """
select coalesce(string_agg(c.relname || ':' || p.right_name, ',' order by 1), '')
from pg_class c
cross join unnest(array['select', 'insert', 'update', 'delete', 'truncate', 'references', 'trigger'])
    as p(right_name)
where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p')
  and has_table_privilege('kazsocial_app', c.oid, p.right_name) <> (
    c.relname not in ('users', 'user_identities', 'user_credentials', 'user_sessions')
    and (p.right_name = 'select' or p.right_name in ('insert', 'update', 'delete') and exists (
        select 1 from pg_attribute a where a.attrelid = c.oid and a.attname = 'tenant_id'
        and not a.attisdropped)))
"""


def _supported_rights(install: _Install) -> None:
    assert install.sql(_WRONG_RIGHTS) == ""
    assert install.sql(
        "select rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles "
        "where rolname = 'kazsocial_app'") == "t|f|f|f|f"
    assert install.sql("select count(*) from pg_default_acl") == "0"
    assert install.sql("select count(*) from pg_class where relname = 'workspaces'") == "1"
    # The application reads an organisation's table only once it names the organisation.
    _ok(install.as_app("set kazsocial.tenant_id = '00000000-0000-0000-0000-000000000000'; "
                       "select 1 from workspaces"))
    refused = install.as_app("select 1 from users")
    assert refused.returncode != 0 and "permission denied" in refused.stderr


@pytest.fixture()
def install(tmp_path: Path, image: str):
    made = _Install(tmp_path, image)
    try:
        yield made
    finally:
        made.compose("down", "-v", "--remove-orphans")


def test_the_image_runs_as_its_own_user_with_its_dependencies(image) -> None:
    assert _ok(_run("docker", "run", "--rm", "--entrypoint", "id", image, "-u")).strip() == "10001"
    _ok(_run("docker", "run", "--rm", "--entrypoint", "python", image, "-m", "pip", "check"))
    _ok(_run("docker", "run", "--rm", "--entrypoint", "python", image, "-c",
             "import cryptography, httpx, psycopg; psycopg.pq.version()"))
    _ok(_run("docker", "run", "--rm", "--entrypoint", "sh", image, "-c",
             "test ! -e /wheels && ! command -v gcc"))


def test_a_new_installation_then_a_second_run_that_changes_nothing(install) -> None:
    first = install.migrate()
    _ok(first)
    lines = [line for line in first.stdout.splitlines() if line.strip()]
    assert len(lines) == 1 and "Migrated" in lines[0] and _arabic(lines[0]), first.stdout
    _no_password(first)
    _supported_rights(install)
    before = install.snapshot()
    second = install.migrate()
    _ok(second)
    assert install.snapshot() == before
    _supported_rights(install)

    # Compose starts what serves only after the step, and each says it is not wired.
    _ok(install.compose("up", "-d", "api"))
    for attempt in range(60):
        logs = install.compose("logs", "api").stdout
        if "deploy.roles.api" in logs:
            break
        assert attempt < 59, logs
        time.sleep(1)


def test_a_wrong_password_stops_everything_and_shows_no_secret(install) -> None:
    _ok(install.migrate())
    install.secret("kazsocial_owner_db_password", "made-up-wrong-password")
    done = install.migrate()
    assert done.returncode != 0
    said = done.stdout + done.stderr
    # Our own words: the driver's may quote pieces of the password (round 6b, isolation-2).
    assert "refused the role or its password" in said and _arabic(said)
    assert "Traceback" not in said
    _no_password(done, "made-up-wrong-password")

    up = install.compose("up", "-d", "api", "worker", "scheduler", "dispatcher")
    assert up.returncode != 0
    running = _ok(install.compose("ps", "--services", "--status", "running",
                                  "--status", "restarting")).split()
    assert running == ["postgres"]


def test_an_older_installation_is_told_what_to_run_and_then_upgrades(install) -> None:
    _ok(install.migrate())
    # What the earlier init script left: the owner without CREATEROLE, and default grants.
    for statement in (
        "alter role kazsocial_owner nocreaterole",
        "revoke kazsocial_app from kazsocial_owner",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant select, insert, update, delete on tables to kazsocial_app",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant usage, select on sequences to kazsocial_app",
        "alter default privileges for role kazsocial_owner in schema public "
        "grant execute on functions to kazsocial_app",
        "grant select, insert, update, delete on users to kazsocial_app",
    ):
        install.sql(statement)
    refused = install.migrate()
    assert refused.returncode != 0 and "upgrade-roles.sql" in refused.stderr
    assert _arabic(refused.stderr)
    _no_password(refused)
    script = (ROOT / "deploy" / "postgres" / "upgrade-roles.sql").read_text(encoding="utf-8")
    done = subprocess.run(
        ["docker", "compose", "-p", install.project, "-f", str(install.file), "exec", "-T", "postgres",
         "psql", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "kazsocial"],
        input=script, capture_output=True, text=True, encoding="utf-8", env=install.env,
        check=False, timeout=120)
    _ok(done)
    _ok(install.migrate())
    _supported_rights(install)


def test_the_charts_job_settings_migrate_a_database(install, image) -> None:
    job = _job(_render("database.sslmode=disable"))
    settings = dict(re.findall(r'- name: (KAZSOCIAL_\w+)\n\s+value: "?([^"\n]*)"?', job))
    assert settings["KAZSOCIAL_DATABASE__HOST"] == "postgres"
    _ok(install.compose("up", "-d", "--wait", "postgres"))
    mounted = []
    for name, source in (("db_password", "kazsocial_owner_db_password"),
                         ("app_db_password", "kazsocial_app_db_password")):
        mounted += ["-v", f"{install.secrets / source}:/run/secrets/kazsocial/{name}:ro"]
    env = [part for key, value in settings.items() for part in ("-e", f"{key}={value}")]
    done = _run("docker", "run", "--rm", "--network", f"{install.project}_default", "--read-only",
                "--cap-drop", "ALL", "--user", "10001:10001", *env, *mounted, image, "migrate")
    _ok(done)
    _no_password(done)
    _supported_rights(install)
