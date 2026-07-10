#!/usr/bin/env bash
# Install IHV macOS LaunchAgents on the field upload machine.
#
# Default mode installs all three agents:
#   com.ihv.s3-mount     — mounts the configured S3 bucket at /Volumes/ihv-s3 on login
#                           (r/w via rclone)
#   com.ihv.s3-mountpoint — root helper that recreates /Volumes/ihv-s3 after reboot/sleep
#   com.ihv.cephfs-mount — mounts CephFS WebDAV at ~/mnt/ihv-cephfs on login (r/w via rclone)
#   com.ihv.nightly-upload — backs up /Volumes/ihv-cenic-nvme/IHV-UPLOAD to S3 at 02:00
#
# Narrow install modes are available via:
#   storage/macos/install.sh --only-s3-mount --install-rclone
#   storage/macos/install_s3_mount.sh
#   storage/macos/install.sh --only-cephfs-mount --install-rclone
#   storage/macos/install_cephfs_mount.sh
#   storage/macos/install.sh --only-nightly --install-rclone
#   storage/macos/install_nightly.sh
#
# Re-running is safe; the installer reloads the selected agents and refreshes their plists when
# the repo path or logs directory changes.

set -euo pipefail

# Include common Homebrew paths that a fresh interactive shell or sudo-installed rclone may use.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../scripts/s3_mount_paths.sh
source "${repo_root}/storage/scripts/s3_mount_paths.sh"

agent_dir="${HOME}/Library/LaunchAgents"
logs_dir="${HOME}/Library/Logs/ihv"
scripts_dir="${HOME}/Library/Scripts/ihv"
daemon_dir="/Library/LaunchDaemons"
daemon_logs_dir="/Library/Logs/ihv"
daemon_scripts_dir="/Library/Scripts/ihv"
env_file="${HOME}/.config/ihv/upload.env"
user_name="$(id -un)"
group_name="$(id -gn)"
only_s3_mount=0
only_cephfs_mount=0
only_nightly=0
install_rclone=0

usage() {
    cat <<'EOF'
Install IHV macOS LaunchAgents.

Usage:
  storage/macos/install.sh [--only-s3-mount|--only-cephfs-mount|--only-nightly] [--install-rclone]
  storage/macos/install_s3_mount.sh
  storage/macos/install_cephfs_mount.sh
  storage/macos/install_nightly.sh

Options:
  --only-s3-mount  Install only com.ihv.s3-mount and its S3 env scaffold.
  --only-cephfs-mount
                   Install only com.ihv.cephfs-mount and its CephFS env scaffold.
  --only-nightly   Install only com.ihv.nightly-upload and its upload env scaffold.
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

    local selected_modes=$((only_s3_mount + only_cephfs_mount + only_nightly))
    if [[ "${selected_modes}" -gt 1 ]]; then
        echo "Choose only one of --only-s3-mount, --only-cephfs-mount, or --only-nightly." >&2
        usage >&2
        exit 1
    fi
}

