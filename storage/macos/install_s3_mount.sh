#!/usr/bin/env bash
# Install only the local S3 mount LaunchAgent on macOS.
#
# This is the narrow entrypoint for the field-machine workflow that only needs the Finder-visible
# S3 mount. It provisions the S3 LaunchAgent, creates the per-user env scaffold if needed, and
# requests the official rclone installer when rclone is missing.
#
# Usage:
#   cd /path/to/ihv-repo
#   storage/macos/install_s3_mount.sh

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "${here}/install.sh" --only-s3-mount --install-rclone "$@"
