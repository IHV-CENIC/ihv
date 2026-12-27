#!/usr/bin/env bash
# Purpose: Deploy the minute-level Mac Studio archive watchdog and its Nextcloud audit agent.
# Usage: ./storage/macos/deploy_mac_watchdog.sh
# Environment: IHV_CHIRPSTACK_SSH_HOST, _USER, _IDENTITY, and _BIND_ADDRESS select the target
#   host. IHV_WATCHDOG_SMTP_NAMESPACE and _SECRET name the copied SMTP credential.
#   IHV_WATCHDOG_HEARTBEAT_NAMESPACE and _SECRET name the heartbeat credential.
#   IHV_ARCHIVE_QOS_CUTOFF overrides the rollout cutoff. The default is the watchdog's own
#   DEFAULT_QOS_CUTOFF.
#   IHV_WATCHDOG_VALIDATE_EMAIL sends one test alert.
# Side effects: Installs the runner, environment file, and both LaunchAgents. The audit agent
#   goes first, so its preflight writes the result that the new watchdog reads. The archive
#   services keep running throughout.

set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
remote_host=${IHV_CHIRPSTACK_SSH_HOST:-ihv-mac-studio}
remote_user=${IHV_CHIRPSTACK_SSH_USER:-ihv}
identity=${IHV_CHIRPSTACK_SSH_IDENTITY:-/Users/josephording/.ssh/id_ed25519_ihv_backup}
bind_address=${IHV_CHIRPSTACK_SSH_BIND_ADDRESS:-}
smtp_namespace=${IHV_WATCHDOG_SMTP_NAMESPACE:-nrp-thingsboard}
smtp_secret=${IHV_WATCHDOG_SMTP_SECRET:-ihv-prometheus-email-smtp}
heartbeat_namespace=${IHV_WATCHDOG_HEARTBEAT_NAMESPACE:-ihv-cenic}
heartbeat_secret=${IHV_WATCHDOG_HEARTBEAT_SECRET:-map-sensor-ingestion-runtime}
remote_bundle=/Users/ihv/chirpstack-docker/local-archive/repo
remote_env=/Users/ihv/.config/ihv/chirpstack-watchdog.env
remote_runner=/Users/ihv/Library/Scripts/ihv/run-chirpstack-archive-watchdog.sh
remote_audit_runner=/Users/ihv/Library/Scripts/ihv/run-nextcloud-temp-audit.sh
qos_cutoff=${IHV_ARCHIVE_QOS_CUTOFF:-}

cd "$repo_root"
# shellcheck source=../../k8s/failure_logging/remote_mac_launchagent.sh
source k8s/failure_logging/remote_mac_launchagent.sh
remote_mac_init "$remote_user@$remote_host" "$identity" "$bind_address" "$remote_bundle"

if [[ -z "$qos_cutoff" ]]; then
  qos_cutoff=$(python3 -c '
from storage.scripts.mac_watchdog.watchdog_contracts import DEFAULT_QOS_CUTOFF
print(DEFAULT_QOS_CUTOFF)
')
fi

# Build the environment before any remote change so that a bad Secret stops the deploy.
# Routine mail stays off. The heartbeat reuses the audit token.
watchdog_env=$(
  python3 -m k8s.alerting.remote_env \
    --smtp-secret "$smtp_namespace/$smtp_secret" \
    --token-secret "$heartbeat_namespace/$heartbeat_secret" \
    --token-setting IHV_ARCHIVE_HEARTBEAT_TOKEN \
    FAILURE_ALERT_NOTIFICATIONS_ENABLED=0 \
    IHV_ARCHIVE_QOS_CUTOFF="$qos_cutoff" \
    IHV_ARCHIVE_RECEIPT_MAX_AGE_SECONDS=180 \
    IHV_ARCHIVE_BACKLOG_MAX_AGE_SECONDS=300 \
    IHV_ARCHIVE_BACKLOG_MAX_COUNT=300 \
    IHV_ARCHIVE_DISK_MAX_PERCENT=85 \
    IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS=900 \
    IHV_NIGHTLY_UPLOAD_MAX_AGE_SECONDS=129600 \
    IHV_MEDIA_LANDING_MAX_AGE_SECONDS=3600 \
    IHV_MEDIA_LANDING_WALK_MAX_AGE_SECONDS=10800 \
    IHV_MEDIA_LANDING_AUDIT_GRACE_SECONDS=7200 \
    IHV_NEXTCLOUD_ROOTS=/Volumes/ihv-cenic-nvme/IHV-UPLOAD:/Volumes/ihv-studio-ext/IHV-UPLOAD:/Volumes/ihv-studio-ext/IHV \
    IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS=21600 \
    IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS=86400 \
    IHV_MEDIA_HOLD_ALERT_SECONDS=21600 \
    IHV_ARCHIVE_HEARTBEAT_URL=https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration/watchdog-heartbeat \
    IHV_ARCHIVE_HEARTBEAT_TIMEOUT_SECONDS=15
)

remote_mac_sync \
  sensors/chirpstack/__init__.py \
  sensors/chirpstack/local_archive/__init__.py \
  sensors/chirpstack/local_archive/schema.py \
  sensors/chirpstack/local_archive/compose_commands.py \
  storage/scripts/mac_watchdog/watchdog.py \
  storage/scripts/mac_watchdog/watchdog_checks.py \
  storage/scripts/mac_watchdog/watchdog_state_checks.py \
  storage/scripts/mac_watchdog/watchdog_media_landing.py \
  storage/scripts/mac_watchdog/watchdog_nextcloud_audit.py \
  storage/scripts/mac_watchdog/watchdog_nextcloud_push.py \
  storage/scripts/mac_watchdog/watchdog_upload_bisync.py \
  storage/scripts/mac_watchdog/watchdog_archive_parity.py \
  storage/scripts/mac_watchdog/watchdog_compose_checks.py \
  storage/scripts/mac_watchdog/watchdog_contracts.py \
  storage/scripts/mac_watchdog/watchdog_delivery_checks.py \
  storage/scripts/mac_watchdog/nextcloud_temp_audit.py \
  storage/scripts/mac_watchdog/media_sidecars.py \
  storage/scripts/mac_watchdog/media_folder_checks.py \
  storage/scripts/mac_watchdog/log_rotation.py \
  storage/recovery/media-sidecar-findings.md \
  storage/macos/run-mac-watchdog.sh \
  storage/macos/com.ihv.chirpstack-archive-watchdog.plist \
  storage/macos/com.ihv.nextcloud-temp-audit.plist \
  common/values/time_helpers.py \
  storage/scripts/nextcloud_temp_files.py
# The first run before each LaunchAgent loads is a preflight. Its result does not block the
# install. The audit preflight scans when the cached audit is due, so it can take minutes.
printf '%s\n' "$watchdog_env" | remote_mac_install_launchagent \
  "$remote_env" \
  storage/macos/run-mac-watchdog.sh \
  "$remote_audit_runner" \
  storage/macos/com.ihv.nextcloud-temp-audit.plist \
  --run-first
printf '%s\n' "$watchdog_env" | remote_mac_install_launchagent \
  "$remote_env" \
  storage/macos/run-mac-watchdog.sh \
  "$remote_runner" \
  storage/macos/com.ihv.chirpstack-archive-watchdog.plist \
  --run-first

if [[ ${IHV_WATCHDOG_VALIDATE_EMAIL:-false} == true ]]; then
  remote_mac_run "$remote_runner" --validate-alert-delivery
fi

echo "Mac Studio archive watchdog and Nextcloud audit agent deployed without restarting" \
  "ChirpStack or either broker."
