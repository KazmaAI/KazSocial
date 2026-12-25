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

fail() {
    echo "FAILED: $1" >&2
    echo "فشلت العملية: $2" >&2
    exit 1
}

key_notice() {
    echo "The vault's master key is NOT in this backup. Keep secrets/kazsocial_master_key apart and safe:"
    echo "without it, no stored credential in a restored database can be read."
    echo "المفتاح الرئيسي ليس ضمن هذه النسخة. احفظه منفصلاً في مكان آمن:"
    echo "من دونه لا يمكن قراءة أي بيانات اعتماد محفوظة بعد الاستعادة."
}
