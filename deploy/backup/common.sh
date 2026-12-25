#!/bin/sh
# Shared by the backup scripts. Sourced, not run.
umask 077
here=$(cd "$(dirname "$0")" && pwd)
compose="$here/../compose"

dc() { (cd "$compose" && docker compose "$@"); }

# psql as the database superuser inside the postgres container. The first argument is the database,
# or "" for the one in use. The rest are psql's own.
pg() {
    dc exec -T postgres sh -c \
        'db=$1; shift; exec psql -U postgres -v ON_ERROR_STOP=1 -d "${db:-$POSTGRES_DB}" "$@"' sh "$@"
}

# A shell inside the application's image, where the uploaded files are. The argument is a script.
files_run() {
    dc run --rm --no-deps -T --entrypoint sh worker -eu -c "$1"
}

# The backup's own key: the dump and the files are encrypted with it. Keep it apart from them.
backup_key=${KAZSOCIAL_BACKUP_KEY_FILE:-$compose/secrets/kazsocial_backup_key}

need_backup_key() {
    [ -s "$backup_key" ] || fail "no backup key: openssl rand -hex 32 > $backup_key" \
        "لا يوجد مفتاح للنسخ الاحتياطي: أنشئه بالأمر المذكور أعلاه"
}

# Encrypt standard input into a file, and decrypt a file to standard output.
seal() {
    openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass "file:$backup_key" -out "$1"
}
unseal() {
    openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass "file:$backup_key" -in "$1"
}

fail() {
    echo "FAILED: $1" >&2
    echo "فشلت العملية: $2" >&2
    exit 1
}

key_notice() {
    echo "The vault's master key is NOT in this backup. Keep secrets/kazsocial_master_key apart and safe:"
    echo "without it, no stored credential in a restored database can be read."
    echo "The backup key is not in it either: without it the backup cannot be opened."
    echo "مفتاح النسخ الاحتياطي ليس فيها أيضاً: من دونه لا يمكن فتح النسخة."
    echo "المفتاح الرئيسي ليس ضمن هذه النسخة. احفظه منفصلاً في مكان آمن:"
    echo "من دونه لا يمكن قراءة أي بيانات اعتماد محفوظة بعد الاستعادة."
}
