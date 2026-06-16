#!/usr/bin/env bash
# Install only the local CephFS WebDAV mount LaunchAgent on macOS.
#
# This is the narrow entrypoint for operators who need the CephFS WebDAV mount without the
# Finder-visible S3 mount or the nightly upload agent. It provisions the CephFS LaunchAgent,
# creates the per-user env scaffold if needed, and requests the official rclone installer when
# rclone is missing.
#
# Usage:
#   cd /path/to/ihv-repo
#   storage/macos/install_cephfs_mount.sh

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "${here}/install.sh" --only-cephfs-mount --install-rclone "$@"
