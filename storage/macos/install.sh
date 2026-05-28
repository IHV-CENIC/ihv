#!/usr/bin/env bash
# Install IHV macOS LaunchAgents on the field upload machine.
#
# Sets up:
#   com.ihv.s3-mount     — mounts s3://ihv-s3 at /Volumes/ihv-s3 on login (r/w via rclone)
#   com.ihv.cephfs-mount — mounts CephFS WebDAV at ~/mnt/ihv-cephfs on login (r/w via rclone)
#   com.ihv.nightly-upload — backs up /Volumes/ihv-cenic-nvme/IHV-UPLOAD to S3 at 02:00
#
# Run once on the target Mac after cloning the repo.  Re-running is safe; it
# will reload existing agents and update the plists if the repo path changed.
#
# Usage:
#   cd /path/to/ihv-repo
#   storage/macos/install.sh
#
# After install, edit ~/.config/ihv/upload.env to set your credentials, then:
#   launchctl kickstart gui/$(id -u)/com.ihv.s3-mount
#   launchctl kickstart gui/$(id -u)/com.ihv.cephfs-mount
#   launchctl kickstart -k gui/$(id -u)/com.ihv.nightly-upload

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"
agent_dir="${HOME}/Library/LaunchAgents"
logs_dir="${HOME}/Library/Logs/ihv"
scripts_dir="${HOME}/Library/Scripts/ihv"
env_file="${HOME}/.config/ihv/upload.env"
user_name="$(id -un)"
group_name="$(id -gn)"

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

# ---------------------------------------------------------------------------
# 1. Prerequisites check
# ---------------------------------------------------------------------------
missing=()
command -v rclone >/dev/null 2>&1 || missing+=("rclone  (brew install rclone)")
command -v aws >/dev/null 2>&1 || missing+=("awscli  (brew install awscli)")

if [[ ${#missing[@]} -gt 0 ]]; then
    echo "WARNING: the following tools are not in PATH (install before using the agents):" >&2
    for m in "${missing[@]}"; do
        echo "  • $m" >&2
    done
    echo "" >&2
fi

# ---------------------------------------------------------------------------
# 2. Create directories
# ---------------------------------------------------------------------------
mkdir -p "${agent_dir}" "${logs_dir}" "${scripts_dir}" \
         "$(dirname "${env_file}")"

# ---------------------------------------------------------------------------
# 3. Create env file scaffold if absent
# ---------------------------------------------------------------------------
if [[ ! -f "${env_file}" ]]; then
    # Seed one editable per-user config file so credentials and mount paths can change without
    # rewriting the installed plists or wrapper scripts under ~/Library/Scripts.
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
# IHV_MOUNT_POINT=/Volumes/ihv-s3   # uncomment to override mount point

# CephFS WebDAV mount (com.ihv.cephfs-mount):
# Set the values from storage/k8s/cephfs-webdav-credentials.yaml
WEBDAV_URL=https://cephfs-ihv-cenic.nrp-nautilus.io
WEBDAV_USER=
WEBDAV_PASS=
# CEPHFS_MOUNT_POINT=${HOME}/mnt/ihv-cephfs  # uncomment to override mount point
EOF
    chmod 600 "${env_file}"
    echo "Created credential scaffold: ${env_file}"
    echo "  → Fill in AWS credentials before the S3 mount or nightly backup runs."
    echo "  → Fill in WEBDAV_URL, WEBDAV_USER, and WEBDAV_PASS before mounting CephFS."
else
    echo "Existing env file found: ${env_file} (not modified)"
fi

# shellcheck disable=SC1090
source "${env_file}"

S3_BUCKET="${S3_BUCKET:-ihv-s3}"
s3_mount_point="${IHV_MOUNT_POINT:-/Volumes/${S3_BUCKET}}"
cephfs_mount_point="${CEPHFS_MOUNT_POINT:-${HOME}/mnt/ihv-cephfs}"
local_dir="${LOCAL_DIR:-/Volumes/ihv-cenic-nvme/IHV-UPLOAD}"
s3_prefix="${S3_PREFIX:-IHV_UPLOAD}"

ensure_mount_point "${s3_mount_point}"
ensure_mount_point "${cephfs_mount_point}"

# ---------------------------------------------------------------------------
# 4. Copy LaunchAgent helper scripts to ~/Library/Scripts/ihv (outside
#    ~/Downloads so launchd can execute them without com.apple.provenance
#    restrictions).
# ---------------------------------------------------------------------------
for script in run-s3-mount.sh run-cephfs-mount.sh run-nightly-upload.sh; do
	# Keep launchd pointed at a stable per-user script directory instead of the repo checkout path,
	# which may live under Downloads or move after installation.
    cp "${here}/${script}" "${scripts_dir}/${script}"
    chmod +x "${scripts_dir}/${script}"
done

cp "${repo_root}/storage/scripts/upload_ihv_data.sh" "${scripts_dir}/upload_ihv_data.sh"
chmod +x "${scripts_dir}/upload_ihv_data.sh"

# ---------------------------------------------------------------------------
# 5. Generate plists from templates (substitute @@REPO_ROOT@@ and @@LOGS_DIR@@)
# ---------------------------------------------------------------------------
for tpl in com.ihv.s3-mount.plist.tpl \
           com.ihv.cephfs-mount.plist.tpl \
           com.ihv.nightly-upload.plist.tpl; do
    label="${tpl%.plist.tpl}"
    dest_plist="${agent_dir}/${label}.plist"

    sed \
        -e "s|@@REPO_ROOT@@|${repo_root}|g" \
        -e "s|@@LOGS_DIR@@|${logs_dir}|g" \
        -e "s|@@SCRIPTS_DIR@@|${scripts_dir}|g" \
        "${here}/${tpl}" >"${dest_plist}"

    echo "Installed plist: ${dest_plist}"
done

# ---------------------------------------------------------------------------
# 6. Load (or reload) agents
# ---------------------------------------------------------------------------
uid="$(id -u)"

for label in com.ihv.s3-mount com.ihv.cephfs-mount com.ihv.nightly-upload; do
    plist="${agent_dir}/${label}.plist"

    # Bootout first so reruns update existing agents in place even if the repo path or logs dir
    # changed since the last install.
    launchctl bootout "gui/${uid}/${label}" 2>/dev/null || true
    launchctl bootstrap "gui/${uid}" "${plist}"
    echo "Loaded agent: ${label}"
done

# ---------------------------------------------------------------------------
# 7. Summary
# ---------------------------------------------------------------------------
cat <<EOF

Installation complete.

Agents installed:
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
       tail -f ${logs_dir}/ihv-s3-mount.log
       tail -f ${logs_dir}/ihv-cephfs-mount.log
       tail -f ${logs_dir}/ihv-nightly-upload.log
  4. Check agent status:
       launchctl print gui/${uid}/com.ihv.s3-mount
       launchctl print gui/${uid}/com.ihv.cephfs-mount
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
