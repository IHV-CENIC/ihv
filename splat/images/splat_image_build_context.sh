#!/usr/bin/env bash

# Purpose: Resolve Git or S3 build contexts and render their authentication manifest blocks.
# Usage: Source from build_images_in_k8s.sh after applying its environment defaults, then call
#   configure_splat_image_build_context.
# Environment: BUILD_CONTEXT_SOURCE, GIT_CLONE_*, S3_CONTEXT_*, COLMAP_S3_CONTEXT_KEY, and
#   TRAIN_CONTEXT_SUBPATH select the source and credentials.
# Inputs/outputs: Sets build_context_source, active S3 bucket/keys, Git auth blocks, and the
#   effective Git URL/ref and trainer context subpath used by the manifest owner.
# Side effects: Prints the selected context mode to stderr; performs no network or filesystem I/O.
# Exit behavior: Exits 2 when the requested source or its required credentials are invalid.

# require_splat_s3_build_context validates the paired S3 archive location.
require_splat_s3_build_context() {
	if [[ -z "${S3_CONTEXT_BUCKET}" || -z "${S3_CONTEXT_KEY}" ]]; then
		echo "If using S3 build context, set both S3_CONTEXT_BUCKET and S3_CONTEXT_KEY" >&2
		exit 2
	fi
}

# resolve_splat_build_context_source selects the current Git or S3 source mode.
resolve_splat_build_context_source() {
	case "${BUILD_CONTEXT_SOURCE}" in
	auto)
		if [[ -n "${GIT_CLONE_SSH_SECRET_NAME}" || -n "${GIT_CLONE_SECRET_NAME}" ]]; then
			printf 'git\n'
			return 0
		fi
		if [[ -n "${S3_CONTEXT_BUCKET}" || -n "${S3_CONTEXT_KEY}" ]]; then
			require_splat_s3_build_context
			printf 's3\n'
			return 0
		fi
		echo "No build context source available. Set GIT_CLONE_SSH_SECRET_NAME or GIT_CLONE_SECRET_NAME for repo-clone builds, or set BUILD_CONTEXT_SOURCE=s3 with S3_CONTEXT_BUCKET and S3_CONTEXT_KEY." >&2
		exit 2
		;;
	git)
		if [[ -z "${GIT_CLONE_URL}" ]]; then
			echo "BUILD_CONTEXT_SOURCE=git requires GIT_CLONE_URL" >&2
			exit 2
		fi
		if [[ -z "${GIT_CLONE_SSH_SECRET_NAME}" && -z "${GIT_CLONE_SECRET_NAME}" ]]; then
			echo "BUILD_CONTEXT_SOURCE=git requires GIT_CLONE_SSH_SECRET_NAME or GIT_CLONE_SECRET_NAME for this repo" >&2
			exit 2
		fi
		printf 'git\n'
		;;
	s3)
		require_splat_s3_build_context
		printf 's3\n'
		;;
	*)
		echo "Unsupported BUILD_CONTEXT_SOURCE: ${BUILD_CONTEXT_SOURCE} (expected auto, git, or s3)" >&2
		exit 2
		;;
	esac
}

# configure_splat_image_build_context materializes source-specific paths and auth blocks.
configure_splat_image_build_context() {
	local gitlab_host gitlab_path

	build_context_source="$(resolve_splat_build_context_source)"
	active_s3_context_bucket=""
	active_train_s3_context_key=""
	active_colmap_s3_context_key=""

	case "${build_context_source}" in
	git)
		echo "Using git clone build context: ${GIT_CLONE_URL}" >&2
		;;
	s3)
		# Disable repo clone when the S3 build-context mode is selected.
		GIT_CLONE_URL=""
		GIT_CLONE_REF=""
		# S3 trainer tarballs are scoped to the trainer files themselves, so the archive root
		# becomes the build context when Kaniko extracts it.
		TRAIN_CONTEXT_SUBPATH=""
		active_s3_context_bucket="${S3_CONTEXT_BUCKET}"
		active_train_s3_context_key="${S3_CONTEXT_KEY}"
		active_colmap_s3_context_key="${COLMAP_S3_CONTEXT_KEY:-${S3_CONTEXT_KEY}}"
		echo "Using S3 build-context mode: s3://${S3_CONTEXT_BUCKET}/${S3_CONTEXT_KEY}" >&2
		;;
	esac

	git_ssh_env_block=""
	git_ssh_volume_block=""
	git_ssh_volume_mount_block=""
	if [[ -n "${GIT_CLONE_SSH_SECRET_NAME}" ]]; then
		git_ssh_env_block=$'            - name: GIT_SSH_COMMAND\n              value: "ssh -p '"${GIT_CLONE_SSH_PORT}"$' -i /git-ssh/id_ed25519 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"\n'
		git_ssh_volume_block=$'        - name: git-ssh-key\n          secret:\n            secretName: '"${GIT_CLONE_SSH_SECRET_NAME}"$'\n            defaultMode: 0400\n            items:\n              - key: id_ed25519\n                path: id_ed25519\n'
		git_ssh_volume_mount_block=$'            - name: git-ssh-key\n              mountPath: /git-ssh\n'
	fi

	git_auth_env_block=""
	if [[ -n "${GIT_CLONE_SECRET_NAME}" ]]; then
		git_auth_env_block=$'            - name: GIT_USERNAME\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: username\n                  optional: true\n            - name: GIT_PASSWORD\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: password\n                  optional: true\n'
		if [[ "${GIT_CLONE_URL}" == git@*:* ]]; then
			gitlab_host="${GIT_CLONE_URL#git@}"
			gitlab_host="${gitlab_host%%:*}"
			gitlab_path="${GIT_CLONE_URL#*:}"
			GIT_CLONE_URL="https://${gitlab_host}/${gitlab_path}"
		fi
	fi

	# These globals are this owner's explicit outputs and are consumed after the function returns.
	: "${build_context_source}" "${active_s3_context_bucket}" \
		"${active_train_s3_context_key}" "${active_colmap_s3_context_key}" \
		"${GIT_CLONE_REF}" "${TRAIN_CONTEXT_SUBPATH}" \
		"${git_ssh_env_block}" "${git_ssh_volume_block}" \
		"${git_ssh_volume_mount_block}" "${git_auth_env_block}"
}
