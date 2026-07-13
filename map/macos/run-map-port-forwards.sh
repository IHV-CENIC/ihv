#!/usr/bin/env bash
# Keep the map ClusterIP services reachable from a local macOS workstation.
#
# Purpose:
#   Supervise independent kubectl port-forwards for Dagster, the STAC API, and PostGIS. Optionally
#   supervise the rclone mount that exposes Dagster reports through the WebDAV service.
#
# Usage:
#   ./map/macos/run-map-port-forwards.sh
#
# Configuration:
#   The script sources ~/.config/ihv/map-port-forwards.env when present. Supported settings are
#   KUBECTL, MAP_NAMESPACE, MAP_PORT_FORWARD_ADDRESS, MAP_DAGSTER_LOCAL_PORT,
#   MAP_STAC_API_LOCAL_PORT, MAP_POSTGIS_LOCAL_PORT, MAP_PORT_FORWARD_RESTART_SECONDS, and the
#   MAP_DAGSTER_REPORTS_* mount settings. Defaults are namespace ihv-cenic, loopback address
#   127.0.0.1, local ports 13000/8080/15432, and a five-second restart delay.
#
# Outputs and side effects:
#   Keeps loopback listeners and, when enabled, a local rclone mount running until stopped. It
#   logs UTC status lines to stdout/stderr (the LaunchAgent redirects both to its log), cleans up
#   child processes and the reports mount on exit, and does not apply or mutate Kubernetes objects.
#
# Exit behavior:
#   Exits nonzero when kubectl is unavailable. Otherwise it remains in the supervisor loop until
#   interrupted or terminated; individual port-forward failures are logged and retried.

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
MAP_DAGSTER_REPORTS_MOUNT_ENABLED="${MAP_DAGSTER_REPORTS_MOUNT_ENABLED:-1}"
MAP_DAGSTER_REPORTS_REMOTE="${MAP_DAGSTER_REPORTS_REMOTE:-map-dagster-pvc:map-ingestion/reports}"
MAP_DAGSTER_REPORTS_MOUNT_POINT="${MAP_DAGSTER_REPORTS_MOUNT_POINT:-${HOME}/mnt/map-dagster-reports}"
MAP_DAGSTER_REPORTS_VOLNAME="${MAP_DAGSTER_REPORTS_VOLNAME:-map-dagster-reports}"
MAP_PORT_FORWARD_RESTART_SECONDS="${MAP_PORT_FORWARD_RESTART_SECONDS:-5}"

pids=()

log() {
    printf '%s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

unmount_path() {
    local path="$1"

    if mount | grep -qF " ${path} "; then
        log "unmounting ${path}"
        umount -f "${path}" >/dev/null 2>&1 || true
    fi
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

supervise_port_forward() {
    local label="$1"
    local service="$2"
    local local_port="$3"
    local remote_port="$4"
    local status

    # Each service owns its own retry loop so one unavailable cluster service does not interrupt
    # the other local endpoints.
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
            # FUSE mounts can remain visible after rclone exits; remove the stale mount before
            # attempting to establish a fresh one.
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
supervise_rclone_mount &
pids+=("$!")

log "map port-forward supervisors are running; pids=${pids[*]}"
wait
