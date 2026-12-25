#!/bin/sh
# Back up the database and the uploaded files, both encrypted with the backup key, with their
# checksums and the erasure list of the same moment, in a new folder.
#
#   deploy/backup/backup.sh [folder]
#
# Then keep running erasures.sh on a schedule and keep its newest list apart from the backups: a
# restore needs it to erase again what was erased after the backup.
set -eu
. "$(dirname "$0")/common.sh"

need_backup_key
root=${1:-$compose/backups}
mkdir -p "$root"
root=$(cd "$root" && pwd)
out="$root/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$out"
started=$(date -u +%s)
echo "$started" > "$out/taken_at"
# A failure on the left of a pipe is not seen by "set -e": it is marked in a file.
{ dc exec -T postgres sh -c 'exec pg_dump -U postgres --format=custom "$POSTGRES_DB"' \
    || touch "$out/failed"; } | seal "$out/database.dump.enc"
[ ! -e "$out/failed" ] || fail "the dump failed" "فشل نسخ قاعدة البيانات"
{ files_run 'cd /var/lib/kazsocial; mkdir -p objects; exec tar -cf - objects' \
    || touch "$out/failed"; } | seal "$out/files.tar.enc"
[ ! -e "$out/failed" ] || fail "the files could not be copied" "تعذّر نسخ الملفات"
sh "$here/erasures.sh" "$out/erasures"
(cd "$out" && sha256sum database.dump.enc files.tar.enc taken_at > SHA256SUMS)
size=$(wc -c < "$out/database.dump.enc" | tr -d ' ')
checksum=$(cut -d ' ' -f 1 "$out/SHA256SUMS" | head -n 1)

echo "insert into backup_runs (id, tenant_id, kind, status, started_at, finished_at, size_bytes,
    target, checksum, initiated_by_kind)
  select gen_random_uuid(), id, 'postgres_dump', 'succeeded', to_timestamp(:started), now(),
    :size, :'target', :'checksum', 'system' from tenants;" \
    | pg "" -v started="$started" -v size="$size" -v target="$out" -v checksum="$checksum" -f -

echo "Backup written to $out"
key_notice
