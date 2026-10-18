#!/usr/bin/env bash

# Purpose: Render placeholder and Kaniko Kubernetes manifests without changing cluster state.
# Usage: Source this file from operator entrypoints that need manifest text generation.
# Environment: KANIKO_*, IMAGE_BUILD_RESOURCE_*, registry, Git, S3, and image-tar block
#   variables configure Kaniko template expansion.
# Inputs/outputs: Reads caller-selected templates and writes rendered manifest text to stdout.
# Side effects: Reads template files and environment values; performs no Kubernetes mutations.
# Exit behavior: Fails for invalid placeholder pairs or template-read/rendering errors.
# Notes: ConfigMap, apply, delete, and Job-wait lifecycle belongs to
#   kubernetes_manifest_jobs.sh.

_IHV_MANIFEST_RENDERING_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# escape_sed_replacement escapes replacement text for sed ``s|||`` expressions.
# Args:
#   $1: replacement text
escape_sed_replacement() {
	local escaped_value="$1"
	escaped_value="${escaped_value//\\/\\\\}"
	escaped_value="${escaped_value//&/\\&}"
	escaped_value="${escaped_value//|/\\|}"
	printf '%s' "$escaped_value"
}

# render_placeholder_template substitutes ``__NAME__`` placeholders in a template file.
# Args:
#   $1: template file path
#   remaining args: alternating placeholder name and replacement value
render_placeholder_template() {
	local src="$1"
	shift

	if (($# % 2 != 0)); then
		echo "render_placeholder_template: expected placeholder/value pairs" >&2
		return 2
	fi

	local sed_args=()
	local key value escaped_value
	while (($# > 0)); do
		key="$1"
		value="$2"
		shift 2
		escaped_value="$(escape_sed_replacement "$value")"
		sed_args+=(-e "s|__${key}__|${escaped_value}|g")
	done

	sed "${sed_args[@]}" "$src"
}

# render_kaniko_job_template renders one Kaniko+publisher Job template using environment-provided
# block replacements for the optional Git/S3/image-tar sections.
# Args:
#   $1: template file path
#   $2: job name
#   $3: destination image
#   $4: dockerfile path relative to the selected Kaniko context
render_kaniko_job_template() {
	(
		local template_path="$1"
		local job_name="$2"
		local destination_image="$3"
		local dockerfile="$4"

		if grep -q '__IMAGE_BUILD_RESOURCE_' "${template_path}"; then
			local resource_defaults="${_IHV_MANIFEST_RENDERING_ROOT}/k8s/k8s_image_build_resources.sh"
			if [[ ! -r "${resource_defaults}" ]]; then
				echo "Missing image build resource defaults: ${resource_defaults}" >&2
				return 2
			fi
			# shellcheck source=../../k8s/k8s_image_build_resources.sh
			source "${resource_defaults}"
		fi

		python3 - "${template_path}" "${job_name}" "${destination_image}" "${dockerfile}" <<'PY'
import os
import sys

path, job_name, destination_image, dockerfile = sys.argv[1:]
text = open(path, "r", encoding="utf-8").read()

repls = {
    "__JOB_NAME__": job_name,
    "__DESTINATION_IMAGE__": destination_image,
    "__CONTEXT__": os.environ.get("KANIKO_CONTEXT", ""),
    "__REGISTRY_SECRET_NAME__": os.environ.get("REGISTRY_SECRET_NAME", ""),
    "__GIT_CLONE_URL__": os.environ.get("GIT_CLONE_URL", ""),
    "__GIT_CLONE_REF__": os.environ.get("GIT_CLONE_REF", ""),
    "__K8S_GIT_CLONE_IMAGE__": os.environ.get("K8S_GIT_CLONE_IMAGE", ""),
    "__K8S_AWS_CLI_IMAGE__": os.environ.get("K8S_AWS_CLI_IMAGE", ""),
    "__K8S_BUILD_TOOLS_IMAGE__": os.environ.get("K8S_BUILD_TOOLS_IMAGE", ""),
    "__S3_SECRET_NAME__": os.environ.get("S3_SECRET_NAME", ""),
    "__S3_CONTEXT_BUCKET__": os.environ.get("S3_CONTEXT_BUCKET", ""),
    "__S3_CONTEXT_KEY__": os.environ.get("S3_CONTEXT_KEY", ""),
    "__KANIKO_IMAGE__": os.environ.get("KANIKO_IMAGE", ""),
    "__KANIKO_REGISTRY_MIRROR__": os.environ.get("KANIKO_REGISTRY_MIRROR", ""),
    "__KANIKO_IMAGE_DOWNLOAD_RETRY__": os.environ.get("KANIKO_IMAGE_DOWNLOAD_RETRY", ""),
    "__IMAGE_ARCHIVE_PUBLISHER_IMAGE__": os.environ.get("IMAGE_ARCHIVE_PUBLISHER_IMAGE", ""),
    "__IMAGE_PUBLISH_PARALLEL_COPIES__": os.environ.get("IMAGE_PUBLISH_PARALLEL_COPIES", "1"),
    "__DOCKERFILE__": dockerfile,
    "__IMAGE_TAR_PATH__": os.environ.get("IMAGE_TAR_PATH", ""),
}
repls.update(
    {f"__{key}__": value for key, value in os.environ.items()
     if key.startswith("IMAGE_BUILD_RESOURCE_")}
)

for key, value in repls.items():
    text = text.replace(key, value)

text = text.replace(
    "            # __GIT_SSH_ENV_BLOCK__",
    os.environ.get("GIT_SSH_ENV_BLOCK", "").rstrip("\n"),
)
text = text.replace(
    "            # __GIT_AUTH_ENV_BLOCK__",
    os.environ.get("GIT_AUTH_ENV_BLOCK", "").rstrip("\n"),
)
text = text.replace(
    "            # __KANIKO_BUILD_ARGS_BLOCK__",
    os.environ.get("KANIKO_BUILD_ARGS_BLOCK", "").rstrip("\n"),
)
text = text.replace(
    "        # __IMAGE_TAR_VOLUME_BLOCK__",
    os.environ.get("IMAGE_TAR_VOLUME_BLOCK", "").rstrip("\n"),
)
text = text.replace(
    "        # __GIT_SSH_VOLUME_BLOCK__",
    os.environ.get("GIT_SSH_VOLUME_BLOCK", "").rstrip("\n"),
)
text = text.replace(
    "            # __GIT_SSH_VOLUME_MOUNT_BLOCK__",
    os.environ.get("GIT_SSH_VOLUME_MOUNT_BLOCK", "").rstrip("\n"),
)

sys.stdout.write(text)
PY
	)
}
