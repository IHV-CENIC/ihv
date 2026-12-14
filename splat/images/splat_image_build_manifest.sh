#!/usr/bin/env bash

# Purpose: Render one Splat Kaniko Job with its selected context and auth.
# Usage: Source after manifest_rendering.sh and splat_image_build_context.sh.
# Environment: Registry, Git, S3, and Kaniko settings, and the context owner's active bucket
#   and authentication blocks configure the rendered manifest.
# Inputs/outputs: Accepts a template, Job/image/Dockerfile/context values, build arguments, and
#   S3 key; writes the completed Kubernetes manifest to stdout.
# Side effects: Reads the template through render_kaniko_job_template; performs no cluster writes.
# Exit behavior: Propagates template rendering failures.

# shellcheck source=../scripts/scene_node_policy.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../scripts" && pwd)/scene_node_policy.sh"

# render_splat_image_build_job writes a Kaniko Job manifest with the selected build context and
# destination image. The template stays generic. This helper injects the repo or S3 source,
# the registry target, and the build arguments.
# Args:
#   $1: template file path
#   $2: job name
#   $3: destination image (including tag)
#   $4: dockerfile path (relative to build context)
#   $5: build context subpath inside the extracted archive or cloned repo
#   $6: Kaniko build arguments block
#   $7: S3 context key
render_splat_image_build_job() {
	local src="$1"
	local job_name="$2"
	local destination_image="$3"
	local dockerfile="$4"
	local context_subpath="$5"
	local build_args_block="$6"
	local s3_context_key="$7"
	local context_path="/workspace"
	if [[ -n "${context_subpath}" ]]; then
		context_path="/workspace/${context_subpath}"
	fi
	# Use Python for templating because macOS/BSD sed cannot safely replace multi-line blocks.
	# shellcheck disable=SC2154 # Context/auth globals are outputs of the sourced context owner.
	KANIKO_CONTEXT="${context_path}" \
		REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
		GIT_CLONE_URL="${GIT_CLONE_URL}" \
		GIT_CLONE_REF="${GIT_CLONE_REF}" \
		GIT_AUTH_ENV_BLOCK="${git_auth_env_block}" \
		S3_SECRET_NAME="${S3_SECRET_NAME}" \
		S3_CONTEXT_BUCKET="${active_s3_context_bucket}" \
		S3_CONTEXT_KEY="${s3_context_key}" \
		KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
		KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
		GIT_SSH_ENV_BLOCK="${git_ssh_env_block}" \
		GIT_SSH_VOLUME_BLOCK="${git_ssh_volume_block}" \
		GIT_SSH_VOLUME_MOUNT_BLOCK="${git_ssh_volume_mount_block}" \
		KANIKO_BUILD_ARGS_BLOCK="${build_args_block}" \
		render_kaniko_job_template "${src}" "${job_name}" "${destination_image}" "${dockerfile}" |
		constrain_scene_job_nodes build
}
