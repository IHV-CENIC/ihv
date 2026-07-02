#!/usr/bin/env bash
# Install only the nightly local-volume upload LaunchAgent on macOS.
#
# This is the narrow entrypoint for backup Macs that do not have macFUSE and should not install
# Finder-visible S3 or CephFS mounts. It provisions only com.ihv.nightly-upload, creates the
# per-user upload env scaffold if needed, and requests the official rclone installer when rclone
# is missing.
#
# Usage:
#   cd /path/to/ihv-repo
#   storage/macos/install_nightly.sh

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "${here}/install.sh" --only-nightly --install-rclone "$@"
