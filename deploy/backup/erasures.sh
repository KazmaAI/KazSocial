#!/bin/sh
# Write the erasure list: what was forgotten and what a network deleted, as ids and keyed hashes,
# never words. Run it on a schedule and keep the newest list apart from the backups.
#
#   deploy/backup/erasures.sh <folder>
set -eu
. "$(dirname "$0")/common.sh"

out=${1:?folder for the erasure list}
mkdir -p "$out"
# Taken before the reads, so the list never claims to be newer than it is.
now=$(date -u +%s)
pg "" -c "copy (select tenant_id, account_id, external_id, subject, kind, network_at, platform_at,
    lifted_at from conv_network_deletions) to stdout with (format csv)" > "$out/deletions.csv.part"
pg "" -c "copy (select tenant_id, subject_kind, subject_hash, keys, forms, scope, person_id, reason,
    created_at from forget_ledger) to stdout with (format csv)" > "$out/ledger.csv.part"
mv "$out/deletions.csv.part" "$out/deletions.csv"
mv "$out/ledger.csv.part" "$out/ledger.csv"
echo "$now" > "$out/taken_at"
