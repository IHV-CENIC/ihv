#!/usr/bin/env bash
# Apply the six WAL-G archive manifests at commit $1: ihv-wal-g 563ebf5c in the receiver,
# backup, and check, and the new retention CronJob. Each receiver restarts once, between two
# scheduled checks. Then run one check Job and one retention Job for each archive. With no
# backup 30 days old, a retention Job restores the oldest backup and deletes nothing.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
commit=$1
# With --checks-only, start no retention Job. A running one must keep its scratch claim alone.
checks_only=${2:-}
out=tmp/tasks/dev/walg-archiver-1222/retention
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# namespace manifest archive
archives=(
  "ihv-cenic vision/label-studio/k8s/label-studio-postgres-walg.yaml label-studio-postgres-walg"
  "ihv-cenic k8s/monitoring/alert-audit-postgres-walg.yaml ihv-alert-audit-postgres-walg"
  "ihv-cenic vision/cvat/k8s/cvat-postgres-walg.yaml cvat-postgres-walg"
  "ihv-cenic map/k8s/postgis-west-walg.yaml map-postgis-west-walg"
  "nrp-thingsboard sensors/thingsboard/k8s/native/postgres-walg.yaml thingsboard-native-postgres-walg"
  "nrp-thingsboard sensors/influxdb/runtime/timescaledb-walg.yaml thingsboard-timescaledb-walg"
)

active_checks() {
  for ns in ihv-cenic nrp-thingsboard; do
    kubectl -n "$ns" get jobs -o jsonpath='{range .items[?(@.status.active)]}{.metadata.name}{"\n"}{end}' |
      grep -- '-walg-check-' || true
  done
}

# The checks start at minutes 11, 26, 41, and 56 (UTC). Start 1 to 8 minutes after one.
log "wait for a window after a scheduled check"
until (( (10#$(date -u +%M) + 60 - 11) % 15 >= 1 && (10#$(date -u +%M) + 60 - 11) % 15 <= 8 )) &&
  [[ -z "$(active_checks)" ]]; do
  sleep 10
done
log "window open, no check Job is active"

for entry in "${archives[@]}"; do
  read -r ns manifest name <<<"$entry"
  git show "$commit:$manifest" | kubectl apply --dry-run=server -f - >/dev/null
  log "apply $manifest at $commit"
  git show "$commit:$manifest" | kubectl apply -f -
  kubectl -n "$ns" rollout status "deployment/$name-receiver" --timeout=300s
done

log "settle 30 s, then run one check Job for each archive"
sleep 30
stamp=$(date -u +%H%M)
for entry in "${archives[@]}"; do
  read -r ns _ name <<<"$entry"
  kubectl -n "$ns" create job "$name-check-img-$stamp" --from="cronjob/$name-check"
done
for entry in "${archives[@]}"; do
  read -r ns _ name <<<"$entry"
  job="$name-check-img-$stamp"
  if kubectl -n "$ns" wait --for=condition=complete "job/$job" --timeout=420s; then
    log "PASS $job"
  else
    log "NOT COMPLETE $job"
  fi
  kubectl -n "$ns" logs "job/$job" -c check >"$out/check-$name.log" 2>&1 || true
done

if [[ "$checks_only" == --checks-only ]]; then
  log "done, no retention Job started"
  exit 0
fi
log "start one retention Job for each archive"
for entry in "${archives[@]}"; do
  read -r ns _ name <<<"$entry"
  kubectl -n "$ns" create job "$name-retention-qual-$stamp" --from="cronjob/$name-retention"
  echo "$ns $name-retention-qual-$stamp" >>"$out/qual-jobs.txt"
done
log "done"
