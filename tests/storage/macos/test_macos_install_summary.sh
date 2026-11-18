#!/usr/bin/env bash

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
# shellcheck source=../../../storage/macos/install_macos_summary.sh
source "${repo_root}/storage/macos/install_macos_summary.sh"

MACOS_INSTALL_ENV_FILE="/tmp/ihv-upload.env"
MACOS_INSTALL_LOGS_DIR="/tmp/logs"
MACOS_INSTALL_DAEMON_LOGS_DIR="/tmp/daemon-logs"
S3_BUCKET="ihv-cenic"
s3_mount_point="/Volumes/ihv-s3"
cephfs_mount_point="/tmp/ihv-cephfs"
local_dir="/Volumes/ihv-studio-ext/IHV-UPLOAD"
s3_prefix="IHV_UPLOAD"

for install_mode in s3 cephfs nightly all; do
    retained_output="$(macos_install_print_summary "${install_mode}" 501 0)"
    [[ "${retained_output}" == *"Existing configuration retained:"* ]]
    [[ "${retained_output}" == *"No fresh-setup steps are needed."* ]]
    [[ "${retained_output}" != *"Next steps:"* ]]

    scaffold_output="$(macos_install_print_summary "${install_mode}" 501 1)"
    [[ "${scaffold_output}" == *"Next steps:"* ]]
done

printf 'macOS installer summary checks passed\n'
