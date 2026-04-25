#!/usr/bin/env bash
# Install IHV macOS LaunchAgents on the field upload machine.
#
# Sets up:
#   com.ihv.s3-mount       — mounts s3://ihv-cenic at ~/mnt/ihv-s3 on login (r/w via rclone)
#   com.ihv.cephfs-mount   — mounts CephFS WebDAV at ~/mnt/ihv-cephfs on login (r/w via rclone)
#   com.ihv.nightly-upload — runs upload_ihv_data.sh nightly at 02:00 (superseded by K8s
#                            CronJob ihv-cephfs-to-s3-nightly; kept for ad-hoc use)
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
#   launchctl kickstart gui/$(id -u)/com.ihv.nightly-upload

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${here}/../.." && pwd)"
agent_dir="${HOME}/Library/LaunchAgents"
logs_dir="${HOME}/Library/Logs/ihv"
env_file="${HOME}/.config/ihv/upload.env"

# ---------------------------------------------------------------------------
# 1. Prerequisites check
# ---------------------------------------------------------------------------
missing=()
command -v rclone >/dev/null 2>&1 || missing+=("rclone  (brew install rclone)")
command -v aws    >/dev/null 2>&1 || missing+=("awscli  (brew install awscli)")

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
mkdir -p "${agent_dir}" "${logs_dir}" \
         "${HOME}/mnt/ihv-s3" "${HOME}/mnt/ihv-cephfs" \
         "$(dirname "${env_file}")"

# ---------------------------------------------------------------------------
# 3. Create env file scaffold if absent
# ---------------------------------------------------------------------------
if [[ ! -f "${env_file}" ]]; then
    cat >"${env_file}" <<'EOF'
# IHV upload machine credentials — edit before first use.
# Keep this file private (chmod 600).
#
# Required for S3 upload and mount:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# upload_ihv_data.sh options:
LOCAL_DIR=          # absolute path to the local directory to upload nightly
SOURCE=misc         # subfolder label in IHV_UPLOAD/_unsorted/<date>/<SOURCE>/
# UPLOAD_DATE=      # override date partition (default: today's date)

# S3 mount options:
# IHV_MOUNT_POINT=${HOME}/mnt/ihv-s3   # uncomment to override mount point

# CephFS WebDAV mount (com.ihv.cephfs-mount):
# Set the values from storage/k8s/cephfs-webdav-credentials.yaml
WEBDAV_URL=https://cephfs-ihv-cenic.nrp-nautilus.io
WEBDAV_USER=
WEBDAV_PASS=
# CEPHFS_MOUNT_POINT=${HOME}/mnt/ihv-cephfs  # uncomment to override mount point
EOF
    chmod 600 "${env_file}"
    echo "Created credential scaffold: ${env_file}"
    echo "  → Fill in AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and LOCAL_DIR before use."
else
    echo "Existing env file found: ${env_file} (not modified)"
fi

# ---------------------------------------------------------------------------
# 4. Make wrapper scripts executable
# ---------------------------------------------------------------------------
chmod +x "${here}/run-s3-mount.sh" "${here}/run-cephfs-mount.sh" "${here}/run-nightly-upload.sh"

# ---------------------------------------------------------------------------
# 5. Generate plists from templates (substitute @@REPO_ROOT@@ and @@LOGS_DIR@@)
# ---------------------------------------------------------------------------
for tpl in com.ihv.s3-mount.plist.tpl com.ihv.cephfs-mount.plist.tpl com.ihv.nightly-upload.plist.tpl; do
    label="${tpl%.plist.tpl}"
    dest_plist="${agent_dir}/${label}.plist"

    sed \
        -e "s|@@REPO_ROOT@@|${repo_root}|g" \
        -e "s|@@LOGS_DIR@@|${logs_dir}|g" \
        "${here}/${tpl}" >"${dest_plist}"

    echo "Installed plist: ${dest_plist}"
done

# ---------------------------------------------------------------------------
# 6. Load (or reload) agents
# ---------------------------------------------------------------------------
uid="$(id -u)"

for label in com.ihv.s3-mount com.ihv.cephfs-mount com.ihv.nightly-upload; do
    plist="${agent_dir}/${label}.plist"

    # Bootout first (safe if not loaded — ignore error).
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
  com.ihv.s3-mount         — mounts s3://${S3_BUCKET:-ihv-cenic} → ~/mnt/ihv-s3 at login
  com.ihv.cephfs-mount     — mounts CephFS WebDAV → ~/mnt/ihv-cephfs at login
  com.ihv.nightly-upload   — uploads LOCAL_DIR → S3 nightly at 02:00
                             (superseded by K8s CronJob ihv-cephfs-to-s3-nightly;
                              unload once CephFS cutover is confirmed stable)

Next steps:
  1. Edit credentials and paths:
       ${env_file}
     Ensure WEBDAV_URL, WEBDAV_USER, WEBDAV_PASS are filled in for the CephFS mount.
     The K8s WebDAV server must be deployed first (storage/k8s/cephfs-webdav.yaml).
  2. Reload the agents after editing (or they will pick up changes on next login):
       launchctl kickstart -k gui/${uid}/com.ihv.s3-mount
       launchctl kickstart -k gui/${uid}/com.ihv.cephfs-mount
       launchctl kickstart -k gui/${uid}/com.ihv.nightly-upload
  3. Watch logs:
       tail -f ${logs_dir}/ihv-s3-mount.log
       tail -f ${logs_dir}/ihv-cephfs-mount.log
       tail -f ${logs_dir}/ihv-nightly-upload.log
  4. Manual upload trigger:
       launchctl kickstart -k gui/${uid}/com.ihv.nightly-upload
  5. Check agent status:
       launchctl print gui/${uid}/com.ihv.s3-mount
       launchctl print gui/${uid}/com.ihv.cephfs-mount
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
