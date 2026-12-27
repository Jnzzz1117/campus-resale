#!/bin/sh
set -eu
export LC_ALL=C

if [ "$#" -ne 4 ] || [ "$3" != "--confirm" ] || [ "$4" != "$2" ]; then
    echo "Usage: restore_mysql.sh BACKUP_NAME TARGET_DB --confirm TARGET_DB" >&2
    exit 2
fi
name=$1
database=$2
case "$name" in ""|*[!a-zA-Z0-9_-]*) echo "Invalid backup name" >&2; exit 2 ;; esac
case "$database" in ""|*[!a-zA-Z0-9_]*) echo "Invalid target database" >&2; exit 2 ;; esac
case "$database" in mysql|information_schema|performance_schema|sys)
    echo "A system database is not a restore target" >&2; exit 2 ;;
esac
export MYSQL_PWD=${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}

cd /backups
test -s "$name.sql" && test -s "$name.counts" && test -s "$name.sha256" || {
    echo "Backup files are missing" >&2
    exit 1
}
if [ "$(sha256sum "$name.sql" "$name.counts")" != "$(cat "$name.sha256")" ]; then
    echo "Backup integrity validation failed" >&2
    exit 1
fi
printf 'Checksum verified: %s\n' "$name"

mysql --protocol=socket --user=root --database="$database" < "$name.sql"

actual=$(mysql --protocol=socket --user=root --database="$database" --batch --skip-column-names <<'SQL'
SELECT 'auth_user', COUNT(*) FROM auth_user;
SELECT 'market_listing', COUNT(*) FROM market_listing;
SELECT 'market_order', COUNT(*) FROM market_order;
SELECT 'market_orderevent', COUNT(*) FROM market_orderevent;
SELECT 'market_ordernote', COUNT(*) FROM market_ordernote;
SELECT 'market_sellingdraft', COUNT(*) FROM market_sellingdraft;
SQL
)
if [ "$actual" != "$(cat "$name.counts")" ]; then
    echo "Restored row counts differ from the backup" >&2
    printf '%s\n' "$actual" >&2
    exit 1
fi
printf 'Restored database: %s\n' "$database"
printf '%s\n' "$actual"
