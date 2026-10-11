#!/usr/bin/env bash
set -euo pipefail

# Purpose: Reconcile standby-first InfluxDB resource budgets without changing engine images.
# Usage: ./sensors/influxdb/reconcile_influxdb_resources.sh
# Environment: NAMESPACE selects the target namespace and defaults to nrp-thingsboard.
# Side effects: Patches the InfluxDB CronJobs and workloads in place. Neither persistent
#   database is scaled to zero.
# Notes: Backup, replica replay, metadata snapshots, restore drills, and watchdog work run in
#   separate Kubernetes Jobs. Engine upgrades require their own verified recovery and rollout.

NAMESPACE="${NAMESPACE:-nrp-thingsboard}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

kubectl -n "${NAMESPACE}" patch cronjob/influxdb-metadata-snapshot \
  --type=strategic \
  --patch-file "${SCRIPT_DIR}/influxdb-metadata-snapshot-patch.yaml"
kubectl -n "${NAMESPACE}" patch cronjob/influxdb-standby-reconcile \
  --type=strategic \
  --patch-file "${SCRIPT_DIR}/influxdb-standby-reconcile-patch.yaml"
kubectl -n "${NAMESPACE}" patch cronjob/influxdb-watchdog \
  --type=strategic \
  --patch-file "${SCRIPT_DIR}/influxdb-watchdog-patch.yaml"
kubectl -n "${NAMESPACE}" patch deployment/influxdb-timescaledb-bridge \
  --type=strategic \
  --patch-file "${SCRIPT_DIR}/influxdb-timescaledb-bridge-patch.yaml"
kubectl -n "${NAMESPACE}" rollout status \
  deployment/influxdb-timescaledb-bridge --timeout=15m

reconcile_statefulset() {
  local name="$1"
  local patch_file="$2"

  kubectl -n "${NAMESPACE}" exec "statefulset/${name}" -- \
    influx ping --host http://127.0.0.1:8086 >/dev/null
  kubectl -n "${NAMESPACE}" patch "statefulset/${name}" \
    --type=strategic \
    --patch-file "${patch_file}"
  kubectl -n "${NAMESPACE}" rollout status "statefulset/${name}" --timeout=15m
  kubectl -n "${NAMESPACE}" exec "statefulset/${name}" -- \
    influx ping --host http://127.0.0.1:8086
  kubectl -n "${NAMESPACE}" exec "statefulset/${name}" -- \
    influxd version
}

# Keep one database available while the other adopts its new resource budget.
reconcile_statefulset \
  influxdb-standby \
  "${SCRIPT_DIR}/influxdb-standby-resource-patch.yaml"
reconcile_statefulset \
  nrp-thingsboard-influxdb-influxdb2 \
  "${SCRIPT_DIR}/influxdb-primary-resource-patch.yaml"
