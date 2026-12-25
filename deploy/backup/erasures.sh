#!/bin/sh
# Write the erasure list: the rows and uploaded files that still exist, what was forgotten, what a
# network deleted and which consents were withdrawn. Ids, digests and state words only, never what
# anyone wrote. Run it on a schedule and keep the newest list apart from the backups; keep some
# dated ones too: undoing a mistaken deletion needs a list taken before it.
#
#   deploy/backup/erasures.sh <folder>
set -eu
. "$(dirname "$0")/common.sh"

out=${1:?folder for the erasure list}
mkdir -p "$out"
# Taken before the reads, so the list never claims to be newer than it is.
now=$(date -u +%s)
pg "" -q -f - < "$here/erasures.sql" > "$out/rows.csv.part"
files_run 'cd /var/lib/kazsocial; mkdir -p objects
    find objects -type f ! -name ".new-*" -exec sha256sum {} +' > "$out/files.sha256.part"
pg "" -c "copy (select id, tenant_id, subject_kind, subject_key_hash, purpose, method,
    recorded_at, withdrawn_at from consent_records where not granted) to stdout with (format csv)" \
    > "$out/consents.csv.part"
pg "" -c "copy (select tenant_id, account_id, external_id, subject, kind, network_at, platform_at,
    lifted_at from conv_network_deletions) to stdout with (format csv)" > "$out/deletions.csv.part"
pg "" -c "copy (select tenant_id, subject_kind, subject_hash, keys, forms, scope, person_id, reason,
    created_at, applied_at from forget_ledger) to stdout with (format csv)" > "$out/ledger.csv.part"
mv "$out/deletions.csv.part" "$out/deletions.csv"
mv "$out/ledger.csv.part" "$out/ledger.csv"
mv "$out/consents.csv.part" "$out/consents.csv"
mv "$out/rows.csv.part" "$out/rows.csv"
mv "$out/files.sha256.part" "$out/files.sha256"
echo "$now" > "$out/taken_at"
