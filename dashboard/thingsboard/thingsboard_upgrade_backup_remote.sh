#!/bin/sh
# Purpose: Take the ThingsBoard upgrade backup inside the manager container.
# Usage: The Python upgrade command streams this into the container. Do not run it by hand.
#   thingsboard_upgrade_backup_remote.sh [--finalize BACKUP_DIR]
# Environment: POSTGRES_USER and POSTGRES_DB name the database to dump.
# Side effects: Writes the dump and a sorted SHA256SUMS file into the backup directory.
# Exit: 2 for a bad invocation, and 0 after a successful finalize.
set -eu

if [ "${1:-}" = "--finalize" ]; then
    backup_dir=${2:?backup directory is required}
    test -d "${backup_dir}"
    (
        cd "${backup_dir}"
        checksum_tmp=$(mktemp /tmp/thingsboard-sha256.XXXXXX)
        trap 'rm -f "${checksum_tmp}"' EXIT
        find . -maxdepth 1 -type f ! -name SHA256SUMS -exec sha256sum {} + \
            | LC_ALL=C sort -k2 > "${checksum_tmp}"
        mv "${checksum_tmp}" SHA256SUMS
        trap - EXIT
    )
    sync
    exit 0
fi

backup_dir=${1:?backup directory is required}
case "${backup_dir}" in
    /backup/docker/thingsboard-upgrade/*) ;;
    *) echo "Refusing backup outside /backup/docker/thingsboard-upgrade" >&2; exit 2 ;;
esac
test ! -e "${backup_dir}" || {
    echo "Refusing to overwrite existing backup: ${backup_dir}" >&2
    exit 2
}

available_kb=$(df -Pk /backup/docker | awk 'NR == 2 {print $4}')
database_kb=$(du -sk /data/postgres | awk '{print $1}')
test "${available_kb}" -gt "$((database_kb * 2))" || {
    echo "Backup volume needs at least twice the current database allocation" >&2
    exit 2
}

postgres_ids=$(docker ps -q --filter label=com.docker.compose.service=postgres)
thingsboard_ids=$(docker ps -q --filter label=com.docker.compose.service=thingsboard-ce)
test "$(printf '%s\n' "${postgres_ids}" | grep -c .)" -eq 1
test "$(printf '%s\n' "${thingsboard_ids}" | grep -c .)" -eq 1
postgres_id=${postgres_ids}
thingsboard_id=${thingsboard_ids}

mkdir -p "${backup_dir}"
chmod 700 "${backup_dir}"
cp -L /workspace/docker-compose.yml "${backup_dir}/docker-compose.yml"
cp -L /workspace/startup.sh "${backup_dir}/startup.sh"
chmod 600 "${backup_dir}/docker-compose.yml" "${backup_dir}/startup.sh"

database=$(docker exec "${postgres_id}" sh -c 'printf %s "${POSTGRES_DB:-thingsboard}"')
database_user=$(docker exec "${postgres_id}" sh -c 'printf %s "${POSTGRES_USER:-postgres}"')
thingsboard_image=$(docker inspect --format '{{.Config.Image}}' "${thingsboard_id}")
postgres_image=$(docker inspect --format '{{.Config.Image}}' "${postgres_id}")

docker image inspect "${thingsboard_image}" \
    --format 'thingsboard_image={{.RepoTags}}\nthingsboard_digests={{.RepoDigests}}\nthingsboard_id={{.Id}}\nthingsboard_created={{.Created}}' \
    > "${backup_dir}/runtime-images.txt"
docker image inspect "${postgres_image}" \
    --format 'postgres_image={{.RepoTags}}\npostgres_digests={{.RepoDigests}}\npostgres_id={{.Id}}\npostgres_created={{.Created}}' \
    >> "${backup_dir}/runtime-images.txt"

sql="SELECT 'database_size_bytes',pg_database_size(current_database())
UNION ALL SELECT 'asset_count',count(*) FROM asset
UNION ALL SELECT 'customer_count',count(*) FROM customer
UNION ALL SELECT 'dashboard_count',count(*) FROM dashboard
UNION ALL SELECT 'device_count',count(*) FROM device
UNION ALL SELECT 'rule_chain_count',count(*) FROM rule_chain
UNION ALL SELECT 'tenant_count',count(*) FROM tenant
UNION ALL SELECT 'widget_type_count',count(*) FROM widget_type
UNION ALL SELECT 'tenant_widget_type_count',count(*) FROM widget_type
WHERE tenant_id::text <> '13814000-1dd2-11b2-8080-808080808080';"
docker exec "${postgres_id}" psql -X -v ON_ERROR_STOP=1 -U "${database_user}" \
    -d "${database}" -At -F '|' -c "${sql}" > "${backup_dir}/entity-counts.tsv"

docker exec "${postgres_id}" sh -c \
    'exec pg_dumpall -U "${POSTGRES_USER:-postgres}" --globals-only' \
    | gzip -c > "${backup_dir}/postgres-globals.sql.gz.tmp"
mv "${backup_dir}/postgres-globals.sql.gz.tmp" \
    "${backup_dir}/postgres-globals.sql.gz"

docker exec "${postgres_id}" sh -c \
    'exec pg_dump -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-thingsboard}" --format=custom --compress=6 --no-owner --no-privileges' \
    > "${backup_dir}/thingsboard.dump.tmp"
mv "${backup_dir}/thingsboard.dump.tmp" "${backup_dir}/thingsboard.dump"

test -s "${backup_dir}/thingsboard.dump"
test -s "${backup_dir}/postgres-globals.sql.gz"
gzip -t "${backup_dir}/postgres-globals.sql.gz"
docker exec -i "${postgres_id}" pg_restore --list \
    < "${backup_dir}/thingsboard.dump" > "${backup_dir}/thingsboard-toc.list"
grep -q 'TABLE DATA public ts_kv' "${backup_dir}/thingsboard-toc.list"
grep -q 'TABLE DATA public device' "${backup_dir}/thingsboard-toc.list"

printf '%s\n' \
    "created_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    "source_database=${database}" \
    "source_thingsboard_image=${thingsboard_image}" \
    "source_postgres_image=${postgres_image}" \
    "dump_bytes=$(wc -c < "${backup_dir}/thingsboard.dump" | tr -d ' ')" \
    "archive_list_verified=true" \
    > "${backup_dir}/backup-status.txt"
chmod 600 "${backup_dir}"/*
sync
cat "${backup_dir}/backup-status.txt"
