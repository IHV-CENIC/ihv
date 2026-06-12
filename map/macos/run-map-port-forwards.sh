#!/usr/bin/env bash
# Keep the map ClusterIP services reachable from a local macOS workstation.
#
# Usage:
#   ./map/macos/run-map-port-forwards.sh
#
# The `com.ihv.map-port-forwards` LaunchAgent runs this only when manually started. Each
# service tunnel is supervised independently so a Dagster pod restart does not take down the
# STAC/PostGIS forwards or require a manual kickstart.

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

# Allow per-user overrides without editing the installed LaunchAgent wrapper.
env_file="${HOME}/.config/ihv/map-port-forwards.env"
if [[ -f "${env_file}" ]]; then
    # shellcheck disable=SC1090
    source "${env_file}"
fi

KUBECTL="${KUBECTL:-kubectl}"
MAP_NAMESPACE="${MAP_NAMESPACE:-ihv-cenic}"
MAP_PORT_FORWARD_ADDRESS="${MAP_PORT_FORWARD_ADDRESS:-127.0.0.1}"
MAP_DAGSTER_LOCAL_PORT="${MAP_DAGSTER_LOCAL_PORT:-13000}"
MAP_STAC_API_LOCAL_PORT="${MAP_STAC_API_LOCAL_PORT:-8080}"
MAP_POSTGIS_LOCAL_PORT="${MAP_POSTGIS_LOCAL_PORT:-15432}"
MAP_DAGSTER_PVC_WEBDAV_FORWARD_ENABLED="${MAP_DAGSTER_PVC_WEBDAV_FORWARD_ENABLED:-0}"
MAP_DAGSTER_PVC_WEBDAV_LOCAL_PORT="${MAP_DAGSTER_PVC_WEBDAV_LOCAL_PORT:-18080}"
MAP_DAGSTER_PVC_WEBDAV_SERVICE="${MAP_DAGSTER_PVC_WEBDAV_SERVICE:-ihv-dagster-webdav}"
MAP_DAGSTER_REPORTS_MOUNT_ENABLED="${MAP_DAGSTER_REPORTS_MOUNT_ENABLED:-1}"
MAP_DAGSTER_REPORTS_REMOTE="${MAP_DAGSTER_REPORTS_REMOTE:-map-dagster-pvc:map-ingestion/reports}"
MAP_DAGSTER_REPORTS_MOUNT_POINT="${MAP_DAGSTER_REPORTS_MOUNT_POINT:-${HOME}/mnt/map-dagster-reports}"
MAP_DAGSTER_REPORTS_VOLNAME="${MAP_DAGSTER_REPORTS_VOLNAME:-map-dagster-reports}"
MAP_PORT_FORWARD_RESTART_SECONDS="${MAP_PORT_FORWARD_RESTART_SECONDS:-5}"

pids=()

