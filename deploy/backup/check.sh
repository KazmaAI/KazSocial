#!/bin/sh
# Check a backup folder: its checksums, and that the key opens the dump and the files. A restore drill is the
# full check.
#
#   deploy/backup/check.sh <backup folder>
set -eu
. "$(dirname "$0")/common.sh"

backup=$(cd "${1:?backup folder}" && pwd)
need_backup_key
(cd "$backup" && sha256sum -c SHA256SUMS) || fail "a checksum does not match" "المجموع الاختباري لا يطابق"
for part in database.dump.enc files.tar.enc; do
    unseal "$backup/$part" > /dev/null || fail "$part does not open with this key" "تعذّر فتح النسخة بهذا المفتاح"
done
unseal "$backup/database.dump.enc" | dc exec -T postgres pg_restore --list > /dev/null \
    || fail "the dump cannot be read" "تعذرت قراءة النسخة"
unseal "$backup/files.tar.enc" | tar -tf - > /dev/null \
    || fail "the files cannot be read" "تعذرت قراءة الملفات"
echo "The backup is readable. النسخة سليمة وقابلة للقراءة."
key_notice
