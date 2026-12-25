#!/bin/sh
# Restore a backup into an empty database, erase again what was erased since, and only then open it.
#
#   deploy/backup/restore.sh <backup folder> <newest erasure list> <new database name>
#
# The database stays closed to the application until every step has succeeded. It opens with the stop
# switch engaged. What you see: one line per table that lost or emptied rows again, the count of
# files put back, then "Restored into". After any failure it says the database is still closed; fix
# the cause, drop that database and run again. Uploaded files are put back only where one is missing
# and the erasure list names it with the same content; KAZSOCIAL_FILES=skip leaves files alone. Then set
# POSTGRES_DB in .env, and name under [database] in config/kazsocial.toml, to it and run "docker compose up -d".
set -eu
. "$(dirname "$0")/common.sh"

backup=$(cd "${1:?backup folder}" && pwd)
erasures=$(cd "${2:?newest erasure list}" && pwd)
db=${3:?new database name}
case $db in *[!a-z0-9_]* | [!a-z]*) fail "use a-z, 0-9 and _ in the name" "اسم قاعدة بيانات غير صالح" ;; esac

closed() {
    [ "$?" = 0 ] || echo "NOT restored: $db stays closed. لم تكتمل الاستعادة وتبقى القاعدة مغلقة." >&2
}
trap closed EXIT

sh "$here/check.sh" "$backup"
[ "$(cat "$erasures/taken_at")" -ge "$(cat "$backup/taken_at")" ] \
    || fail "the erasure list is older than the backup" "قائمة المحو أقدم من النسخة الاحتياطية"
live=$(pg "" -At -c "select current_database()")
[ "$db" != "$live" ] || fail "that is the database in use" "هذه قاعدة البيانات المستخدمة حالياً"

found=$(pg "" -At -c "select count(*) from pg_database where datname = '$db'")
[ "$found" != 0 ] || pg "" -c "create database $db owner kazsocial_owner"
tables=$(pg "$db" -At -c "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p')")
[ "$tables" = 0 ] || fail "the database is not empty" "قاعدة البيانات ليست فارغة"

pg "" -c "revoke connect on database $db from public"
unseal "$backup/database.dump.enc" \
    | dc exec -T postgres sh -c 'exec pg_restore -U postgres --exit-on-error -d "$1"' sh "$db"

dc exec -T postgres rm -rf /tmp/kazsocial-erasures
dc cp "$erasures" postgres:/tmp/kazsocial-erasures
pg "$db" -f - < "$here/replay.sql"
pg "$db" -f - < "$here/stop.sql"
dc exec -T postgres rm -rf /tmp/kazsocial-erasures

pending=$(pg "$db" -At -c "select count(*) from forget_ledger where applied_at is null")
if [ "$pending" != 0 ]; then
    dc run --rm --no-deps -e KAZSOCIAL_DATABASE__NAME="$db" operator restore-forgets \
        || fail "forgotten data is not erased again; the database stays closed" \
            "لم يُعد محو البيانات المنسية؛ تبقى قاعدة البيانات مغلقة"
fi

if [ "${KAZSOCIAL_FILES:-restore}" != skip ]; then
    # Unpacked apart, then only what the list names is moved in: an erased file is not restored.
    unseal "$backup/files.tar.enc" | files_run 'cd /var/lib/kazsocial; rm -rf .restore
        mkdir .restore; tar -xf - -C .restore'
    files_run 'cd /var/lib/kazsocial; put=0
        while read -r sum path; do
            [ -f ".restore/$path" ] && [ ! -e "$path" ] || continue
            [ "$(sha256sum < ".restore/$path" | cut -d " " -f 1)" = "$sum" ] || continue
            mkdir -p "$(dirname "$path")"; mv ".restore/$path" "$path"; put=$((put + 1))
        done
        rm -rf .restore
        echo "$put files put back. أُعيدت الملفات: $put"' < "$erasures/files.sha256"
fi

echo "insert into backup_runs (id, tenant_id, kind, status, finished_at, target,
    initiated_by_kind)
  select gen_random_uuid(), id, 'restore', 'succeeded', now(), :'target', 'system'
  from tenants;" | pg "$db" -v target="$backup" -f -

pg "" -c "grant connect on database $db to public, kazsocial_owner, kazsocial_dispatcher"
echo "Restored into $db, stopped. استعيدت إلى $db وكل الإرسال موقوف."
echo "Set POSTGRES_DB in .env and database.name in kazsocial.toml to $db. اضبط اسم القاعدة في الملفين على $db."
key_notice
