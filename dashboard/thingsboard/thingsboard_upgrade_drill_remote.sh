#!/bin/sh
# Purpose: Restore the backup and migrate an isolated clone, never the live database.
# Usage: The Python upgrade command streams this into the container. Do not run it by hand.
#   thingsboard_upgrade_drill_remote.sh BACKUP_DIR TARGET_VERSION
# Side effects: Creates and drops a clone database. The live database is untouched.
# Exit: 2 for a backup directory outside /backup/docker/thingsboard-upgrade, or for a target
#   version that is not numeric.
set -eu

backup_dir=${1:?backup directory is required}
target_version=${2:?target version is required}
case "${backup_dir}" in
    /backup/docker/thingsboard-upgrade/*) ;;
    *) echo "Refusing drill outside /backup/docker/thingsboard-upgrade" >&2; exit 2 ;;
esac
case "${target_version}" in
    *[!0-9.]*|'') echo "Invalid target version" >&2; exit 2 ;;
esac
test -s "${backup_dir}/thingsboard.dump"

suffix=$(basename "${backup_dir}" | tr -cd '0-9A-Za-z')
network="tb-upgrade-drill-${suffix}"
postgres="tb-upgrade-postgres-${suffix}"
target_image="thingsboard/tb-node:${target_version}"
restore_password="restore-drill-only-${suffix}"

cleanup() {
    docker rm -f -v "${postgres}" >/dev/null 2>&1 || true
    docker network rm "${network}" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM
cleanup

docker pull "${target_image}" > "${backup_dir}/target-image-pull.log"
docker network create --internal "${network}" >/dev/null
docker run -d --name "${postgres}" --network "${network}" --network-alias postgres \
    -e "POSTGRES_PASSWORD=${restore_password}" -e POSTGRES_DB=thingsboard_restore \
    postgres:16 >/dev/null

ready=false
attempt=0
while [ "${attempt}" -lt 60 ]; do
    if docker exec "${postgres}" psql -X -U postgres -d thingsboard_restore \
        -At -c 'SELECT 1' 2>/dev/null | grep -qx 1; then
        ready=true
        break
    fi
    attempt=$((attempt + 1))
    sleep 1
done
test "${ready}" = true

docker exec -i "${postgres}" pg_restore -U postgres -d thingsboard_restore \
    --exit-on-error --no-owner --no-privileges \
    < "${backup_dir}/thingsboard.dump" \
    > "${backup_dir}/restore-drill.log" 2>&1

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
docker exec "${postgres}" psql -X -v ON_ERROR_STOP=1 -U postgres \
    -d thingsboard_restore -At -F '|' -c "${sql}" \
    > "${backup_dir}/restored-entity-counts.tsv"
grep -Ev '^(database_size_bytes|widget_type_count|tenant_widget_type_count)\|' \
    "${backup_dir}/entity-counts.tsv" \
    > "${backup_dir}/source-entity-counts.compare"
grep -Ev '^(database_size_bytes|widget_type_count|tenant_widget_type_count)\|' \
    "${backup_dir}/restored-entity-counts.tsv" \
    > "${backup_dir}/restored-entity-counts.compare"
diff -u "${backup_dir}/source-entity-counts.compare" \
    "${backup_dir}/restored-entity-counts.compare"

docker run --rm --network "${network}" \
    -e SPRING_DATASOURCE_URL=jdbc:postgresql://postgres:5432/thingsboard_restore \
    -e SPRING_DATASOURCE_USERNAME=postgres \
    -e "SPRING_DATASOURCE_PASSWORD=${restore_password}" \
    -e TB_QUEUE_TYPE=in-memory -e UPGRADE_TB=true \
    "${target_image}" > "${backup_dir}/upgrade-drill.log" 2>&1

docker exec "${postgres}" psql -X -v ON_ERROR_STOP=1 -U postgres \
    -d thingsboard_restore -At -F '|' -c "${sql}" \
    > "${backup_dir}/migrated-entity-counts.tsv"
grep -Ev '^(database_size_bytes|widget_type_count)\|' \
    "${backup_dir}/restored-entity-counts.tsv" \
    > "${backup_dir}/restored-migration-counts.compare"
grep -Ev '^(database_size_bytes|widget_type_count)\|' \
    "${backup_dir}/migrated-entity-counts.tsv" \
    > "${backup_dir}/migrated-entity-counts.compare"
diff -u "${backup_dir}/restored-migration-counts.compare" \
    "${backup_dir}/migrated-entity-counts.compare"
grep 'widget_type_count|' "${backup_dir}/restored-entity-counts.tsv" \
    > "${backup_dir}/widget-catalog-change.tsv"
grep 'widget_type_count|' "${backup_dir}/migrated-entity-counts.tsv" \
    >> "${backup_dir}/widget-catalog-change.tsv"

docker image inspect "${target_image}" \
    --format 'target_image={{.RepoTags}}\ntarget_digests={{.RepoDigests}}\ntarget_id={{.Id}}\ntarget_created={{.Created}}' \
    > "${backup_dir}/target-image.txt"
printf '%s\n' \
    "restore_drill_completed_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    "target_version=${target_version}" \
    "full_restore_verified=true" \
    "entity_counts_verified=true" \
    "tenant_widget_counts_verified=true" \
    "system_widget_catalog_migration_expected=true" \
    "target_database_migration_verified=true" \
    > "${backup_dir}/upgrade-drill-status.txt"
rm -f "${backup_dir}"/*.compare
chmod 600 "${backup_dir}"/*
sync
cat "${backup_dir}/upgrade-drill-status.txt"
