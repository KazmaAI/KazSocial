#!/bin/sh
# Check a backup folder: its checksums, and that the dump can be listed. A restore drill is the
# full check.
#
#   deploy/backup/check.sh <backup folder>
set -eu
. "$(dirname "$0")/common.sh"

backup=$(cd "${1:?backup folder}" && pwd)
(cd "$backup" && sha256sum -c SHA256SUMS) || fail "a checksum does not match" "المجموع الاختباري لا يطابق"
dc exec -T postgres pg_restore --list < "$backup/database.dump" > /dev/null \
    || fail "the dump cannot be read" "تعذرت قراءة النسخة"
echo "The backup is readable. النسخة سليمة وقابلة للقراءة."
key_notice
