#!/bin/sh
# Back up the install: a Postgres dump, the object store and an encrypted restic snapshot, recorded
# in backup_runs. The work is done by kazsocial.db.backup.BackupRunner through the "backup" role; this
# script only runs it. Schedule it (cron, a systemd timer or a Kubernetes CronJob), and schedule
# restore-drill.sh too: a backup that was never restored is not trusted.
set -eu
cd "$(dirname "$0")/../compose"
exec docker compose run --rm --no-deps worker backup "$@"
