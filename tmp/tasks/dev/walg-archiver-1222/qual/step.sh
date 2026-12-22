#!/usr/bin/env bash
# Drive one step of the WAL-G qualification on walg-qual-1222. Usage: bash step.sh STEP [ARGS]
# Every SQL step runs through the current primary over its local socket as postgres.
set -euo pipefail

ns=ihv-cenic
cluster=walg-qual-1222
k=(kubectl --context nautilus -n "${ns}")

primary() { "${k[@]}" get cluster.postgresql.cnpg.io "${cluster}" -o jsonpath='{.status.currentPrimary}'; }
sql() {
    local pod
    pod="$(primary)"
    "${k[@]}" exec "${pod}" -c postgres -- psql -U postgres -d qual -v ON_ERROR_STOP=1 -XAt "$@"
}
receiver_pod() {
    "${k[@]}" get pods -l app.kubernetes.io/component=wal-receiver \
        -o jsonpath='{.items[?(@.status.phase=="Running")].metadata.name}'
}
walg() { "${k[@]}" exec "$(receiver_pod)" -c wal-receive -- wal-g "$@"; }

case "${1:?step}" in
    state)
        echo "at $(date -u +%FT%TZ) primary=$(primary)"
        sql -c "SELECT 'timeline ' || timeline_id FROM pg_control_checkpoint()" \
            -c "SELECT 'lsn ' || pg_current_wal_lsn() || ' file ' || pg_walfile_name(pg_current_wal_lsn())" \
            -c "SELECT 'slot ' || slot_name || ' active=' || active || ' wal_status=' || coalesce(wal_status, '-')
                       || ' restart_lsn=' || coalesce(restart_lsn::text, '-')
                       || ' safe_bytes=' || coalesce(safe_wal_size::text, '-')
                  FROM pg_replication_slots ORDER BY slot_name"
        ;;
    insert)
        id="${2:?id}"
        stage="${3:?stage}"
        sql -c "INSERT INTO qual_marker(id, stage) VALUES (${id}, '${stage}')"
        ;;
    restore-point)
        sql -c "SELECT pg_walfile_name(pg_create_restore_point('${2:?name}'))" -c "SELECT pg_switch_wal()"
        ;;
    switch)
        sql -c "SELECT pg_walfile_name(pg_current_wal_lsn())" -c "SELECT pg_switch_wal()"
        ;;
    churn)
        # Write about MB megabytes of WAL in one table, then switch the segment.
        mb="${2:?megabytes}"
        sql -c "CREATE TABLE IF NOT EXISTS qual_churn(id bigserial PRIMARY KEY, pad text)" \
            -c "INSERT INTO qual_churn(pad) SELECT repeat(md5(g::text), 30) FROM generate_series(1, ${mb} * 1000) g" \
            -c "DELETE FROM qual_churn" -c "SELECT pg_switch_wal()"
        ;;
    archive)
        walg st ls "wal_005/" | tail -n "${2:-12}"
        ;;
    backups)
        walg backup-list --detail
        ;;
    verify)
        walg wal-verify integrity timeline
        ;;
    receiver-log)
        "${k[@]}" logs deploy/walg-qual-1222-receiver --tail="${2:-30}" --timestamps
        ;;
    *)
        echo "unknown step $1" >&2
        exit 2
        ;;
esac
