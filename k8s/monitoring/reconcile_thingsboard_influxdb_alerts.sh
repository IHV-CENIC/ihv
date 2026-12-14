#!/usr/bin/env bash
# Purpose: Reconcile the IHV Prometheus rules, the namespace-owned email delivery adapter, and
#   the warning alert digest.
# Usage: ./k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh
# Environment: NAMESPACE selects the target namespace. SMTP_SOURCE_NAMESPACE and
#   SMTP_SOURCE_SECRET, with DEADMAN_TOKEN_SOURCE_NAMESPACE and _SECRET, name the credentials
#   copied into it.
# Side effects: Applies the alert manifests and refreshes both target secrets.

set -euo pipefail

readonly NAMESPACE="${NAMESPACE:-nrp-thingsboard}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
readonly MANIFEST="${SCRIPT_DIR}/thingsboard-influxdb-alerts.yaml"
readonly CRONJOB_MONITOR_MANIFEST="${SCRIPT_DIR}/ihv-cronjob-alerts.yaml"
readonly BATCH_MONITOR_MANIFEST="${SCRIPT_DIR}/batch-job-alerts.yaml"
readonly AVAILABILITY_MONITOR_MANIFEST="${SCRIPT_DIR}/workload-availability-alerts.yaml"
readonly PUBLIC_API_MANIFEST="${SCRIPT_DIR}/influx-public-api.yaml"
readonly MAC_WATCHDOG_MANIFEST="${SCRIPT_DIR}/mac-watchdog-alerts.yaml"
readonly RESOURCE_MANIFEST="${SCRIPT_DIR}/pod-resource-alerts.yaml"
readonly BRIDGE_MANIFEST="${SCRIPT_DIR}/prometheus-email-bridge.yaml"
readonly DIGEST_MANIFEST="${SCRIPT_DIR}/prometheus-alert-digest.yaml"
readonly DEADMAN_MANIFEST="${SCRIPT_DIR}/chirpstack-archive-deadman.yaml"
readonly BACKUP_DEADMAN_MANIFEST="${SCRIPT_DIR}/chirpstack-archive-backup-deadman.yaml"
readonly SMTP_SOURCE_NAMESPACE="${SMTP_SOURCE_NAMESPACE:-ihv-cenic}"
readonly SMTP_SOURCE_SECRET="${SMTP_SOURCE_SECRET:-jhub-hub-restart-email}"
readonly SMTP_TARGET_SECRET="ihv-prometheus-email-smtp"
readonly DEADMAN_TOKEN_SOURCE_NAMESPACE="ihv-cenic"
readonly DEADMAN_TOKEN_SOURCE_SECRET="map-sensor-ingestion-runtime"
readonly DEADMAN_TOKEN_TARGET_SECRET="ihv-chirpstack-archive-deadman-token"

sync_smtp_secret() {
    local key
    local source_json
    source_json="$(
        kubectl -n "${SMTP_SOURCE_NAMESPACE}" get secret "${SMTP_SOURCE_SECRET}" -o json
    )"
    for key in \
        SMTP_HOST SMTP_PORT SMTP_SECURITY SMTP_USERNAME SMTP_PASSWORD SMTP_FROM ALERT_EMAIL_TO \
        FAILURE_ALERT_NOTIFICATIONS_ENABLED; do
        if ! jq -e --arg key "${key}" '.data[$key] != null' <<<"${source_json}" >/dev/null; then
            echo "Source SMTP Secret is missing required key: ${key}" >&2
            return 1
        fi
    done
    jq \
        --arg namespace "${NAMESPACE}" \
        --arg name "${SMTP_TARGET_SECRET}" \
        '{
            apiVersion: "v1",
            kind: "Secret",
            metadata: {
                name: $name,
                namespace: $namespace,
                labels: {
                    "app.kubernetes.io/part-of": "ihv-observability",
                    "app.kubernetes.io/managed-by": "ihv-monitoring-reconciler"
                }
            },
            type: .type,
            data: .data
        }' <<<"${source_json}" | kubectl apply -f -
}