ensure_mount_point() {
    local mount_point="$1"

    if mkdir -p "${mount_point}" 2>/dev/null; then
        return 0
    fi

    # /Volumes is root-owned on macOS, so first-time provisioning there needs a one-time sudo
    # handoff before the LaunchAgent can mount as the logged-in user.
    if [[ "${mount_point}" == /Volumes/* ]]; then
        echo "Creating /Volumes mount point with sudo: ${mount_point}"
        sudo mkdir -p "${mount_point}"
        sudo chown "${user_name}:${group_name}" "${mount_point}"
        sudo chmod 755 "${mount_point}"
        return 0
    fi

    echo "ERROR: Failed to create mount point: ${mount_point}" >&2
    return 1
}

has_macfuse() {
    [[ -e /Library/Filesystems/macfuse.fs ]] || command -v mount_macfuse >/dev/null 2>&1
}

ensure_rclone_installed() {
    if command -v rclone >/dev/null 2>&1; then
        return 0
    fi

    if [[ "${install_rclone}" -ne 1 ]]; then
        return 0
    fi

    if ! command -v curl >/dev/null 2>&1; then
        echo "ERROR: curl is required to install rclone automatically." >&2
        exit 1
    fi

    echo "Installing rclone with the official installer..."
    sudo -v
    curl https://rclone.org/install.sh | sudo bash
    hash -r

    if ! command -v rclone >/dev/null 2>&1; then
        echo "ERROR: rclone is still not on PATH after running the installer." >&2
        exit 1
    fi
}

warn_missing_prerequisites() {
    local missing=()

    if [[ "${install_s3_agent}" -eq 1 || "${install_cephfs_agent}" -eq 1 || \
        "${install_nightly_agent}" -eq 1 ]]; then
        if ! command -v rclone >/dev/null 2>&1; then
            missing+=("rclone  (rerun with --install-rclone or install from rclone.org)")
        fi
    fi

    if [[ "${install_s3_agent}" -eq 1 || "${install_cephfs_agent}" -eq 1 ]]; then
        if ! has_macfuse; then
            missing+=("macFUSE  (brew install --cask macfuse; reboot may be required)")
        fi
    fi

    if [[ "${install_nightly_agent}" -eq 1 ]]; then
        if ! command -v aws >/dev/null 2>&1; then
            missing+=("awscli  (brew install awscli)")
        fi
        if ! command -v python3 >/dev/null 2>&1; then
            missing+=("python3  (brew install python)")
        fi
    fi

    if [[ ${#missing[@]} -eq 0 ]]; then
        return 0
    fi

    echo "WARNING: the following tools are not in PATH (install before using the selected agents):" >&2
    for item in "${missing[@]}"; do
        echo "  • ${item}" >&2
    done
    echo >&2
}

write_s3_only_env_scaffold() {
    cat >"${env_file}" <<'EOF'
# IHV S3 mount credentials — edit before first use.
# Keep this file private (chmod 600).
#
# Required for the local S3 LaunchAgent mount:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-s3
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# S3 mount options:
# IHV_MOUNT_POINT=/Volumes/ihv-s3   # default mount point; change only to override
EOF
}

write_cephfs_only_env_scaffold() {
    cat >"${env_file}" <<'EOF'
# IHV CephFS WebDAV mount credentials - edit before first use.
# Keep this file private (chmod 600).
#
# Required for the local CephFS LaunchAgent mount:
# Set the values from storage/k8s/cephfs-webdav-credentials.yaml
WEBDAV_URL=https://cephfs-ihv-cenic.nrp-nautilus.io
WEBDAV_USER=
WEBDAV_PASS=

# CephFS mount options:
# CEPHFS_MOUNT_POINT=${HOME}/mnt/ihv-cephfs  # uncomment to override mount point
EOF
}

write_nightly_only_env_scaffold() {
    cat >"${env_file}" <<'EOF'
# IHV nightly upload credentials - edit before first use.
# Keep this file private (chmod 600).
#
# Required for local backup upload and pre-upload reconcile:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Local backup source and S3 destination:
LOCAL_DIR=/Volumes/ihv-cenic-nvme/IHV-UPLOAD
S3_PREFIX=IHV_UPLOAD  # historical destination prefix inside the bucket
DELETE_REMOVED=0    # nightly wrapper clears this before upload
EXPECTED_VOLUME_NAME=ihv-cenic-nvme  # volume name guard; device check is optional
# EXPECTED_VOLUME_DEVICE=   # uncomment and set if you also want to pin the disk identifier

# Pre-upload reconcile options:
# PREUPLOAD_RECONCILE=1
# PREUPLOAD_RECONCILE_DRY_RUN=0
# PREUPLOAD_RECONCILE_REQUIRED=0
# PREUPLOAD_RECONCILE_QUARANTINE_ROOT=/Volumes/ihv-cenic-nvme/IHV-UPLOAD-QUARANTINE
# SORTING_COPY_REPORT_URI=          # default: latest stable Dagster sorting-copy-report.json
# SORTED_MISMATCH_REPORT_URI=       # default: latest stable sorted-mismatch apply report
EOF
}

write_full_env_scaffold() {
    cat >"${env_file}" <<'EOF'
# IHV upload machine credentials — edit before first use.
# Keep this file private (chmod 600).
#
# Required for S3 upload and mount:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-s3
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Local backup source and S3 destination:
LOCAL_DIR=/Volumes/ihv-cenic-nvme/IHV-UPLOAD
S3_PREFIX=IHV_UPLOAD  # historical destination prefix inside the bucket
DELETE_REMOVED=0    # set to 1 only when S3 should exactly mirror LOCAL_DIR
EXPECTED_VOLUME_NAME=ihv-cenic-nvme  # volume name guard (disk identifiers can change; device check is optional)
# EXPECTED_VOLUME_DEVICE=   # uncomment and set if you also want to pin the disk identifier

# S3 mount options:
# IHV_MOUNT_POINT=/Volumes/ihv-s3   # default mount point; change only to override

# CephFS WebDAV mount (com.ihv.cephfs-mount):
# Set the values from storage/k8s/cephfs-webdav-credentials.yaml
WEBDAV_URL=https://cephfs-ihv-cenic.nrp-nautilus.io
WEBDAV_USER=
WEBDAV_PASS=
# CEPHFS_MOUNT_POINT=${HOME}/mnt/ihv-cephfs  # uncomment to override mount point
EOF
}

create_env_scaffold_if_absent() {
    if [[ -f "${env_file}" ]]; then
        echo "Existing env file found: ${env_file} (not modified)"
        return 0
    fi

    # Seed one editable per-user config file so credentials and mount paths can change without
    # rewriting the installed plists or wrapper scripts under ~/Library/Scripts.
    if [[ "${only_s3_mount}" -eq 1 ]]; then
        write_s3_only_env_scaffold
        chmod 600 "${env_file}"
        echo "Created S3 mount credential scaffold: ${env_file}"
        echo "  → Fill in AWS credentials before starting com.ihv.s3-mount."
        return 0
    fi

    if [[ "${only_cephfs_mount}" -eq 1 ]]; then
        write_cephfs_only_env_scaffold
        chmod 600 "${env_file}"
        echo "Created CephFS mount credential scaffold: ${env_file}"
        echo "  → Fill in WEBDAV_URL, WEBDAV_USER, and WEBDAV_PASS before starting com.ihv.cephfs-mount."
        return 0
    fi

    if [[ "${only_nightly}" -eq 1 ]]; then
        write_nightly_only_env_scaffold
        chmod 600 "${env_file}"
        echo "Created nightly upload credential scaffold: ${env_file}"
        echo "  → Fill in AWS credentials before starting com.ihv.nightly-upload."
        return 0
    fi

    write_full_env_scaffold
    chmod 600 "${env_file}"
    echo "Created credential scaffold: ${env_file}"
    echo "  → Fill in AWS credentials before the S3 mount or nightly backup runs."
    echo "  → Fill in WEBDAV_URL, WEBDAV_USER, and WEBDAV_PASS before mounting CephFS."
}

copy_wrapper_script() {
    local script_name="$1"

    # Keep launchd pointed at a stable per-user script directory instead of the repo checkout
    # path, which may live under Downloads or move after installation.
    cp "${here}/${script_name}" "${scripts_dir}/${script_name}"
    chmod +x "${scripts_dir}/${script_name}"
}

copy_s3_mount_helper() {
    cp "${repo_root}/storage/scripts/s3_mount_paths.sh" "${scripts_dir}/s3_mount_paths.sh"
    chmod +x "${scripts_dir}/s3_mount_paths.sh"
}

install_plist() {
    local template_name="$1"
    local label="${template_name%.plist.tpl}"
    local destination_plist="${agent_dir}/${label}.plist"

    sed \
        -e "s|@@REPO_ROOT@@|${repo_root}|g" \
        -e "s|@@LOGS_DIR@@|${logs_dir}|g" \
        -e "s|@@SCRIPTS_DIR@@|${scripts_dir}|g" \
        "${here}/${template_name}" >"${destination_plist}"

    echo "Installed plist: ${destination_plist}"
}

install_s3_mountpoint_daemon() {
    local label="com.ihv.s3-mountpoint"
    local destination_plist="${daemon_dir}/${label}.plist"
    local rendered_plist

    if [[ "${s3_mount_point}" != /Volumes/* ]]; then
        return 0
    fi

    echo "Installing root mountpoint keeper: ${label}"
    sudo mkdir -p "${daemon_dir}" "${daemon_logs_dir}" "${daemon_scripts_dir}"
    sudo cp "${here}/ensure-s3-mountpoint.sh" \
        "${daemon_scripts_dir}/ensure-s3-mountpoint.sh"
    sudo chmod 755 "${daemon_scripts_dir}/ensure-s3-mountpoint.sh"
    sudo chown root:wheel "${daemon_scripts_dir}/ensure-s3-mountpoint.sh"

    rendered_plist="$(mktemp)"
    sed \
        -e "s|@@DAEMON_SCRIPTS_DIR@@|${daemon_scripts_dir}|g" \
        -e "s|@@DAEMON_LOGS_DIR@@|${daemon_logs_dir}|g" \
        -e "s|@@S3_MOUNT_POINT@@|${s3_mount_point}|g" \
        -e "s|@@USER_NAME@@|${user_name}|g" \
        -e "s|@@GROUP_NAME@@|${group_name}|g" \
        "${here}/${label}.plist.tpl" >"${rendered_plist}"
    sudo cp "${rendered_plist}" "${destination_plist}"
    rm -f "${rendered_plist}"
    sudo chown root:wheel "${destination_plist}"
    sudo chmod 644 "${destination_plist}"

    sudo launchctl bootout "system/${label}" 2>/dev/null || true
    sudo launchctl bootstrap system "${destination_plist}"
    sudo launchctl kickstart -k "system/${label}" 2>/dev/null || true
    echo "Loaded daemon: ${label}"
}

load_agent() {
    local label="$1"
    local uid="$2"
    local plist="${agent_dir}/${label}.plist"

    # Bootout first so reruns update existing agents in place even if the repo path or logs dir
    # changed since the last install.
    launchctl bootout "gui/${uid}/${label}" 2>/dev/null || true
    launchctl bootstrap "gui/${uid}" "${plist}"
    echo "Loaded agent: ${label}"
}

print_summary() {
    local uid="$1"

    if [[ "${only_s3_mount}" -eq 1 ]]; then
        cat <<EOF

Installation complete.

Agent installed:
    com.ihv.s3-mountpoint — recreates ${s3_mount_point} after boot/sleep cleanup
    com.ihv.s3-mount — mounts s3://${S3_BUCKET} → ${s3_mount_point} at login

Next steps:
  1. Edit S3 credentials or mount overrides:
       ${env_file}
  2. Start or reload the agent:
       launchctl kickstart -k gui/${uid}/com.ihv.s3-mount
  3. Watch logs:
       tail -f ${logs_dir}/ihv-s3-mount.log
       tail -f ${daemon_logs_dir}/ihv-s3-mountpoint.log
  4. Check agent status:
       sudo launchctl print system/com.ihv.s3-mountpoint
       launchctl print gui/${uid}/com.ihv.s3-mount
EOF
        return 0
    fi

    if [[ "${only_cephfs_mount}" -eq 1 ]]; then
        cat <<EOF

Installation complete.

Agent installed:
    com.ihv.cephfs-mount — mounts CephFS WebDAV → ${cephfs_mount_point} at login

Next steps:
  1. Edit CephFS WebDAV credentials or mount overrides:
       ${env_file}
  2. Start or reload the agent:
       launchctl kickstart -k gui/${uid}/com.ihv.cephfs-mount
  3. Watch logs:
       tail -f ${logs_dir}/ihv-cephfs-mount.log
  4. Check agent status:
       launchctl print gui/${uid}/com.ihv.cephfs-mount
EOF
        return 0
    fi

    if [[ "${only_nightly}" -eq 1 ]]; then
        cat <<EOF

Installation complete.

Agent installed:
    com.ihv.nightly-upload — backs up ${local_dir} → s3://${S3_BUCKET}/${s3_prefix}/ nightly

No S3 or CephFS mount agents were installed, and no macFUSE-dependent setup was performed.

Next steps:
  1. Edit upload credentials and paths:
       ${env_file}
  2. Start or reload the nightly agent:
       launchctl kickstart -k gui/${uid}/com.ihv.nightly-upload
  3. Watch logs:
       tail -f ${logs_dir}/ihv-nightly-upload.log
  4. Check agent status:
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
        return 0
    fi

    cat <<EOF

Installation complete.

Agents installed:
    com.ihv.s3-mountpoint — recreates ${s3_mount_point} after boot/sleep cleanup
    com.ihv.s3-mount     — mounts s3://${S3_BUCKET} → ${s3_mount_point} at login
    com.ihv.cephfs-mount — mounts CephFS WebDAV → ${cephfs_mount_point} at login
    com.ihv.nightly-upload — backs up ${local_dir} → s3://${S3_BUCKET}/${s3_prefix}/ nightly

Next steps:
  1. Edit credentials and paths:
       ${env_file}
     Ensure WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS are filled in for the CephFS mount.
     The K8s WebDAV server must be deployed first (storage/k8s/cephfs-webdav.yaml).
  2. Reload the agents after editing (or they will pick up changes on next login):
       launchctl stop gui/${uid}/com.ihv.s3-mount
       launchctl start gui/${uid}/com.ihv.s3-mount
       launchctl stop gui/${uid}/com.ihv.cephfs-mount
       launchctl start gui/${uid}/com.ihv.cephfs-mount
       launchctl stop gui/${uid}/com.ihv.nightly-upload
       launchctl start gui/${uid}/com.ihv.nightly-upload
  3. Watch logs:
       tail -f ${daemon_logs_dir}/ihv-s3-mountpoint.log
       tail -f ${logs_dir}/ihv-s3-mount.log
       tail -f ${logs_dir}/ihv-cephfs-mount.log
       tail -f ${logs_dir}/ihv-nightly-upload.log
  4. Check agent status:
       sudo launchctl print system/com.ihv.s3-mountpoint
       launchctl print gui/${uid}/com.ihv.s3-mount
       launchctl print gui/${uid}/com.ihv.cephfs-mount
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
}

parse_args "$@"

install_s3_agent=1
install_cephfs_agent=1
install_nightly_agent=1
if [[ "${only_s3_mount}" -eq 1 ]]; then
    install_cephfs_agent=0
    install_nightly_agent=0
elif [[ "${only_cephfs_mount}" -eq 1 ]]; then
    install_s3_agent=0
    install_nightly_agent=0
elif [[ "${only_nightly}" -eq 1 ]]; then
    install_s3_agent=0
    install_cephfs_agent=0
fi

ensure_rclone_installed
warn_missing_prerequisites

mkdir -p "${agent_dir}" "${logs_dir}" "${scripts_dir}" "$(dirname "${env_file}")"

create_env_scaffold_if_absent

# shellcheck disable=SC1090
source "${env_file}"

S3_BUCKET="${S3_BUCKET:-ihv-s3}"
s3_mount_point="${IHV_MOUNT_POINT:-$(default_s3_mount_point "${S3_BUCKET}")}"
cephfs_mount_point="${CEPHFS_MOUNT_POINT:-${HOME}/mnt/ihv-cephfs}"
local_dir="${LOCAL_DIR:-/Volumes/ihv-cenic-nvme/IHV-UPLOAD}"
s3_prefix="${S3_PREFIX:-IHV_UPLOAD}"

if [[ "${install_s3_agent}" -eq 1 ]]; then
    ensure_mount_point "${s3_mount_point}"
    install_s3_mountpoint_daemon
    copy_s3_mount_helper
    copy_wrapper_script "run-s3-mount.sh"
    install_plist "com.ihv.s3-mount.plist.tpl"
fi

if [[ "${install_cephfs_agent}" -eq 1 ]]; then
    ensure_mount_point "${cephfs_mount_point}"
    copy_wrapper_script "run-cephfs-mount.sh"
    install_plist "com.ihv.cephfs-mount.plist.tpl"
fi

if [[ "${install_nightly_agent}" -eq 1 ]]; then
    copy_wrapper_script "run-nightly-upload.sh"
    cp "${repo_root}/storage/scripts/upload_ihv_data.sh" "${scripts_dir}/upload_ihv_data.sh"
    chmod +x "${scripts_dir}/upload_ihv_data.sh"
    cp "${repo_root}/storage/scripts/reconcile_backup_before_upload.py" \
        "${scripts_dir}/reconcile_backup_before_upload.py"
    chmod +x "${scripts_dir}/reconcile_backup_before_upload.py"
    for helper in \
        preupload_reconcile_actions.py \
        preupload_reconcile_runtime.py \
        align_local_sorted_to_s3_inventory.py \
        align_local_sorted_to_s3_folder_structure.py \
        align_local_sorted_to_s3_matching.py \
        align_local_sorted_to_s3_planning.py \
        align_local_sorted_to_s3_report.py
    do
        cp "${repo_root}/storage/scripts/${helper}" "${scripts_dir}/${helper}"
    done
    install_plist "com.ihv.nightly-upload.plist.tpl"
fi

uid="$(id -u)"
if [[ "${install_s3_agent}" -eq 1 ]]; then
    load_agent "com.ihv.s3-mount" "${uid}"
fi
if [[ "${install_cephfs_agent}" -eq 1 ]]; then
    load_agent "com.ihv.cephfs-mount" "${uid}"
fi
if [[ "${install_nightly_agent}" -eq 1 ]]; then
    load_agent "com.ihv.nightly-upload" "${uid}"
fi

print_summary "${uid}"
