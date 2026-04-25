#!/usr/bin/env bash

# s3fs-backed root mount helpers sourced by mount_s3_local.sh.

# mount_root_with_s3fs mounts S3_BUCKET at MOUNT_POINT using s3fs-fuse.
# Credentials are written to a temp file (chmod 600) and cleaned up on exit.
mount_root_with_s3fs() {
	local endpoint_url tmpdir creds_file entry_count

	if ! command -v s3fs >/dev/null 2>&1; then
		echo "ERROR: s3fs-fuse not found." >&2
		echo "" >&2
		echo "Install s3fs-fuse first:" >&2
		echo "  Ubuntu/Debian: sudo apt-get install s3fs" >&2
		echo "  RHEL/CentOS: sudo yum install s3fs-fuse" >&2
		echo "" >&2
		echo "Or use rclone instead:" >&2
		echo "  $0 --use-rclone" >&2
		echo "" >&2
		return 2
	fi

	: "${MOUNT_POINT:=${HOME}/mnt/ihv-cenic}"
	: "${S3FS_OPTS:=allow_other,use_path_request_style,default_acl=private,enable_noobj_cache,stat_cache_expire=900}"

	endpoint_url="${S3_ENDPOINT_URL}"

	if [[ ! -d "${MOUNT_POINT}" ]]; then
		echo "Creating mount point: ${MOUNT_POINT}"
		mkdir -p "${MOUNT_POINT}"
	fi

	if mount | grep -q "s3fs.*${MOUNT_POINT}"; then
		echo "WARNING: ${MOUNT_POINT} appears to already be mounted." >&2
		echo "To unmount first:" >&2
		echo "  fusermount -u \"${MOUNT_POINT}\"" >&2
		return 1
	fi

	tmpdir="$(mktemp -d)"
	trap "rm -rf '${tmpdir}'" EXIT

	creds_file="${tmpdir}/s3fs-passwd"
	echo "${AWS_ACCESS_KEY_ID}:${AWS_SECRET_ACCESS_KEY}" >"${creds_file}"
	chmod 600 "${creds_file}"

	echo "Mounting S3 bucket: s3://${S3_BUCKET}"
	echo "  Endpoint: ${endpoint_url}"
	echo "  Mount point: ${MOUNT_POINT}"
	echo ""

	if s3fs "${S3_BUCKET}" "${MOUNT_POINT}" \
		-o passwd_file="${creds_file}" \
		-o url="${endpoint_url}" \
		-o "${S3FS_OPTS}"; then
		echo ""
		echo "[OK] Successfully mounted s3://${S3_BUCKET} to ${MOUNT_POINT}"
		echo ""
		echo "To unmount:"
		echo "  fusermount -u \"${MOUNT_POINT}\""
		echo ""

		echo "Current bucket contents:"
		find "${MOUNT_POINT}" -maxdepth 1 -mindepth 1 -print | head -20

		entry_count=$(find "${MOUNT_POINT}" -maxdepth 1 -mindepth 1 -print | wc -l)
		if [[ "${entry_count}" -gt 20 ]]; then
			echo "... (showing first 20 entries)"
		fi
		return 0
	fi

	echo "" >&2
	echo "ERROR: Failed to mount S3 bucket" >&2
	echo "Check your credentials and endpoint URL" >&2
	return 1
}