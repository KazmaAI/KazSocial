#!/bin/sh
# The restore drill: restore the latest snapshot into a scratch database, check it (every table, the
# audit chain, row counts) and drop it. A failure raises restore_drill.failed.
set -eu
cd "$(dirname "$0")/../compose"
exec docker compose run --rm --no-deps worker restore-drill "$@"
