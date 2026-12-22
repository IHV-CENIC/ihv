#!/usr/bin/env bash
# Apply GOMAXPROCS=1 to the six WAL-G receivers and the ThingsBoard native resources from
# 9b94da13e between two scheduled checks, then run one check Job for each archive.
# Each receiver Deployment uses Recreate, so each apply restarts one receiver. The slot keeps
# WAL on the primary meanwhile. Nothing here deletes data.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
out=tmp/tasks/dev/walg-archiver-1222/receivers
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

# Start after the scheduled checks of minute 56 (UTC), so the restarts get a full interval.
until [[ "$(date -u +%M)" == 5[7-9] ]]; do sleep 10; done
log "wait for the scheduled checks to finish"
while [[ -n "$(active_checks)" ]]; do sleep 10; done
log "no check Job is active"

for entry in "${archives[@]}"; do
  read -r ns manifest name <<<"$entry"
  # Apply the file as committed at 9b94da13e, not the working copy, which may hold later work.
  git show "9b94da13e:$manifest" | kubectl apply --dry-run=server -f - >/dev/null
  log "apply $manifest at 9b94da13e"
  git show "9b94da13e:$manifest" | kubectl apply -f -
  kubectl -n "$ns" rollout status "deployment/$name-receiver" --timeout=300s
  # shellcheck disable=SC2016 # the $ names belong to the Go template
  selector=$(kubectl -n "$ns" get "deployment/$name-receiver" \
    -o go-template='{{range $k, $v := .spec.selector.matchLabels}}{{$k}}={{$v}},{{end}}')
  kubectl -n "$ns" get pods -l "${selector%,}" \
    -o jsonpath='{range .items[*]}{.metadata.name} {.spec.nodeName} {.status.phase}{"\n"}{end}' || true
done

log "settle 30 s, then run one check Job for each archive"
sleep 30
stamp=$(date -u +%H%M)
for entry in "${archives[@]}"; do
  read -r ns _ name <<<"$entry"
  kubectl -n "$ns" create job "$name-check-gmp-$stamp" --from="cronjob/$name-check"
done
for entry in "${archives[@]}"; do
  read -r ns _ name <<<"$entry"
  job="$name-check-gmp-$stamp"
  if kubectl -n "$ns" wait --for=condition=complete "job/$job" --timeout=420s; then
    log "PASS $job"
  else
    log "NOT COMPLETE $job"
  fi
  kubectl -n "$ns" logs "job/$job" -c check >"$out/check-$name.log" 2>&1 || true
done
log "done"
