#!/bin/sh
# Restore a snapshot into a database, through the "restore" role (kazsocial.db.backup.BackupRunner).
# The forget ledger is replayed after the restore, so nothing forgotten comes back.
#
#   deploy/backup/restore.sh <snapshot> <target database>
set -eu
snapshot="${1:?snapshot reference}"
database="${2:?target database}"
cd "$(dirname "$0")/../compose"
exec docker compose run --rm --no-deps worker restore --snapshot "$snapshot" --target-database "$database"