log() {
    printf '%s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

cleanup() {
    local pid
    log "stopping map port-forward supervisor"
    for pid in "${pids[@]}"; do
        kill "${pid}" >/dev/null 2>&1 || true
    done
    wait >/dev/null 2>&1 || true
    unmount_path "${MAP_DAGSTER_REPORTS_MOUNT_POINT}"
}

trap cleanup EXIT INT TERM

if ! command -v "${KUBECTL}" >/dev/null 2>&1; then
    log "kubectl not found in PATH"
    exit 1
fi

unmount_path() {
    local path="$1"

    if mount | grep -qF " ${path} "; then
        log "unmounting ${path}"
        umount -f "${path}" >/dev/null 2>&1 || true
    fi
}

supervise_port_forward() {
    local label="$1"
    local service="$2"
    local local_port="$3"
    local remote_port="$4"
    local status

    while true; do
        if ! "${KUBECTL}" -n "${MAP_NAMESPACE}" get "svc/${service}" >/dev/null 2>&1; then
            log "waiting for ${label}: service ${MAP_NAMESPACE}/${service} is not available"
            sleep "${MAP_PORT_FORWARD_RESTART_SECONDS}"
            continue
        fi

        log "starting ${label}: ${MAP_PORT_FORWARD_ADDRESS}:${local_port} -> svc/${service}:${remote_port}"
        set +e
        "${KUBECTL}" -n "${MAP_NAMESPACE}" port-forward \
            --address "${MAP_PORT_FORWARD_ADDRESS}" \
            "svc/${service}" \
            "${local_port}:${remote_port}"
        status=$?
        set -e
        log "${label} port-forward exited with status ${status}; restarting in ${MAP_PORT_FORWARD_RESTART_SECONDS}s"
        sleep "${MAP_PORT_FORWARD_RESTART_SECONDS}"
    done
}

supervise_rclone_mount() {
    local status

    if [[ "${MAP_DAGSTER_REPORTS_MOUNT_ENABLED}" != "1" ]]; then
        log "Dagster reports rclone mount disabled"
        return
    fi
    if ! command -v rclone >/dev/null 2>&1; then
        log "rclone not found in PATH; Dagster reports mount disabled"
        return
    fi

    mkdir -p "${MAP_DAGSTER_REPORTS_MOUNT_POINT}"
    while true; do
        if mount | grep -qF " ${MAP_DAGSTER_REPORTS_MOUNT_POINT} "; then
            if ls "${MAP_DAGSTER_REPORTS_MOUNT_POINT}" >/dev/null 2>&1; then
                sleep "${MAP_PORT_FORWARD_RESTART_SECONDS}"
                continue
            fi
            log "Dagster reports mount is stale"
            unmount_path "${MAP_DAGSTER_REPORTS_MOUNT_POINT}"
        fi

        if ! rclone lsf "${MAP_DAGSTER_REPORTS_REMOTE}" --max-depth 1 >/dev/null 2>&1; then
            log "waiting for Dagster reports remote ${MAP_DAGSTER_REPORTS_REMOTE}"
            sleep "${MAP_PORT_FORWARD_RESTART_SECONDS}"
            continue
        fi

        log "mounting Dagster reports: ${MAP_DAGSTER_REPORTS_REMOTE} -> ${MAP_DAGSTER_REPORTS_MOUNT_POINT}"
        set +e
        rclone mount "${MAP_DAGSTER_REPORTS_REMOTE}" "${MAP_DAGSTER_REPORTS_MOUNT_POINT}" \
            --volname "${MAP_DAGSTER_REPORTS_VOLNAME}" \
            --vfs-cache-mode writes \
            --dir-cache-time 30s \
            --poll-interval 0 \
            --log-level INFO
        status=$?
        set -e
        log "Dagster reports rclone mount exited with status ${status}; restarting in ${MAP_PORT_FORWARD_RESTART_SECONDS}s"
        unmount_path "${MAP_DAGSTER_REPORTS_MOUNT_POINT}"
        sleep "${MAP_PORT_FORWARD_RESTART_SECONDS}"
    done
}

supervise_port_forward "Dagster" "map-dagster-webserver" "${MAP_DAGSTER_LOCAL_PORT}" "3000" &
pids+=("$!")
supervise_port_forward "STAC API" "map-stac-api" "${MAP_STAC_API_LOCAL_PORT}" "8080" &
pids+=("$!")
supervise_port_forward "PostGIS" "map-postgis" "${MAP_POSTGIS_LOCAL_PORT}" "5432" &
pids+=("$!")
if [[ "${MAP_DAGSTER_PVC_WEBDAV_FORWARD_ENABLED}" == "1" ]]; then
    supervise_port_forward "Dagster PVC WebDAV" "${MAP_DAGSTER_PVC_WEBDAV_SERVICE}" "${MAP_DAGSTER_PVC_WEBDAV_LOCAL_PORT}" "8080" &
    pids+=("$!")
else
    log "Dagster PVC WebDAV port-forward disabled; reports mount should use persistent WebDAV"
fi
supervise_rclone_mount &
pids+=("$!")

log "map port-forward supervisors are running; pids=${pids[*]}"
wait
