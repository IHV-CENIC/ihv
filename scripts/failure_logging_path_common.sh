#!/bin/sh

# Purpose: Provide shared path, reason, and optional alert helpers for failure-log wrappers.
# Usage: source this file from POSIX shell or Bash wrapper scripts before writing bundles.
# Environment: SEND_FAILURE_ALERTS disables SMTP alerts when set to 0.
# Notes: Keep this file POSIX-compatible because both Bash and sh-only wrappers source it.

failure_log_require_command() {
    failure_log_required_command="$1"
    if ! command -v "${failure_log_required_command}" >/dev/null 2>&1; then
        echo "Missing required command: ${failure_log_required_command}" >&2
        return 1
    fi
}

failure_log_slugify_path_component() {
    value="$(printf '%s' "${1:-}" | tr -c 'A-Za-z0-9._-' '-' | sed 's/^-*//; s/-*$//')"
    if [ -z "${value}" ]; then
        printf 'unknown'
        return 0
    fi
    printf '%s' "${value}"
}

failure_log_normalize_prefix() {
    printf '%s' "${1:-}" | sed 's#^/*##; s#/*$##'
}

failure_log_object_prefix() {
    failure_log_prefix="$(failure_log_normalize_prefix "${1:-}")"
    failure_log_resource_type="$(failure_log_slugify_path_component "${2:-}")"
    failure_log_namespace="$(failure_log_slugify_path_component "${3:-}")"
    failure_log_resource_name="$(failure_log_slugify_path_component "${4:-}")"
    failure_log_timestamp="$(failure_log_slugify_path_component "${5:-}")"
    printf '%s/%s/%s/%s/%s' \
        "${failure_log_prefix}" \
        "${failure_log_resource_type}" \
        "${failure_log_namespace}" \
        "${failure_log_resource_name}" \
        "${failure_log_timestamp}"
}

failure_log_python_bin() {
    if command -v python3 >/dev/null 2>&1; then
        printf 'python3'
        return 0
    fi
    if command -v python >/dev/null 2>&1; then
        printf 'python'
        return 0
    fi
    return 1
}

failure_log_wrapped_command_reason() {
    printf 'wrapped command failed with exit code %s' "$1"
}

failure_log_run_alert_helper_if_enabled() {
    failure_log_alert_helper="$1"
    failure_log_alert_resource_type="$2"
    failure_log_alert_resource_name="$3"
    failure_log_alert_namespace="$4"
    failure_log_alert_status="$5"
    failure_log_alert_reason="$6"
    failure_log_alert_exit_code="${7:-}"
    failure_log_alert_details_file="${8:-}"

    if [ "${SEND_FAILURE_ALERTS:-1}" = "0" ]; then
        return 0
    fi
    if [ ! -f "${failure_log_alert_helper}" ]; then
        if [ "${failure_log_alert_status}" = "ok" ]; then
            return 0
        fi
        echo "WARNING: failure-alert helper not found: ${failure_log_alert_helper}" >&2
        return 0
    fi
    failure_log_alert_python_bin="$(failure_log_python_bin)" || {
        if [ "${failure_log_alert_status}" != "ok" ]; then
            echo "WARNING: Python runtime not found; skipping SMTP failure alert" >&2
        fi
        return 0
    }

    if [ -n "${failure_log_alert_details_file}" ]; then
        "${failure_log_alert_python_bin}" "${failure_log_alert_helper}" \
            "${failure_log_alert_resource_type}" \
            "${failure_log_alert_resource_name}" \
            "${failure_log_alert_namespace}" \
            --reason "${failure_log_alert_reason}" \
            --status "${failure_log_alert_status}" \
            --exit-code "${failure_log_alert_exit_code}" \
            --details-file "${failure_log_alert_details_file}" || true
        return 0
    fi

    "${failure_log_alert_python_bin}" "${failure_log_alert_helper}" \
        "${failure_log_alert_resource_type}" \
        "${failure_log_alert_resource_name}" \
        "${failure_log_alert_namespace}" \
        --reason "${failure_log_alert_reason}" \
        --status "${failure_log_alert_status}" \
        --exit-code "${failure_log_alert_exit_code}" || true
}

failure_log_send_wrapped_command_alert_if_enabled() {
    failure_log_alert_helper="$1"
    failure_log_alert_resource_type="$2"
    failure_log_alert_resource_name="$3"
    failure_log_alert_namespace="$4"
    failure_log_alert_exit_code="$5"
    failure_log_alert_details_file="${6:-}"
    failure_log_alert_reason="$(failure_log_wrapped_command_reason "${failure_log_alert_exit_code}")"

    failure_log_run_alert_helper_if_enabled \
        "${failure_log_alert_helper}" \
        "${failure_log_alert_resource_type}" \
        "${failure_log_alert_resource_name}" \
        "${failure_log_alert_namespace}" \
        "failing" \
        "${failure_log_alert_reason}" \
        "${failure_log_alert_exit_code}" \
        "${failure_log_alert_details_file}"
}

failure_log_record_wrapped_command_ok_if_enabled() {
    failure_log_run_alert_helper_if_enabled \
        "$1" \
        "$2" \
        "$3" \
        "$4" \
        "ok" \
        "wrapped command succeeded" \
        "0"
}
