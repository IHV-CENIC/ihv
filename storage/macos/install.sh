#!/usr/bin/env bash
# Install IHV macOS LaunchAgents on the field upload machine.
#
# Default mode installs all three agents:
#   com.ihv.s3-mount      - mounts the configured S3 bucket at /Volumes/ihv-s3 on login
#   com.ihv.s3-mountpoint - root helper that recreates /Volumes/ihv-s3 after reboot/sleep
#   com.ihv.cephfs-mount  - mounts CephFS WebDAV at ~/mnt/ihv-cephfs on login
#   com.ihv.nightly-upload - backs up /Volumes/ihv-studio-ext/IHV-UPLOAD to S3 at 02:00
#
# Purpose: Select the requested agent mode, load environment settings, and coordinate direct
#          macOS installation and summary owners.
# Usage: storage/macos/install.sh [--only-s3-mount|--only-cephfs-mount|--only-nightly|--only-upload-bisync|--only-media-landing|--only-nextcloud-push] [--install-rclone]
# Notes: Re-running is safe; selected LaunchAgents reload with the current checkout and log paths.

set -euo pipefail

# Include common Homebrew paths that a fresh interactive shell or sudo-installed rclone may use.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"

# shellcheck source=storage/scripts/s3_mount/s3_mount_paths.sh
source "${repo_root}/storage/scripts/s3_mount/s3_mount_paths.sh"

MACOS_INSTALL_SOURCE_DIR="${here}"
MACOS_INSTALL_REPO_ROOT="${repo_root}"
MACOS_INSTALL_AGENT_DIR="${HOME}/Library/LaunchAgents"
MACOS_INSTALL_LOGS_DIR="${HOME}/Library/Logs/ihv"
MACOS_INSTALL_SCRIPTS_DIR="${HOME}/Library/Scripts/ihv"
MACOS_INSTALL_DAEMON_DIR="/Library/LaunchDaemons"
MACOS_INSTALL_DAEMON_LOGS_DIR="/Library/Logs/ihv"
MACOS_INSTALL_DAEMON_SCRIPTS_DIR="/Library/Scripts/ihv"
MACOS_INSTALL_ENV_FILE="${HOME}/.config/ihv/upload.env"
MACOS_INSTALL_USER_NAME="$(id -un)"
MACOS_INSTALL_GROUP_NAME="$(id -gn)"

only_s3_mount=0
only_cephfs_mount=0
only_nightly=0
only_upload_bisync=0
only_media_landing=0
only_nextcloud_push=0
install_rclone=0

# shellcheck source=storage/macos/install_env_scaffolds.sh
source "${here}/install_env_scaffolds.sh"
# shellcheck source=storage/macos/install_macos_support.sh
source "${here}/install_macos_support.sh"
# shellcheck source=storage/macos/install_macos_summary.sh
source "${here}/install_macos_summary.sh"

usage() {
    cat <<'EOF'
Install IHV macOS LaunchAgents.

Usage:
  storage/macos/install.sh [--only-s3-mount|--only-cephfs-mount|--only-nightly|--only-upload-bisync|--only-media-landing|--only-nextcloud-push] [--install-rclone]

Options:
  --only-s3-mount  Install only com.ihv.s3-mount and its S3 env scaffold.
  --only-cephfs-mount
                   Install only com.ihv.cephfs-mount and its CephFS env scaffold.
  --only-nightly   Install only com.ihv.nightly-upload and its upload env scaffold.
  --only-upload-bisync
                   Install only the backup-Mac IHV-UPLOAD external/NVMe sync agent.
  --only-media-landing
                   Install only the backup-Mac agent that copies new IHV-UPLOAD files to S3
                   every 5 minutes. It uses the nightly payload venv. Install that first.
  --only-nextcloud-push
                   Install only the backup-Mac agent that pushes the trees one way to the
                   Nextcloud shares. Install it after the reviewed first sync, with the
                   Nextcloud client quit. It uses the nightly payload venv.
  --install-rclone Install rclone with the official installer when it is missing.
  -h, --help       Show this help text and exit.
EOF
}

parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --only-s3-mount)
                only_s3_mount=1
                ;;
            --only-cephfs-mount)
                only_cephfs_mount=1
                ;;
            --only-nightly)
                only_nightly=1
                ;;
            --only-upload-bisync)
                only_upload_bisync=1
                ;;
            --only-media-landing)
                only_media_landing=1
                ;;
            --only-nextcloud-push)
                only_nextcloud_push=1
                ;;
            --install-rclone)
                install_rclone=1
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                echo "Unknown argument: $1" >&2
                usage >&2
                exit 1
                ;;
        esac
        shift
    done

    local selected_modes=$((only_s3_mount + only_cephfs_mount + only_nightly + only_upload_bisync + only_media_landing + only_nextcloud_push))
    if [[ "${selected_modes}" -gt 1 ]]; then
        echo "Choose only one --only-* mode." >&2
        usage >&2
        exit 1
    fi
}

