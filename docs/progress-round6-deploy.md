# Round 6: the image installs itself, and its migrate role runs

Branch `r6-deploy`. The tests are `tests/test_round6_deploy.py`.

## What was wrong

- The image did not build: it installed the package with `--no-index` and no
  runtime packages.
- `main` in `src/kazsocial/config/deployment.py` was a stub, so the compose
  migrate service and the Helm job stopped at once. An operator ran
  `scripts/migrate_database.py` from a checkout.

## What holds now

- `requirements.lock` pins every runtime package with hashes, for Linux and
  Python 3.12. The command that makes it is in the `Dockerfile`. The final
  image mounts the wheels instead of copying them.
- The migrate step is `kazsocial.migrate_database`. The script and the image's
  `migrate` role both call it. It reads both passwords from files, prints one
  bilingual line, and exits nonzero with one on a fault.
- `kazsocial.config` may not import the composition, so the step is declared as
  the entry point `kazsocial.deployment` in `pyproject.toml`, and `main` loads
  it from there. A source tree that is not installed says so.
- The role reads `KAZSOCIAL_DATABASE__HOST`, `PORT`, `NAME`, `SSLMODE`,
  `USER` (the owner), `PASSWORD_FILE`, `APP_USER` and `APP_PASSWORD_FILE`. It
  reads no other settings: `config.env` is still a stub.
- Every other role prints that it is not wired and exits nonzero.
- `deploy.container_image` and `deploy.roles.migrate` are wired. The other
  `deploy.roles.*` options, `deploy.compose` and `deploy.helm` are not.
- Compose runs the migrate service first. Its Postgres is healthy only when it
  answers over TCP, so the step cannot start during the init script.
- The Helm job is a `pre-install,pre-upgrade` hook. It mounts the owner's and
  the application's password Secrets, and takes `database.sslRootCertSecret`
  for a server whose certificate a private authority signed.

## An existing installation

A database made by an earlier `deploy/postgres/init/01-roles.sh` needs
`deploy/postgres/upgrade-roles.sql` run once as a superuser. The step's refusal
says so, and `deploy/compose/docker-compose.yml` gives the command.

## Still open

- api, worker, scheduler, dispatcher, all, backup, restore and restore-drill
  do not run. Under compose and Helm their containers restart and say so.
- The build tool (`hatchling`) is not pinned with a hash. It runs only in the
  build stage.
- Compose gives the secret files the host's owner and mode, so they must be
  readable by the users 999 and 10001.
- Preparing the application's role sends its password in an `alter role`
  statement. A Postgres server set to log statements would log it.
- `deploy/helm/kazsocial` was rendered in the tests, not installed on a
  cluster.
