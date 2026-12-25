#!/bin/sh
# Upgrade a Compose install: back up, migrate with the new image, then replace replicas one role at a
# time. Migrations are forward only and written so the previous version keeps working during the roll.
#
#   deploy/upgrade/upgrade.sh kazsocial:0.2.0
#
# Afterwards set KAZSOCIAL_IMAGE in deploy/compose/.env to the new tag, or the next "up" goes back.
# An install made by an earlier 01-roles.sh runs deploy/postgres/upgrade-roles.sql once first.
set -eu
image="${1:?new image tag}"
here="$(dirname "$0")"

"$here/../backup/backup.sh"
cd "$here/../compose"
export KAZSOCIAL_IMAGE="$image"
docker compose run --rm migrate
for role in worker api; do
  docker compose up -d --no-deps "$role"
done
docker compose ps