parse_args "$@"

install_s3_agent=1
install_cephfs_agent=1
install_nightly_agent=1
install_upload_bisync_agent=0
install_media_landing_agent=0
install_nextcloud_push_agent=0
install_mode='all'
if [[ "${only_s3_mount}" -eq 1 ]]; then
    install_cephfs_agent=0
    install_nightly_agent=0
    install_mode='s3'
elif [[ "${only_cephfs_mount}" -eq 1 ]]; then
    install_s3_agent=0
    install_nightly_agent=0
    install_mode='cephfs'
elif [[ "${only_nightly}" -eq 1 ]]; then
    install_s3_agent=0
    install_cephfs_agent=0
    install_mode='nightly'
elif [[ "${only_upload_bisync}" -eq 1 ]]; then
    install_s3_agent=0
    install_cephfs_agent=0
    install_nightly_agent=0
    install_upload_bisync_agent=1
    install_mode='upload-bisync'
elif [[ "${only_media_landing}" -eq 1 ]]; then
    install_s3_agent=0
    install_cephfs_agent=0
    install_nightly_agent=0
    install_media_landing_agent=1
    install_mode='media-landing'
elif [[ "${only_nextcloud_push}" -eq 1 ]]; then
    install_s3_agent=0
    install_cephfs_agent=0
    install_nightly_agent=0
    install_nextcloud_push_agent=1
    install_mode='nextcloud-push'
fi

macos_install_ensure_rclone_installed "${install_rclone}"
macos_install_warn_missing_prerequisites \
    "${install_s3_agent}" \
    "${install_cephfs_agent}" \
    "${install_nightly_agent}" \
    "${install_upload_bisync_agent}" \
    "${install_media_landing_agent}" \
    "${install_nextcloud_push_agent}"

mkdir -p \
    "${MACOS_INSTALL_AGENT_DIR}" \
    "${MACOS_INSTALL_LOGS_DIR}" \
    "${MACOS_INSTALL_SCRIPTS_DIR}" \
    "$(dirname "${MACOS_INSTALL_ENV_FILE}")"

create_env_scaffold_if_absent

# shellcheck disable=SC1090 # The configured environment file is user-managed.
source "${MACOS_INSTALL_ENV_FILE}"

S3_BUCKET="${S3_BUCKET:-ihv-s3}"
s3_mount_point="${IHV_MOUNT_POINT:-$(default_s3_mount_point "${S3_BUCKET}")}"
cephfs_mount_point="${CEPHFS_MOUNT_POINT:-${HOME}/mnt/ihv-cephfs}"
local_dir="${LOCAL_DIR:-/Volumes/ihv-studio-ext/IHV-UPLOAD}"
s3_prefix="${S3_PREFIX:-IHV_UPLOAD}"

if [[ "${install_s3_agent}" -eq 1 ]]; then
    macos_install_ensure_mount_point "${s3_mount_point}"
    macos_install_s3_mountpoint_daemon "${s3_mount_point}"
    macos_install_copy_s3_mount_helper
    macos_install_copy_wrapper_script "run-s3-mount.sh"
    macos_install_plist "com.ihv.s3-mount.plist.tpl"
fi

if [[ "${install_cephfs_agent}" -eq 1 ]]; then
    macos_install_ensure_mount_point "${cephfs_mount_point}"
    macos_install_copy_wrapper_script "run-cephfs-mount.sh"
    macos_install_plist "com.ihv.cephfs-mount.plist.tpl"
fi

if [[ "${install_nightly_agent}" -eq 1 ]]; then
    macos_install_nightly_payload
fi
if [[ "${install_upload_bisync_agent}" -eq 1 ]]; then
    macos_install_upload_bisync_payload
fi
if [[ "${install_media_landing_agent}" -eq 1 ]]; then
    macos_install_media_landing_payload
fi
if [[ "${install_nextcloud_push_agent}" -eq 1 ]]; then
    macos_install_nextcloud_push_payload
fi

uid="$(id -u)"
if [[ "${install_s3_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.s3-mount" "${uid}"
fi
if [[ "${install_cephfs_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.cephfs-mount" "${uid}"
fi
if [[ "${install_nightly_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.nightly-upload" "${uid}"
    macos_install_load_agent "com.ihv.checksum-audit" "${uid}"
    macos_install_load_agent "com.ihv.archive-parity" "${uid}"
fi
if [[ "${install_upload_bisync_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.ihv-upload-bisync" "${uid}"
fi
if [[ "${install_media_landing_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.media-landing" "${uid}"
fi
if [[ "${install_nextcloud_push_agent}" -eq 1 ]]; then
    macos_install_load_agent "com.ihv.nextcloud-push" "${uid}"
fi

macos_install_print_summary \
    "${install_mode}" \
    "${uid}" \
    "${MACOS_INSTALL_ENV_SCAFFOLD_CREATED}"
