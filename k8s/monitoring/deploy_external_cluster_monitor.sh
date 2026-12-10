#!/usr/bin/env bash
# Purpose: Deploy the independent Prometheus and Alertmanager monitor to the Mac Studio.
# Usage: ./k8s/monitoring/deploy_external_cluster_monitor.sh
# Environment: IHV_EXTERNAL_MONITOR_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the
#   target host. _SMTP_NAMESPACE and _SMTP_SECRET name the copied SMTP credential.
#   _AUDIT_NAMESPACE, _AUDIT_SECRET, and _AUDIT_URL name the audit credential and endpoint.
#   IHV_EXTERNAL_MONITOR_VALIDATE_EMAIL sends one test alert.
# Side effects: Installs the runner, environment file, and LaunchAgent on the remote host.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_EXTERNAL_MONITOR_SSH_HOST:-ihv-mac-studio}
remote_user=${IHV_EXTERNAL_MONITOR_SSH_USER:-ihv}
identity=${IHV_EXTERNAL_MONITOR_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_EXTERNAL_MONITOR_SSH_BIND_ADDRESS:-}
smtp_namespace=${IHV_EXTERNAL_MONITOR_SMTP_NAMESPACE:-nrp-thingsboard}
smtp_secret=${IHV_EXTERNAL_MONITOR_SMTP_SECRET:-ihv-prometheus-email-smtp}
audit_namespace=${IHV_EXTERNAL_MONITOR_AUDIT_NAMESPACE:-nrp-thingsboard}
audit_secret=${IHV_EXTERNAL_MONITOR_AUDIT_SECRET:-ihv-chirpstack-archive-deadman-token}
audit_url=${IHV_EXTERNAL_MONITOR_AUDIT_URL:-https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery}
remote_bundle=/Users/ihv/.local/share/ihv/external-cluster-monitor/repo
remote_env=/Users/ihv/.config/ihv/external-cluster-monitor.env
remote_runner=/Users/ihv/Library/Scripts/ihv/run-external-cluster-monitor.sh

cd "$repo_root"
# shellcheck source=../failure_logging/remote_mac_launchagent.sh
source k8s/failure_logging/remote_mac_launchagent.sh
remote_mac_init "$remote_user@$remote_host" "$identity" "$bind_address" "$remote_bundle"

# Build the environment before any remote change so that a bad Secret stops the deploy.
monitor_env=$(
  python3 -m k8s.failure_logging.remote_alert_env \
    --smtp-secret "$smtp_namespace/$smtp_secret" \
    --token-secret "$audit_namespace/$audit_secret" \
    --audit-url "$audit_url" \
    FAILURE_ALERT_NOTIFICATIONS_ENABLED=1 \
    SEND_RECOVERY_ALERTS=1 \
    IHV_EXTERNAL_MONITOR_TIMEOUT_SECONDS=10 \
    IHV_EXTERNAL_RULE_EVALUATION_MAX_AGE_SECONDS=120 \
    IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS=420 \
    IHV_EXTERNAL_FAILURE_CONFIRMATIONS=2 \
    IHV_EXTERNAL_RECOVERY_CONFIRMATIONS=3
)

remote_mac_sync \
  k8s/monitoring/external_cluster_monitor.py \
  k8s/monitoring/run_external_cluster_monitor.sh \
  k8s/monitoring/com.ihv.external-cluster-monitor.plist
printf '%s\n' "$monitor_env" | remote_mac_install_launchagent \
  "$remote_env" \
  k8s/monitoring/run_external_cluster_monitor.sh \
  "$remote_runner" \
  k8s/monitoring/com.ihv.external-cluster-monitor.plist

if [[ ${IHV_EXTERNAL_MONITOR_VALIDATE_EMAIL:-false} == true ]]; then
  remote_mac_run "$remote_runner" --validate-alert-delivery
fi

echo "External Prometheus and Alertmanager monitor deployed on the Mac Studio."
