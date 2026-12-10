#!/usr/bin/env bash

# Purpose: Read decoded values from one Kubernetes Secret for Bash operator scripts.
# Usage: Source this file, then call k8s_secret_value or k8s_secret_fill_unset_env.
# Requires: kubectl with read access to the Secret's namespace.
# Side effects: Sourcing only defines the two functions. Each function lists its own effects.
# Exit: Each function documents its own status.
# Notes: kubectl decodes each value with its go-template base64decode function. The same call
#   therefore works on GNU, BSD/macOS, and BusyBox hosts, with no local base64 tool.

# k8s_secret_value prints one decoded Secret value.
# Args:
#   $1: namespace that holds the Secret.
#   $2: Secret name.
#   $3: data key to read.
# Prints:
#   The decoded value, or nothing when the Secret has no such key.
# Exit:
#   The kubectl status. A missing Secret or a failed read returns nonzero.
k8s_secret_value() {
    local namespace="$1"
    local secret_name="$2"
    local key="$3"

    # The outer "with .data" skips a Secret that has no data, where "index" would fail. Secret
    # keys hold only letters, digits, "-", "_", and ".", so the quoted key needs no escaping.
    kubectl -n "${namespace}" get secret "${secret_name}" \
        -o "go-template={{with .data}}{{with index . \"${key}\"}}{{base64decode .}}{{end}}{{end}}"
}

# k8s_secret_fill_unset_env exports each named variable that is unset or empty from the Secret.
# Args:
#   $1: namespace that holds the Secret.
#   $2: Secret name.
#   $3...: VARIABLE or VARIABLE=KEY. A bare VARIABLE reads the data key of the same name.
# Side effects:
#   Exports each variable it fills. A value already in the environment stays, so a caller can
#   override one value for one run. A failed read exports an empty value, and the caller must
#   check each value it needs.
# Exit:
#   0. A failed read does not stop a caller that runs with "set -e".
k8s_secret_fill_unset_env() {
    # The prefixed locals cannot hide a caller variable that printf -v must assign.
    local _k8s_secret_namespace="$1"
    local _k8s_secret_name="$2"
    local _k8s_secret_pair _k8s_secret_variable _k8s_secret_key
    shift 2

    for _k8s_secret_pair in "$@"; do
        _k8s_secret_variable="${_k8s_secret_pair%%=*}"
        _k8s_secret_key="${_k8s_secret_pair#*=}"
        if [[ -z "${!_k8s_secret_variable:-}" ]]; then
            printf -v "${_k8s_secret_variable}" '%s' "$(
                k8s_secret_value "${_k8s_secret_namespace}" "${_k8s_secret_name}" \
                    "${_k8s_secret_key}" 2>/dev/null || true
            )"
            export "${_k8s_secret_variable?}"
        fi
    done
}
