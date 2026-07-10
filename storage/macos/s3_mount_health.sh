#!/usr/bin/env bash
# Health checks for the Finder-visible macOS S3 FUSE mount.
#
# This file is sourced by ensure-s3-mountpoint.sh. Keep the probe local: it must distinguish a
# live FUSE mount from a stale mount without making another S3 request from the root daemon.

S3_MOUNT_HEALTH_REASON=""

s3_mount_is_active() {
    local mount_point="$1"
    mount | grep -qF " ${mount_point} "
}

s3_mount_health_check() {
    local mount_point="$1"
    local output_file df_fields total_blocks

    S3_MOUNT_HEALTH_REASON=""
    if ! s3_mount_is_active "${mount_point}"; then
        S3_MOUNT_HEALTH_REASON="mount is not active"
        return 1
    fi

    output_file="$(mktemp -t ihv-s3-mount-health.XXXXXX)"
    if ! _s3_mount_health_run_bounded "${output_file}" df -kP "${mount_point}"; then
        if grep -qi "Device not configured" "${output_file}"; then
            S3_MOUNT_HEALTH_REASON="FUSE returned Device not configured"
            rm -f "${output_file}"
            return 1
        fi
        S3_MOUNT_HEALTH_REASON="df probe failed: $(_s3_mount_health_compact_file "${output_file}")"
        rm -f "${output_file}"
        return 1
    fi

    if grep -qi "Device not configured" "${output_file}"; then
        S3_MOUNT_HEALTH_REASON="FUSE returned Device not configured"
        rm -f "${output_file}"
        return 1
    fi

    df_fields="$(awk 'END { print $2, $3, $4 }' "${output_file}")"
    read -r total_blocks _used_blocks _available_blocks <<<"${df_fields}"
    rm -f "${output_file}"
    # This reason is consumed by the sourced caller after the function returns nonzero.
    # shellcheck disable=SC2034
    if [[ ! "${total_blocks:-}" =~ ^[0-9]+$ || "${total_blocks}" -le 0 ]]; then
        S3_MOUNT_HEALTH_REASON="FUSE mount reports zero or invalid capacity"
        return 1
    fi
    return 0
}

_s3_mount_health_run_bounded() {
    local output_file="$1"
    local timeout_seconds="${S3_MOUNT_HEALTH_TIMEOUT_SECONDS:-5}"
    local process_id elapsed

    if [[ ! "${timeout_seconds}" =~ ^[1-9][0-9]*$ ]]; then
        timeout_seconds=5
    fi

    shift
    "$@" >"${output_file}" 2>&1 &
    process_id=$!
    elapsed=0
    while (( elapsed < timeout_seconds )); do
        if ! kill -0 "${process_id}" 2>/dev/null; then
            wait "${process_id}"
            return $?
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done

    kill "${process_id}" 2>/dev/null || true
    wait "${process_id}" 2>/dev/null || true
    printf 'health probe timed out after %ss' "${timeout_seconds}" >"${output_file}"
    return 124
}

_s3_mount_health_compact_file() {
    tr '\n' ' ' <"$1" | sed 's/[[:space:]]\+/ /g; s/^ //; s/ $//'
}
