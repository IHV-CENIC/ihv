#!/usr/bin/env bash
# Called by com.ihv.map-port-forwards. Keeps map ClusterIP services reachable locally.

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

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

pids=()

log() {
    printf '%s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

cleanup() {
    local pid
    for pid in "${pids[@]}"; do
        kill "${pid}" >/dev/null 2>&1 || true
    done
    wait >/dev/null 2>&1 || true
}

trap cleanup EXIT INT TERM

if ! command -v "${KUBECTL}" >/dev/null 2>&1; then
    log "kubectl not found in PATH"
    exit 1
fi

start_port_forward() {
    local label="$1"
    local service="$2"
    local local_port="$3"
    local remote_port="$4"

    if ! "${KUBECTL}" -n "${MAP_NAMESPACE}" get "svc/${service}" >/dev/null 2>&1; then
        log "skipping ${label}: service ${MAP_NAMESPACE}/${service} is not available"
        return 0
    fi

    log "starting ${label}: ${MAP_PORT_FORWARD_ADDRESS}:${local_port} -> svc/${service}:${remote_port}"
    "${KUBECTL}" -n "${MAP_NAMESPACE}" port-forward \
        --address "${MAP_PORT_FORWARD_ADDRESS}" \
        "svc/${service}" \
        "${local_port}:${remote_port}" &
    pids+=("$!")
}

start_port_forward "Dagster" "map-dagster-webserver" "${MAP_DAGSTER_LOCAL_PORT}" "3000"
start_port_forward "STAC API" "map-stac-api" "${MAP_STAC_API_LOCAL_PORT}" "8080"
start_port_forward "PostGIS" "map-postgis" "${MAP_POSTGIS_LOCAL_PORT}" "5432"

if [[ ${#pids[@]} -eq 0 ]]; then
    log "no map services were available to port-forward"
    exit 1
fi

log "map port-forwards are running; pids=${pids[*]}"

while true; do
    for pid in "${pids[@]}"; do
        if ! kill -0 "${pid}" >/dev/null 2>&1; then
            log "port-forward process ${pid} exited; restarting agent"
            exit 1
        fi
    done
    sleep 5
done
