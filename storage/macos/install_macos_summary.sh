#!/usr/bin/env bash

# Purpose: Print mode-specific next steps after installing IHV macOS storage agents.
# Usage: Source from storage/macos/install.sh and call
#        macos_install_print_summary <mode> <uid> <env-scaffold-created>.
# Environment: Reads MACOS_INSTALL_* paths plus the loaded S3_BUCKET, s3_prefix, and mount values.
# Notes: This owner only formats operator guidance and performs no installation side effects.

# shellcheck disable=SC2154 # The coordinator loads these values before calling this function.
macos_install_print_summary() {
    local install_mode="$1"
    local uid="$2"
    local env_scaffold_created="$3"

    if [[ "${env_scaffold_created}" != 1 ]]; then
        cat <<EOF

Installation complete.

Existing configuration retained:
    ${MACOS_INSTALL_ENV_FILE}

The selected agents were reinstalled with that configuration. No fresh-setup steps are needed.
EOF
        return 0
    fi

    case "${install_mode}" in
        s3)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.s3-mountpoint - recreates ${s3_mount_point} after boot/sleep cleanup
    com.ihv.s3-mount - mounts s3://${S3_BUCKET} → ${s3_mount_point} at login

Next steps:
  1. Edit S3 credentials or mount overrides:
       ${MACOS_INSTALL_ENV_FILE}
  2. Start or reload the agent:
       launchctl kickstart -k gui/${uid}/com.ihv.s3-mount
  3. Watch logs:
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-s3-mount.log
       tail -f ${MACOS_INSTALL_DAEMON_LOGS_DIR}/ihv-s3-mountpoint.log
  4. Check agent status:
       sudo launchctl print system/com.ihv.s3-mountpoint
       launchctl print gui/${uid}/com.ihv.s3-mount
EOF
            ;;
        cephfs)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.cephfs-mount - mounts CephFS WebDAV → ${cephfs_mount_point} at login

Next steps:
  1. Edit CephFS WebDAV credentials or mount overrides:
       ${MACOS_INSTALL_ENV_FILE}
  2. Start or reload the agent:
       launchctl kickstart -k gui/${uid}/com.ihv.cephfs-mount
  3. Watch logs:
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-cephfs-mount.log
  4. Check agent status:
       launchctl print gui/${uid}/com.ihv.cephfs-mount
EOF
            ;;
        nightly)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.nightly-upload - backs up ${local_dir} → s3://${S3_BUCKET}/${s3_prefix}/ nightly
    com.ihv.checksum-audit - compares local and S3 contents on Sunday at 04:00
    com.ihv.archive-parity - copies S3 captures the archive drive lacks on Wednesday at 05:00

No S3 or CephFS mount agents were installed, and no macFUSE-dependent setup was performed.

Next steps:
  1. Edit upload credentials and paths:
       ${MACOS_INSTALL_ENV_FILE}
  2. Start or reload the nightly agent:
       launchctl kickstart -k gui/${uid}/com.ihv.nightly-upload
  3. Watch logs:
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-nightly-upload.log
  4. Check agent status:
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
            ;;
        upload-bisync)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.ihv-upload-bisync - synchronizes IHV-UPLOAD between the external and NVMe volumes

The agent waits for its one-time baseline before making changes. On the backup Mac, run:
    INITIALIZE=1 ${MACOS_INSTALL_SCRIPTS_DIR}/run-ihv-upload-bisync.sh

Conflicting versions are retained under:
    /Volumes/ihv-studio-ext/IHV-UPLOAD-BISYNC-QUARANTINE/

Deleted and replaced files are held on their own volume under:
    /Volumes/ihv-studio-ext/IHV-UPLOAD-HOLD/bisync/
    /Volumes/ihv-cenic-nvme/IHV-UPLOAD-HOLD/bisync/

Watch logs:
    tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-upload-bisync.log
EOF
            ;;
        media-landing)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.media-landing - copies new IHV-UPLOAD files to s3://${S3_BUCKET}/${s3_prefix}/
                            every 5 minutes, once they stop changing

The first walk of each tree seeds its ledger from the last successful nightly run.

State for the Mac archive watchdog:
    \${HOME}/Library/Application Support/IHV/media-landing-state.json

Watch logs:
    tail -f ${MACOS_INSTALL_LOGS_DIR}/media-landing.log
EOF
            ;;
        nextcloud-push)
            cat <<EOF

Installation complete.

Agent installed:
    com.ihv.nextcloud-push - pushes new IHV-UPLOAD files to Nextcloud every 10 minutes, and
                             syncs both shares once a day. It holds each server file that the
                             Mac removed in IHV-PUSH-HOLD/ on the server.

It refuses to run while the Nextcloud desktop client runs.

State for the Mac archive watchdog:
    \${HOME}/Library/Application Support/IHV/nextcloud-push-state.json

Watch logs:
    tail -f ${MACOS_INSTALL_LOGS_DIR}/nextcloud-push.log
EOF
            ;;
        all)
            cat <<EOF

Installation complete.

Agents installed:
    com.ihv.s3-mountpoint - recreates ${s3_mount_point} after boot/sleep cleanup
    com.ihv.s3-mount     - mounts s3://${S3_BUCKET} → ${s3_mount_point} at login
    com.ihv.cephfs-mount - mounts CephFS WebDAV → ${cephfs_mount_point} at login
    com.ihv.nightly-upload - backs up ${local_dir} → s3://${S3_BUCKET}/${s3_prefix}/ nightly
    com.ihv.checksum-audit - compares local and S3 contents on Sunday at 04:00
    com.ihv.archive-parity - copies S3 captures the archive drive lacks on Wednesday at 05:00

Next steps:
  1. Edit credentials and paths:
       ${MACOS_INSTALL_ENV_FILE}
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
       tail -f ${MACOS_INSTALL_DAEMON_LOGS_DIR}/ihv-s3-mountpoint.log
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-s3-mount.log
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-cephfs-mount.log
       tail -f ${MACOS_INSTALL_LOGS_DIR}/ihv-nightly-upload.log
  4. Check agent status:
       sudo launchctl print system/com.ihv.s3-mountpoint
       launchctl print gui/${uid}/com.ihv.s3-mount
       launchctl print gui/${uid}/com.ihv.cephfs-mount
       launchctl print gui/${uid}/com.ihv.nightly-upload
EOF
            ;;
    esac
}
