#!/usr/bin/env bash

# Purpose: Install macOS launchd assets and prerequisites for IHV storage agents.
# Usage: Source from storage/macos/install.sh after defining the MACOS_INSTALL_* path settings.
# Environment: Reads the coordinator's paths and user/group settings; functions receive mode inputs.
#   IHV_MAC_PYTHON overrides the Homebrew Python 3.14 that creates the project venv.
# Notes: This owner performs filesystem, sudo, launchctl, and rclone-install side effects.

macos_install_ensure_mount_point() {
    local mount_point="$1"

    if mkdir -p "${mount_point}" 2>/dev/null; then
        return 0
    fi

    # /Volumes is root-owned on macOS, so first-time provisioning there needs a one-time sudo
    # handoff before the LaunchAgent can mount as the logged-in user.
    if [[ "${mount_point}" == /Volumes/* ]]; then
        echo "Creating /Volumes mount point with sudo: ${mount_point}"
        sudo mkdir -p "${mount_point}"
        sudo chown "${MACOS_INSTALL_USER_NAME}:${MACOS_INSTALL_GROUP_NAME}" "${mount_point}"
        sudo chmod 755 "${mount_point}"
        return 0
    fi

    echo "ERROR: Failed to create mount point: ${mount_point}" >&2
    return 1
}

macos_install_has_macfuse() {
    [[ -e /Library/Filesystems/macfuse.fs ]] || command -v mount_macfuse >/dev/null 2>&1
}

macos_install_ensure_rclone_installed() {
    local install_rclone="$1"

    if command -v rclone >/dev/null 2>&1 || [[ "${install_rclone}" -ne 1 ]]; then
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

macos_install_warn_missing_prerequisites() {
    local install_s3_agent="$1"
    local install_cephfs_agent="$2"
    local install_nightly_agent="$3"
    local install_upload_bisync_agent="$4"
    local install_media_landing_agent="$5"
    local install_nextcloud_push_agent="${6:-0}"
    local missing=()

    if [[ "${install_s3_agent}" -eq 1 || "${install_cephfs_agent}" -eq 1 || \
        "${install_nightly_agent}" -eq 1 || "${install_upload_bisync_agent}" -eq 1 || \
        "${install_media_landing_agent}" -eq 1 || "${install_nextcloud_push_agent}" -eq 1 ]] && \
        ! command -v rclone >/dev/null 2>&1; then
        missing+=("rclone  (rerun with --install-rclone or install from rclone.org)")
    fi
    if [[ "${install_s3_agent}" -eq 1 || "${install_cephfs_agent}" -eq 1 ]] && \
        ! macos_install_has_macfuse; then
        missing+=("macFUSE  (brew install --cask macfuse; reboot may be required)")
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

macos_install_copy_wrapper_script() {
    local script_name="$1"

    # Keep launchd pointed at a stable per-user script directory instead of the repo checkout
    # path, which may live under Downloads or move after installation.
    cp "${MACOS_INSTALL_SOURCE_DIR}/${script_name}" "${MACOS_INSTALL_SCRIPTS_DIR}/${script_name}"
    chmod +x "${MACOS_INSTALL_SCRIPTS_DIR}/${script_name}"
}

macos_install_copy_s3_mount_helper() {
    local destination="${MACOS_INSTALL_SCRIPTS_DIR}/s3_mount_paths.sh"

    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/s3_mount/s3_mount_paths.sh" "${destination}"
    chmod +x "${destination}"
    if [[ ! -x "${destination}" ]]; then
        echo "ERROR: S3 mount helper was not installed: ${destination}" >&2
        return 1
    fi
}

macos_install_plist() {
    local template_name="$1"
    local label="${template_name%.plist.tpl}"
    local destination_plist="${MACOS_INSTALL_AGENT_DIR}/${label}.plist"

    sed \
        -e "s|@@REPO_ROOT@@|${MACOS_INSTALL_REPO_ROOT}|g" \
        -e "s|@@LOGS_DIR@@|${MACOS_INSTALL_LOGS_DIR}|g" \
        -e "s|@@SCRIPTS_DIR@@|${MACOS_INSTALL_SCRIPTS_DIR}|g" \
        "${MACOS_INSTALL_SOURCE_DIR}/${template_name}" >"${destination_plist}"
    echo "Installed plist: ${destination_plist}"
}

macos_install_s3_mountpoint_daemon() {
    local s3_mount_point="$1"
    local label="com.ihv.s3-mountpoint"
    local destination_plist="${MACOS_INSTALL_DAEMON_DIR}/${label}.plist"
    local rendered_plist

    if [[ "${s3_mount_point}" != /Volumes/* ]]; then
        return 0
    fi

    echo "Installing root mountpoint keeper: ${label}"
    sudo mkdir -p \
        "${MACOS_INSTALL_DAEMON_DIR}" \
        "${MACOS_INSTALL_DAEMON_LOGS_DIR}" \
        "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}"
    sudo cp "${MACOS_INSTALL_SOURCE_DIR}/ensure-s3-mountpoint.sh" \
        "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/ensure-s3-mountpoint.sh"
    sudo cp "${MACOS_INSTALL_SOURCE_DIR}/s3_mount_health.sh" \
        "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/s3_mount_health.sh"
    sudo chmod 755 "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/ensure-s3-mountpoint.sh"
    sudo chmod 755 "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/s3_mount_health.sh"
    sudo chown root:wheel "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/ensure-s3-mountpoint.sh"
    sudo chown root:wheel "${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}/s3_mount_health.sh"

    rendered_plist="$(mktemp)"
    sed \
        -e "s|@@DAEMON_SCRIPTS_DIR@@|${MACOS_INSTALL_DAEMON_SCRIPTS_DIR}|g" \
        -e "s|@@DAEMON_LOGS_DIR@@|${MACOS_INSTALL_DAEMON_LOGS_DIR}|g" \
        -e "s|@@S3_MOUNT_POINT@@|${s3_mount_point}|g" \
        -e "s|@@USER_NAME@@|${MACOS_INSTALL_USER_NAME}|g" \
        -e "s|@@GROUP_NAME@@|${MACOS_INSTALL_GROUP_NAME}|g" \
        "${MACOS_INSTALL_SOURCE_DIR}/${label}.plist.tpl" >"${rendered_plist}"
    sudo cp "${rendered_plist}" "${destination_plist}"
    rm -f "${rendered_plist}"
    sudo chown root:wheel "${destination_plist}"
    sudo chmod 644 "${destination_plist}"

    sudo launchctl bootout "system/${label}" 2>/dev/null || true
    sudo launchctl bootstrap system "${destination_plist}"
    sudo launchctl kickstart -k "system/${label}" 2>/dev/null || true
    echo "Loaded daemon: ${label}"
}

macos_install_local_operation_lock_runtime() {
    mkdir -p "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks" "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3"
    mkdir -p "${MACOS_INSTALL_SCRIPTS_DIR}/common/config" "${MACOS_INSTALL_SCRIPTS_DIR}/common/values" "${MACOS_INSTALL_SCRIPTS_DIR}/common/io"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/config/__init__.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/config/__init__.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/values/time_helpers.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/s3/__init__.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/__init__.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/__init__.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/__init__.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/locks/local_operation_lock.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/local_operation_lock.py"
    if [[ ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/config/__init__.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/__init__.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/__init__.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/local_operation_lock.py" ]]; then
        echo "ERROR: local operation lock runtime was not installed completely." >&2
        return 1
    fi
}

macos_install_nightly_payload() {
    local package_file

    # Keep SDK dependencies isolated from Homebrew's managed Python installation. The Mac
    # monitor and watchdog runners also use this venv, so it must not fall back to the
    # macOS python3, which is 3.9.
    "${IHV_MAC_PYTHON:-/opt/homebrew/opt/python@3.14/bin/python3.14}" -m venv \
        "${MACOS_INSTALL_SCRIPTS_DIR}/upload-venv"
    "${MACOS_INSTALL_SCRIPTS_DIR}/upload-venv/bin/python3" -m pip install 'boto3>=1.43.74,<2'
    macos_install_copy_wrapper_script "run-nightly-upload.sh"
    macos_install_copy_wrapper_script "run-checksum-audit.sh"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/nightly_upload/upload_ihv_data.sh" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/upload_ihv_data.sh"
    chmod +x "${MACOS_INSTALL_SCRIPTS_DIR}/upload_ihv_data.sh"
    # Reconciliation imports shared S3 transport and value owners from the root scripts package
    # while launchd exposes only this installed payload through PYTHONPATH.
    macos_install_local_operation_lock_runtime
    cp "${MACOS_INSTALL_REPO_ROOT}/common/s3/uri.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/uri.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/s3/cli.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/cli.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/s3/object_metadata.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/object_metadata.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/s3/copy_receipt.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/copy_receipt.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/io/json_helpers.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py"
    for package_file in \
        scripts/preupload/local_files.py \
        scripts/nightly_upload/nightly_upload_state.py \
        scripts/nightly_upload/nightly_upload_policy.py \
        scripts/nightly_upload/upload_metadata.py \
        scripts/nightly_upload/upload_baseline_paths.py \
        scripts/nightly_upload/upload_baseline_carry.py \
        scripts/nightly_upload/upload_baseline_plan.py \
        scripts/locks/s3_operation_lock.py \
        scripts/locks/s3_operation_lock_stores.py \
        scripts/preupload/reconcile_backup_before_upload.py \
        scripts/preupload/preupload_reconcile_reports.py \
        scripts/preupload/preupload_reconcile_sorted.py \
        scripts/preupload/preupload_reconcile_unsorted_candidates.py \
        scripts/preupload/preupload_reconcile_unsorted_execution.py \
        scripts/preupload/preupload_reconcile_unsorted_report.py \
        scripts/preupload/preupload_reconcile_local.py \
        scripts/preupload/preupload_reconcile_rclone.py \
        scripts/preupload/preupload_reconcile_sorted_plan.py
    do
        mkdir -p "$(dirname "${MACOS_INSTALL_SCRIPTS_DIR}/storage/${package_file}")"
        cp "${MACOS_INSTALL_REPO_ROOT}/storage/${package_file}" \
            "${MACOS_INSTALL_SCRIPTS_DIR}/storage/${package_file}"
    done
    if [[ ! -x "${MACOS_INSTALL_SCRIPTS_DIR}/upload_ihv_data.sh" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/preupload/reconcile_backup_before_upload.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/nightly_upload/nightly_upload_state.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/local_operation_lock.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/s3_operation_lock.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/locks/s3_operation_lock_stores.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/preupload/local_files.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/preupload/preupload_reconcile_sorted_plan.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/cli.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/copy_receipt.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/object_metadata.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/s3/uri.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py" ]]; then
        echo "ERROR: nightly-upload payload was not installed completely." >&2
        return 1
    fi
    macos_install_plist "com.ihv.nightly-upload.plist.tpl"
    macos_install_plist "com.ihv.checksum-audit.plist.tpl"
}

macos_install_upload_bisync_payload() {
    local guards="${MACOS_INSTALL_SCRIPTS_DIR}/volume_guards.sh"

    macos_install_copy_wrapper_script "run-ihv-upload-bisync.sh"
    macos_install_local_operation_lock_runtime
    # The wrapper sources this guard beside itself, so a missing copy would fail the LaunchAgent
    # at startup rather than before it can touch either volume.
    cp "${MACOS_INSTALL_SOURCE_DIR}/volume_guards.sh" "${guards}"
    chmod +x "${guards}"
    if [[ ! -x "${guards}" ]]; then
        echo "ERROR: backup volume guards were not installed: ${guards}" >&2
        return 1
    fi
    macos_install_plist "com.ihv.ihv-upload-bisync.plist.tpl"
}

macos_install_media_landing_payload() {
    local venv_python="${MACOS_INSTALL_SCRIPTS_DIR}/upload-venv/bin/python3"
    local landing_module="${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/landing/media_landing.py"

    # The landing agent runs with the nightly payload's venv and upload credentials.
    if [[ ! -x "${venv_python}" ]]; then
        echo "ERROR: media landing uses ${venv_python}. Install the nightly payload first." >&2
        return 1
    fi
    macos_install_copy_wrapper_script "run-media-landing.sh"
    macos_install_local_operation_lock_runtime
    mkdir -p "$(dirname "${landing_module}")"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/io/json_helpers.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/landing/media_landing.py" "${landing_module}"
    if [[ ! -f "${landing_module}" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py" ]]; then
        echo "ERROR: media-landing payload was not installed completely." >&2
        return 1
    fi
    macos_install_plist "com.ihv.media-landing.plist.tpl"
}

macos_install_nextcloud_push_payload() {
    local venv_python="${MACOS_INSTALL_SCRIPTS_DIR}/upload-venv/bin/python3"
    local push_module="${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/landing/nextcloud_push.py"
    local push_env="${HOME}/.config/ihv/nextcloud-push.env"

    # The push agent runs with the nightly payload's venv and its own Nextcloud settings.
    if [[ ! -x "${venv_python}" ]]; then
        echo "ERROR: the Nextcloud push uses ${venv_python}. Install the nightly payload first." >&2
        return 1
    fi
    if [[ ! -f "${push_env}" ]]; then
        echo "ERROR: put NEXTCLOUD_URL, NEXTCLOUD_USER, and NEXTCLOUD_APP_PASSWORD in ${push_env} first." >&2
        return 1
    fi
    macos_install_copy_wrapper_script "run-nextcloud-push.sh"
    mkdir -p "$(dirname "${push_module}")" "${MACOS_INSTALL_SCRIPTS_DIR}/common/io" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/values"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/io/json_helpers.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/common/values/time_helpers.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/__init__.py" \
        "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/__init__.py"
    cp "${MACOS_INSTALL_REPO_ROOT}/storage/scripts/landing/nextcloud_push.py" "${push_module}"
    if [[ ! -f "${push_module}" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/storage/scripts/__init__.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/io/json_helpers.py" || \
        ! -f "${MACOS_INSTALL_SCRIPTS_DIR}/common/values/time_helpers.py" ]]; then
        echo "ERROR: the Nextcloud push payload was not installed completely." >&2
        return 1
    fi
    macos_install_plist "com.ihv.nextcloud-push.plist.tpl"
}

macos_install_load_agent() {
    local label="$1"
    local uid="$2"
    local plist="${MACOS_INSTALL_AGENT_DIR}/${label}.plist"

    # Bootout first so reruns update existing agents in place even if the repo path or logs dir
    # changed since the last install.
    launchctl bootout "gui/${uid}/${label}" 2>/dev/null || true
    launchctl bootstrap "gui/${uid}" "${plist}"
    echo "Loaded agent: ${label}"
}
