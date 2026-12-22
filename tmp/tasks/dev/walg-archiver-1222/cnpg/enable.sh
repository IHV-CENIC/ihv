#!/usr/bin/env bash
# Start the WAL-G archive of the four CloudNativePG writers next to their in-tree archive.
# Order: cap the Label Studio slot, grant pg_read_all_settings, start the receivers and the
# backup CronJobs, take one backup each, then add the check CronJobs and run one check each.
# The in-tree barmanObjectStore archive keeps running. Nothing here deletes data.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
out=tmp/tasks/dev/walg-archiver-1222/cnpg
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# namespace/cluster manifest-of-archive name-of-archive
dbs=(
  "nrp-thingsboard thingsboard-native-postgres sensors/thingsboard/k8s/native/postgres-walg.yaml thingsboard-native-postgres-walg"
  "ihv-cenic map-postgis-west-recovery-20261002 map/k8s/postgis-west-walg.yaml map-postgis-west-walg"
  "ihv-cenic ihv-alert-audit-postgres k8s/monitoring/alert-audit-postgres-walg.yaml ihv-alert-audit-postgres-walg"
  "ihv-cenic label-studio-postgres vision/label-studio/k8s/label-studio-postgres-walg.yaml label-studio-postgres-walg"
)

# Arguments name the archives to start. Without arguments, start all four.
if (($#)); then
  chosen=()
  for entry in "${dbs[@]}"; do
    read -r _ _ _ name <<<"$entry"
    for want in "$@"; do [[ "$name" == "$want" ]] && chosen+=("$entry"); done
  done
  dbs=("${chosen[@]}")
  (("${#dbs[@]}" == $#)) || { echo "unknown archive name in: $*" >&2; exit 2; }
fi
run_id=$(date -u +%H%M)

primary() { kubectl -n "$1" get cluster "$2" -o jsonpath='{.status.currentPrimary}'; }
# psql_on NAMESPACE POD SQL...: run each statement as the local postgres user.
psql_on() {
  local ns=$1 pod=$2 args=()
  shift 2
  for sql in "$@"; do args+=(-c "$sql"); done
  kubectl -n "$ns" exec "$pod" -c postgres -- psql -XAt -F' | ' -v ON_ERROR_STOP=1 "${args[@]}"
}
nowarn() { grep -v '^Warning' || true; }

state() {
  local ns cluster p
  for entry in "${dbs[@]}"; do
    read -r ns cluster _ _ <<<"$entry"
    p=$(primary "$ns" "$cluster")
    echo "== $ns/$cluster primary=$p"
    kubectl -n "$ns" get pods -l cnpg.io/cluster="$cluster" \
      -o jsonpath='{range .items[*]}{.metadata.name} restarts={.status.containerStatuses[0].restartCount} start={.status.startTime}{"\n"}{end}'
    psql_on "$ns" "$p" "SELECT 'postmaster', pg_postmaster_start_time()" \
      "SELECT 'setting', name, setting, unit FROM pg_settings WHERE name IN ('max_slot_wal_keep_size','wal_keep_size','archive_timeout','archive_mode')" \
      "SELECT 'slot', slot_name, active, wal_status FROM pg_replication_slots ORDER BY 2" \
      "SELECT 'grant', pg_has_role('streaming_replica', 'pg_read_all_settings', 'member')"
  done
}

log "state before" | tee "$out/live-before-$run_id.txt"
state >>"$out/live-before-$run_id.txt" 2>&1

if [[ " $* " == *" label-studio-postgres-walg "* || $# == 0 ]]; then
log "Label Studio slot cap"
kubectl apply --dry-run=server -f vision/label-studio/k8s/label-studio-postgres.yaml 2>&1 | nowarn
kubectl apply -f vision/label-studio/k8s/label-studio-postgres.yaml 2>&1 | nowarn
for _ in $(seq 1 30); do
  cap=$(psql_on ihv-cenic label-studio-postgres-1 "SHOW max_slot_wal_keep_size")
  [[ "$cap" == "2GB" ]] && break
  sleep 10
done
log "label-studio max_slot_wal_keep_size=$cap postmaster=$(psql_on ihv-cenic label-studio-postgres-1 'SELECT pg_postmaster_start_time()')"
[[ "$cap" == "2GB" ]]
fi

log "grant pg_read_all_settings"
for entry in "${dbs[@]}"; do
  read -r ns cluster _ _ <<<"$entry"
  p=$(primary "$ns" "$cluster")
  log "$ns/$p $(psql_on "$ns" "$p" 'GRANT pg_read_all_settings TO streaming_replica')"
done

files=()
for entry in "${dbs[@]}"; do
  read -r _ _ file _ <<<"$entry"
  files+=(-f "$file")
done

log "dry runs"
kubectl apply --dry-run=server "${files[@]}"
kubectl apply --dry-run=server -f k8s/monitoring/ihv-cronjob-alerts.yaml -f k8s/monitoring/cluster-node-review.yaml

log "alerts and node review Role"
kubectl apply -f k8s/monitoring/ihv-cronjob-alerts.yaml -f k8s/monitoring/cluster-node-review.yaml

log "receivers and backup CronJobs (checks wait for the first backups)"
kubectl apply -l 'app.kubernetes.io/component!=check' "${files[@]}"
for entry in "${dbs[@]}"; do
  read -r ns _ _ name <<<"$entry"
  kubectl -n "$ns" rollout status "deployment/$name-receiver" --timeout=600s
done

log "slots after the receivers start"
for _ in $(seq 1 18); do
  missing=0
  for entry in "${dbs[@]}"; do
    read -r ns cluster _ _ <<<"$entry"
    active=$(psql_on "$ns" "$(primary "$ns" "$cluster")" \
      "SELECT active FROM pg_replication_slots WHERE slot_name = 'ihv_walg_archive'")
    [[ "$active" == "t" ]] || missing=1
  done
  [[ $missing == 0 ]] && break
  sleep 10
done
for entry in "${dbs[@]}"; do
  read -r ns cluster _ _ <<<"$entry"
  log "$ns/$cluster $(psql_on "$ns" "$(primary "$ns" "$cluster")" \
    "SELECT slot_name, active, wal_status FROM pg_replication_slots WHERE slot_name = 'ihv_walg_archive'")"
done
[[ $missing == 0 ]]

log "first backups"
for entry in "${dbs[@]}"; do
  read -r ns _ _ name <<<"$entry"
  kubectl -n "$ns" create job --from="cronjob/$name-backup" "$name-backup-initial"
done
for entry in "${dbs[@]}"; do
  read -r ns _ _ name <<<"$entry"
  if kubectl -n "$ns" wait --for=condition=Complete "job/$name-backup-initial" --timeout=7200s; then
    log "$name backup complete"
  else
    log "$name backup did not complete"
    kubectl -n "$ns" get job "$name-backup-initial" -o wide || true
  fi
  kubectl -n "$ns" logs "job/$name-backup-initial" --timestamps >"$out/backup-initial-$name.log" 2>&1 || true
done

log "check CronJobs"
kubectl apply "${files[@]}"
for entry in "${dbs[@]}"; do
  read -r ns _ _ name <<<"$entry"
  kubectl -n "$ns" create job --from="cronjob/$name-check" "$name-check-initial"
done
for entry in "${dbs[@]}"; do
  read -r ns _ _ name <<<"$entry"
  if kubectl -n "$ns" wait --for=condition=Complete "job/$name-check-initial" --timeout=900s; then
    log "$name check passed"
  else
    log "$name check failed"
  fi
  kubectl -n "$ns" logs "job/$name-check-initial" >"$out/check-initial-$name.log" 2>&1 || true
done

log "state after" | tee "$out/live-after-$run_id.txt"
state >>"$out/live-after-$run_id.txt" 2>&1
log "done"