sync_deadman_token_secret() {
    local source_json
    source_json="$(
        kubectl -n "${DEADMAN_TOKEN_SOURCE_NAMESPACE}" get secret \
          "${DEADMAN_TOKEN_SOURCE_SECRET}" -o json
    )"
    if ! jq -e '.data.SENSOR_INGESTION_TOKEN != null' \
      <<<"${source_json}" >/dev/null; then
        echo "Dead-man source Secret is missing SENSOR_INGESTION_TOKEN" >&2
        return 1
    fi
    jq \
        --arg namespace "${NAMESPACE}" \
        --arg name "${DEADMAN_TOKEN_TARGET_SECRET}" \
        '{
            apiVersion: "v1",
            kind: "Secret",
            metadata: {
                name: $name,
                namespace: $namespace,
                labels: {
                    "app.kubernetes.io/part-of": "ihv-observability",
                    "app.kubernetes.io/managed-by": "ihv-monitoring-reconciler"
                }
            },
            type: "Opaque",
            data: {
                SENSOR_INGESTION_TOKEN: .data.SENSOR_INGESTION_TOKEN
            }
        }' <<<"${source_json}" | kubectl apply -f -
}

sync_log_secret() {
    local key source_json
    source_json="$(kubectl -n ihv-cenic get secret s3-credentials -o json)"
    for key in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY S3_ENDPOINT_URL; do
        jq -e --arg key "${key}" '.data[$key] != null' <<<"${source_json}" >/dev/null
    done
    jq --arg namespace "${NAMESPACE}" '{
        apiVersion: "v1", kind: "Secret", type: "Opaque",
        metadata: {name: "ihv-monitoring-log-s3", namespace: $namespace},
        data: {
            AWS_ACCESS_KEY_ID: .data.AWS_ACCESS_KEY_ID,
            AWS_SECRET_ACCESS_KEY: .data.AWS_SECRET_ACCESS_KEY,
            S3_ENDPOINT_URL: .data.S3_ENDPOINT_URL
        }
    }' <<<"${source_json}" | kubectl apply -f -
}

apply_logged_monitor() {
    python3 "${SCRIPT_DIR}/../runtime/manifest_namespace.py" --namespace "${NAMESPACE}" "$1" |
        kubectl -n "${NAMESPACE}" apply -f -
}

kubectl apply --dry-run=server -f "${RESOURCE_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${PUBLIC_API_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${MAC_WATCHDOG_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${CRONJOB_MONITOR_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${BATCH_MONITOR_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${AVAILABILITY_MONITOR_MANIFEST}" >/dev/null
kubectl apply --dry-run=client -f "${BRIDGE_MANIFEST}" >/dev/null
kubectl apply --dry-run=client -f "${DIGEST_MANIFEST}" >/dev/null
kubectl apply --dry-run=client -f "${DEADMAN_MANIFEST}" >/dev/null
kubectl apply --dry-run=client -f "${BACKUP_DEADMAN_MANIFEST}" >/dev/null
sync_smtp_secret
sync_deadman_token_secret
sync_log_secret
kubectl apply -f "${RESOURCE_MANIFEST}"
kubectl apply -f "${MANIFEST}"
kubectl apply -f "${PUBLIC_API_MANIFEST}"
kubectl apply -f "${MAC_WATCHDOG_MANIFEST}"
apply_logged_monitor "${BRIDGE_MANIFEST}"
apply_logged_monitor "${DIGEST_MANIFEST}"
kubectl apply -f "${DEADMAN_MANIFEST}"
apply_logged_monitor "${BACKUP_DEADMAN_MANIFEST}"
kubectl apply -f "${CRONJOB_MONITOR_MANIFEST}"
kubectl apply -f "${BATCH_MONITOR_MANIFEST}"
kubectl apply -f "${AVAILABILITY_MONITOR_MANIFEST}"
kubectl apply --dry-run=server -f "${BRIDGE_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${DIGEST_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${DEADMAN_MANIFEST}" >/dev/null
kubectl apply --dry-run=server -f "${BACKUP_DEADMAN_MANIFEST}" >/dev/null
kubectl -n "${NAMESPACE}" get \
  service/ihv-influxdb-standby-metrics \
  servicemonitor/ihv-influxdb-primary \
  servicemonitor/ihv-influxdb-standby \
  prometheusrule/ihv-thingsboard-influxdb-reliability \
  prometheusrule/ihv-cronjob-reliability \
  prometheusrule/ihv-pod-resource-utilization \
  prometheusrule/ihv-workload-availability \
  secret/ihv-prometheus-email-smtp \
  cronjob/ihv-prometheus-alert-email \
  cronjob/ihv-prometheus-alert-digest \
  secret/ihv-chirpstack-archive-deadman-token \
  cronjob/ihv-chirpstack-archive-deadman \
  cronjob/ihv-chirpstack-archive-backup-deadman
