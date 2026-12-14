#!/usr/bin/env bash

# Shared default path resolver for local S3 FUSE mounts.

# default_s3_mount_point prints the default local mount path for an S3 bucket.
#
# Args:
#   $1: Optional bucket name. Defaults to S3_BUCKET or ihv-s3.
#
# Returns:
#   stdout: Default local mount point.
default_s3_mount_point() {
	local bucket="${1:-${S3_BUCKET:-ihv-s3}}"

	if [[ "${OSTYPE:-}" == darwin* ]]; then
		printf '/Volumes/ihv-s3'
	else
		printf '%s/mnt/%s' "${HOME}" "${bucket}"
	fi
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	default_s3_mount_point "$@"
	printf '\n'
fi
