#!/usr/bin/env bash
# Purpose: Create the per-user environment scaffold used by IHV macOS agents.
# Usage: Source this file from install.sh after defining MACOS_INSTALL_ENV_FILE and mode flags.
# Inputs: MACOS_INSTALL_ENV_FILE plus the only_s3_mount, only_cephfs_mount, only_nightly, and
# only_upload_bisync shell variables.
# Outputs: A chmod-600 credential/configuration scaffold when one does not already exist, plus
#          MACOS_INSTALL_ENV_SCAFFOLD_CREATED=1 when this invocation created it (otherwise 0).
# Notes: Existing env files are never overwritten.

# The caller defines these mode and path variables before invoking the functions below.
# shellcheck disable=SC2154

write_s3_only_env_scaffold() {
    cat >"${MACOS_INSTALL_ENV_FILE}" <<'EOF'
# IHV S3 mount credentials - edit before first use.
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
    cat >"${MACOS_INSTALL_ENV_FILE}" <<'EOF'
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
    cat >"${MACOS_INSTALL_ENV_FILE}" <<'EOF'
# IHV nightly upload credentials - edit before first use.
# Keep this file private (chmod 600).
#
# Required for local backup upload and pre-upload reconcile:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-cenic
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Local backup source and S3 destination:
LOCAL_DIR=/Volumes/ihv-studio-ext/IHV-UPLOAD
S3_PREFIX=IHV_UPLOAD  # historical destination prefix inside the bucket
SORTED_LOCAL_DIR=/Volumes/ihv-studio-ext/IHV/SORTED
SORTED_S3_PREFIX=IHV/SORTED
DELETE_REMOVED=0    # nightly wrapper enforces additive copy-only backup
EXPECTED_VOLUME_NAME=ihv-studio-ext  # volume name guard; device check is optional
# EXPECTED_VOLUME_DEVICE=   # uncomment and set if you also want to pin the disk identifier

# Pre-upload reconcile options:
# PREUPLOAD_RECONCILE=1
# PREUPLOAD_RECONCILE_DRY_RUN=0
# PREUPLOAD_RECONCILE_REQUIRED=1  # require the sorting-copy report
# PREUPLOAD_RECONCILE_QUARANTINE_ROOT=/Volumes/ihv-studio-ext/IHV-UPLOAD-QUARANTINE
# PREUPLOAD_RECONCILE_HOLD_ROOT=/Volumes/ihv-studio-ext/IHV-UPLOAD-HOLD
# SORTING_COPY_REPORT_URI=          # default: latest stable Dagster sorting-copy-report.json
# SORTED_MISMATCH_REPORT_URI=       # default: latest stable sorted-mismatch apply report
EOF
}

write_full_env_scaffold() {
    cat >"${MACOS_INSTALL_ENV_FILE}" <<'EOF'
# IHV upload machine credentials - edit before first use.
# Keep this file private (chmod 600).
#
# Required for S3 upload and mount:
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET=ihv-s3
S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io

# Local backup source and S3 destination:
LOCAL_DIR=/Volumes/ihv-studio-ext/IHV-UPLOAD
S3_PREFIX=IHV_UPLOAD  # historical destination prefix inside the bucket
SORTED_LOCAL_DIR=/Volumes/ihv-studio-ext/IHV/SORTED
SORTED_S3_PREFIX=IHV/SORTED
DELETE_REMOVED=0    # nightly wrapper enforces additive copy-only backup
EXPECTED_VOLUME_NAME=ihv-studio-ext  # volume name guard (disk identifiers can change; device check is optional)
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
    MACOS_INSTALL_ENV_SCAFFOLD_CREATED=0
    if [[ -f "${MACOS_INSTALL_ENV_FILE}" ]]; then
        echo "Existing env file found: ${MACOS_INSTALL_ENV_FILE} (not modified)"
        return 0
    fi

    # This is a deliberate shared output read by install.sh after the sourced function returns.
    # shellcheck disable=SC2034
    MACOS_INSTALL_ENV_SCAFFOLD_CREATED=1

    if [[ "${only_s3_mount}" -eq 1 ]]; then
        write_s3_only_env_scaffold
        chmod 600 "${MACOS_INSTALL_ENV_FILE}"
        echo "Created S3 mount credential scaffold: ${MACOS_INSTALL_ENV_FILE}"
        echo "  → Fill in AWS credentials before starting com.ihv.s3-mount."
        return 0
    fi

    if [[ "${only_cephfs_mount}" -eq 1 ]]; then
        write_cephfs_only_env_scaffold
        chmod 600 "${MACOS_INSTALL_ENV_FILE}"
        echo "Created CephFS mount credential scaffold: ${MACOS_INSTALL_ENV_FILE}"
        echo "  → Fill in WEBDAV_URL, WEBDAV_USER, and WEBDAV_PASS before starting com.ihv.cephfs-mount."
        return 0
    fi

    if [[ "${only_nightly}" -eq 1 ]]; then
        write_nightly_only_env_scaffold
        chmod 600 "${MACOS_INSTALL_ENV_FILE}"
        echo "Created nightly upload credential scaffold: ${MACOS_INSTALL_ENV_FILE}"
        echo "  → Fill in AWS credentials before starting com.ihv.nightly-upload."
        return 0
    fi

    write_full_env_scaffold
    chmod 600 "${MACOS_INSTALL_ENV_FILE}"
    echo "Created credential scaffold: ${MACOS_INSTALL_ENV_FILE}"
    echo "  → Fill in AWS credentials before the S3 mount or nightly backup runs."
    echo "  → Fill in WEBDAV_URL, WEBDAV_USER, and WEBDAV_PASS before mounting CephFS."
}
