#!/bin/sh

# Shared path helpers for failure-log bundle writers.

failure_log_slugify_path_component() {
    value="$(printf '%s' "${1:-}" | tr -c 'A-Za-z0-9._-' '-' | sed 's/^-*//; s/-*$//')"
    if [ -z "${value}" ]; then
        printf 'unknown'
        return 0
    fi
    printf '%s' "${value}"
}
