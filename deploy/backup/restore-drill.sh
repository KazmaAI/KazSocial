#!/bin/sh
# The restore drill: restore into a scratch database by the same steps as a real restore, check it,
# and drop it. A backup that was never restored is not trusted.
#
#   deploy/backup/restore-drill.sh <backup folder> <newest erasure list>
set -eu
. "$(dirname "$0")/common.sh"

backup=$(cd "${1:?backup folder}" && pwd)
erasures=$(cd "${2:?newest erasure list}" && pwd)
db="kazsocial_drill_$(date -u +%Y%m%d%H%M%S)"
status=failed

finish() {
    pg "" -c "drop database if exists $db" || true
    echo "insert into backup_runs (id, tenant_id, kind, status, finished_at, target,
        initiated_by_kind)
      select gen_random_uuid(), id, 'restore_drill', :'status', now(), :'target', 'system'
      from tenants;" | pg "" -v status="$status" -v target="$backup" -f - || true
    [ "$status" = succeeded ] || echo "The drill FAILED. فشل تمرين الاستعادة." >&2
}
trap finish EXIT

# The drill leaves the uploaded files in use alone; check.sh has read the backed-up ones.
KAZSOCIAL_FILES=skip sh "$here/restore.sh" "$backup" "$erasures" "$db"
applied=$(pg "$db" -At -c "select count(*) from schema_migrations")
[ "$applied" -gt 0 ] || fail "no migration is recorded" "لا يوجد سجل ترحيلات"
organisations=$(pg "$db" -At -c "select count(*) from tenants")
[ "$organisations" -gt 0 ] || fail "no organisation was restored" "لم تُستعد أي جهة"
status=succeeded
echo "The drill passed. نجح تمرين الاستعادة."
