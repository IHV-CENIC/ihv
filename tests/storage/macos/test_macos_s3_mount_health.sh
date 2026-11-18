#!/usr/bin/env bash

set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../../storage/macos/s3_mount_health.sh
# shellcheck disable=SC1091
source "${script_dir}/../../../storage/macos/s3_mount_health.sh"

mount() {
    printf ':s3{test}:ihv-cenic on /Volumes/ihv-s3 (macfuse, nodev)\n'
}

# shellcheck disable=SC2329
df() {
    cat <<'EOF'
Filesystem 1024-blocks Used Available Capacity Mounted on
:s3{test}:ihv-cenic 1048576 0 1048576 0% /Volumes/ihv-s3
EOF
}

if ! s3_mount_health_check /Volumes/ihv-s3; then
    printf 'healthy mount was rejected: %s\n' "${S3_MOUNT_HEALTH_REASON}" >&2
    exit 1
fi

# shellcheck disable=SC2329
df() {
    cat <<'EOF'
Filesystem 1024-blocks Used Available Capacity Mounted on
:s3{test}:ihv-cenic 0 0 0 100% /Volumes/ihv-s3
EOF
}

if s3_mount_health_check /Volumes/ihv-s3; then
    printf 'zero-capacity mount was accepted\n' >&2
    exit 1
fi
[[ "${S3_MOUNT_HEALTH_REASON}" == *"zero or invalid capacity"* ]]

# shellcheck disable=SC2329
df() {
    printf 'df: /Volumes/ihv-s3: Device not configured\n' >&2
    return 1
}

if s3_mount_health_check /Volumes/ihv-s3; then
    printf 'Device not configured mount was accepted\n' >&2
    exit 1
fi
[[ "${S3_MOUNT_HEALTH_REASON}" == *"Device not configured"* ]]

printf 'macOS S3 mount health checks passed\n'
