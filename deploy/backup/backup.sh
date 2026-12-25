#!/bin/sh
# Back up the database: a custom-format dump, its checksums, and the erasure list of the same
# moment, in a new folder. Uploaded files (the object store) are not in it.
#
#   deploy/backup/backup.sh [folder]
#
# Then keep running erasures.sh on a schedule and keep its newest list apart from the backups: a
# restore needs it to erase again what was erased after the backup.
set -eu
. "$(dirname "$0")/common.sh"

root=${1:-$compose/backups}
mkdir -p "$root"
root=$(cd "$root" && pwd)
out="$root/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$out"
started=$(date -u +%s)
echo "$started" > "$out/taken_at"
dc exec -T postgres sh -c 'exec pg_dump -U postgres --format=custom "$POSTGRES_DB"' \
    > "$out/database.dump.part"
[ -s "$out/database.dump.part" ] || fail "the dump is empty" "ملف النسخة فارغ"
mv "$out/database.dump.part" "$out/database.dump"
sh "$here/erasures.sh" "$out/erasures"
(cd "$out" && sha256sum database.dump taken_at > SHA256SUMS)
size=$(wc -c < "$out/database.dump" | tr -d ' ')
checksum=$(cut -d ' ' -f 1 "$out/SHA256SUMS" | head -n 1)

echo "insert into backup_runs (id, tenant_id, kind, status, started_at, finished_at, size_bytes,
    target, checksum, initiated_by_kind)
  select gen_random_uuid(), id, 'postgres_dump', 'succeeded', to_timestamp(:started), now(),
    :size, :'target', :'checksum', 'system' from tenants;" \
    | pg "" -v started="$started" -v size="$size" -v target="$out" -v checksum="$checksum" -f -

echo "Backup written to $out"
echo "Uploaded files are not included. الملفات المرفوعة غير مشمولة في هذه النسخة."
key_notice
