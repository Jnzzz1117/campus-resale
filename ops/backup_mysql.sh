#!/bin/sh
set -eu
umask 077
export LC_ALL=C

database=${MYSQL_DATABASE:?MYSQL_DATABASE is required}
case "$database" in *[!a-zA-Z0-9_]*) echo "Unsupported database identifier" >&2; exit 2 ;; esac
export MYSQL_PWD=${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}

cd /backups
folder=$(mktemp -d .pending.XXXXXX)
name="$database-$(date -u +%Y%m%dT%H%M%SZ)-${folder##*.}"
trap 'rm -f "$folder/$name.sql" "$folder/$name.counts" "$folder/$name.sha256"; rmdir "$folder"' EXIT

mysqldump --protocol=socket --user=root --single-transaction --quick --no-tablespaces \
    --set-gtid-purged=OFF --skip-extended-insert --skip-add-locks --hex-blob \
    -- "$database" > "$folder/$name.sql"
test -s "$folder/$name.sql"

# Each INSERT statement writes exactly one row, so these counts come from the same dump snapshot.
awk '
    BEGIN {n = split("auth_user market_listing market_order market_orderevent market_ordernote market_sellingdraft", names, " ")}
    /^INSERT INTO / {split($0, parts, sprintf("%c", 96)); counts[parts[2]]++}
    END {for (i=1; i<=n; i++) printf "%s\t%d\n", names[i], counts[names[i]]}
' "$folder/$name.sql" > "$folder/$name.counts"

(
    cd "$folder"
    sha256sum "$name.sql" "$name.counts" > "$name.sha256"
)
# Publish the manifest last. Incomplete copies cannot pass restore verification.
mv "$folder/$name.sql" "$folder/$name.counts" .
mv "$folder/$name.sha256" .
printf 'Backup: %s\n' "$name"
cat "$name.counts"
