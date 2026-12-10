#!/usr/bin/env bash

# Purpose: Validate build inputs, select native recipes, run archive builds, and resolve digests.
# Usage: Source from an in-cluster image build or rollout script after enabling its shell mode.
# Environment: Callers pass required variable names; sanitizers accept values as arguments.
# Notes: Validation failures exit with code 2 so callers share one operator-facing contract.

# k8s_image_require_cmd exits when one local command required by an image build is unavailable.
# Args:
#   $1: command name that must resolve on PATH
# Exits:
#   2: the command is not available.
k8s_image_require_cmd() {
	local name="$1"
	if ! command -v "${name}" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		exit 2
	fi
}

# k8s_image_require_env exits when one required image-build environment variable is empty.
# Args:
#   $1: environment variable name that must be non-empty
# Exits:
#   2: the requested variable is unset or empty.
k8s_image_require_env() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

# Validate a caller-owned archive without copying, extracting, or removing it.
# Exits:
#   2: input and output modes conflict, or the input is not a readable nonempty file.
k8s_image_require_build_context_input() {
    k8s_image_require_env BUILD_CONTEXT_INPUT
    if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
        echo "Use only one of BUILD_CONTEXT_INPUT and BUILD_CONTEXT_OUTPUT." >&2
        exit 2
    fi
    if [[ ! -f "${BUILD_CONTEXT_INPUT}" || ! -r "${BUILD_CONTEXT_INPUT}" || ! -s "${BUILD_CONTEXT_INPUT}" ]]; then
        echo "BUILD_CONTEXT_INPUT must name a readable, nonempty archive file." >&2
        exit 2
    fi
}

# k8s_image_sanitize_k8s_name converts a raw value into a Kubernetes DNS-label resource name.
# Args:
#   $1: raw value to lowercase and normalize
# Outputs:
#   The normalized name on stdout.
k8s_image_sanitize_k8s_name() {
	local raw="$1"
	local checksum prefix_length suffix
	raw="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-')"
	raw="${raw#-}"
	raw="${raw%-}"
	if (( ${#raw} > 63 )); then
		checksum="$(printf '%s' "${raw}" | cksum | awk '{print $1}')"
		suffix="${raw: -6}"
		prefix_length=$((63 - ${#checksum} - ${#suffix} - 2))
		raw="${raw:0:${prefix_length}}"
		raw="${raw%-}"
		raw="${raw}-${checksum}-${suffix}"
	fi
	printf '%s\n' "${raw}"
}

# Return an explicit build identity or retain the caller's existing default name.
k8s_image_build_job_name() {
	local name="${IHV_IMAGE_BUILD_JOB_NAME:-$1}"
	if [[ ${#name} -gt 63 || ! "${name}" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]]; then
		echo "Invalid image build Job name." >&2
		return 2
	fi
	printf '%s\n' "${name}"
}

# k8s_image_sanitize_tag converts a raw value into a Docker tag-safe value.
# Args:
#   $1: raw tag value
# Outputs:
#   The normalized tag on stdout.
k8s_image_sanitize_tag() {
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	printf '%s\n' "${raw}" | tr -cd 'A-Za-z0-9_.-'
}

# k8s_image_registry_digest resolves the first valid digest from the registry probe.
# Args:
#   $1: repository checkout root containing the Python probe package
#   $2: tagged destination image, including registry host and repository path
#   $3: namespace containing the registry credential Secret
#   $4: registry credential Secret name
#   $5: optional missing-result label (default: manifest digest)
# Outputs:
#   The digest on stdout; probe diagnostics on stderr when resolution fails.
# Returns:
#   The probe or parser failure status, or 1 when no valid digest was reported.
k8s_image_registry_digest() {
	local root="$1" destination_image="$2" namespace="$3" secret_name="$4"
	local digest_label="${5:-manifest digest}"
	local image_repository="${destination_image%:*}"
	local tag="${destination_image##*:}" probe_output image_digest
	probe_output="$(
		PYTHONPATH="${root}${PYTHONPATH:+:${PYTHONPATH}}" python3 -m k8s.dev.gitlab_registry_v2_probe \
			--registry-host "${image_repository%%/*}" \
			--registry-repo "${image_repository#*/}" \
			--tag "${tag}" \
			--secret-namespace "${namespace}" \
			--secret-name "${secret_name}" \
			--layer-limit 0
	)" || return $?
	image_digest="$(awk '$1 == "MANIFEST_GET" && $3 ~ /^sha256:[0-9a-f]+$/ && length($3) == 71 { print $3; exit }' <<<"${probe_output}")" || return $?
	if [[ -z "${image_digest}" ]]; then
		echo "Registry probe did not return a ${digest_label} for ${destination_image}." >&2
		echo "${probe_output}" >&2
		return 1
	fi
	printf '%s\n' "${image_digest}"
}

# Stage one trusted repository file at its relative path in a disposable context.
# Args: $1 is the checkout root, $2 the context root, and $3 a relative file path.
# Notes: Selection stays with the recipe. Retain cp permission, link, and failure behavior;
# create a parent only when needed rather than starting dirname/mkdir per file.
k8s_image_stage_source_file() {
    local root="$1" context="$2" relative_path="$3" parent
    case "${relative_path}" in
        */*) parent="${context}/${relative_path%/*}" ;;
        *) parent="${context}" ;;
    esac
    [[ -d "${parent}" ]] || mkdir -p "${parent}" || return $?
    cp "${root}/${relative_path}" "${context}/${relative_path}"
}

# Stage every path that one source list names, so the list declares the image's build inputs.
# Args: $1 is the checkout root, $2 the context root, and $3 a list with one relative path per line.
# Notes: A path that ends in / names a folder. The helper copies that folder whole, with its
#   current contents. The first path that cannot be staged stops the loop and returns its
#   status. A last line without a newline still counts, so no named path is silently left out.
k8s_image_stage_source_list() {
    local root="$1" context="$2" list="$3" relative_path
    while IFS= read -r relative_path || [[ -n "${relative_path}" ]]; do
        case "${relative_path}" in
            */)
                mkdir -p "${context}/${relative_path}" || return $?
                cp -R "${root}/${relative_path}." "${context}/${relative_path}" || return $?
                ;;
            *) k8s_image_stage_source_file "${root}" "${context}" "${relative_path}" || return $? ;;
        esac
    done <"${list}"
}

# Remove only this invocation's disposable mktemp context. Retry once after a late write.
# Args: $1 is the owned context directory. Persistent removal errors remain failures.
k8s_image_cleanup_context() {
    local context="$1"
    rm -rf "${context}" || rm -rf "${context}"
}

# Copy a prepared archive to a new local destination without replacing existing data.
# Args: $1 is the prepared archive; $2 is the requested output path.
k8s_image_export_build_context() {
    local archive="$1" output="$2"
    (set -o noclobber; cat "${archive}" >"${output}") || return $?
    printf 'Build context: %s\n' "${output}"
}

# Render the shared archive-backed Kaniko and publisher contract.
# Requires: render_kaniko_job_template is loaded by the calling builder.
# Args: $1 is the template, $2 the Job name, $3 the image, and $4 the Dockerfile.
# Environment: Registry, S3 context, mirror, retry, and publisher settings select the build.
# Outputs: Writes the manifest to stdout. No upload or Kubernetes mutation occurs.
k8s_image_render_archive_job() {
    local template_path="$1" job_name="$2" destination_image="$3" dockerfile="$4"
    KANIKO_CONTEXT="/workspace" \
    IMAGE_TAR_PATH="/image-tar/${job_name}/image.tar" \
    IMAGE_TAR_VOLUME_BLOCK=$'        - name: image-tar\n          emptyDir: {}' \
    REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
    GIT_CLONE_URL="" \
    GIT_CLONE_REF="" \
    GIT_AUTH_ENV_BLOCK="" \
    S3_SECRET_NAME="${S3_SECRET_NAME}" \
    S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
    S3_CONTEXT_KEY="${S3_CONTEXT_KEY}" \
    KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
    KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
    IMAGE_ARCHIVE_PUBLISHER_IMAGE="${IMAGE_ARCHIVE_PUBLISHER_IMAGE}" \
    GIT_SSH_ENV_BLOCK="" \
    GIT_SSH_VOLUME_BLOCK="" \
    GIT_SSH_VOLUME_MOUNT_BLOCK="" \
    KANIKO_BUILD_ARGS_BLOCK="" \
    render_kaniko_job_template \
        "${template_path}" "${job_name}" "${destination_image}" "${dockerfile}"
}

# Upload one prepared context, start its archive-backed Kaniko Job, and wait for the Job.
# Requires: render_kaniko_job_template is loaded by the calling builder.
# Args: $1 is the checkout root, $2 the context archive, $3 the S3 context key, $4 the Job
#   name, $5 the image, and $6 the Dockerfile path inside the context.
# Environment: K8S_NAMESPACE, S3_SECRET_NAME, S3_CONTEXT_BUCKET, the render settings, and
#   WAIT_TIMEOUT, which only the Job wait reads. IMAGE_PUBLISH_PARALLEL_COPIES defaults to 1.
# Outputs: Upload, apply, and wait progress. The caller reads the pushed digest after this.
k8s_image_run_archive_build() {
    local root="$1" archive="$2" context_key="$3" job_name="$4" destination_image="$5"
    local dockerfile="$6" manifest status
    ARCHIVE_PATH="${archive}" \
    K8S_NAMESPACE="${K8S_NAMESPACE}" \
    S3_SECRET_NAME="${S3_SECRET_NAME}" \
    S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
    S3_CONTEXT_KEY="${context_key}" \
        bash "${root}/splat/scripts/upload_buildctx_from_archive.sh" || return $?
    # Render the whole manifest before kubectl reads it. The assignment stays a plain command,
    # because a || list would turn off errexit for every step of the render.
    manifest="$(
        set -e
        S3_CONTEXT_KEY="${context_key}" \
        IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES:-1}" \
            k8s_image_render_archive_job "${root}/splat/k8s/jobs/build-train-image.job.yaml" \
            "${job_name}" "${destination_image}" "/workspace/${dockerfile}"
    )"
    status=$?
    if [[ "${status}" -ne 0 ]]; then
        return "${status}"
    fi
    kubectl -n "${K8S_NAMESPACE}" apply -f - <<<"${manifest}" || return $?
    "${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"
}

# Select one native image recipe without invoking Python or a cluster command.
# Args: $1 is the catalog, $2 the family, and $3 the component.
# Outputs: Tab-separated Dockerfile, image, export, and source-list fields.
# Returns: 1 when no component matches. Catalog read errors remain failures.
k8s_image_component_spec() {
    local catalog="$1" family="$2" component="$3"
    local row_family row_component dockerfile image export_name sources _review_key
    while IFS=$'\t' read -r row_family row_component dockerfile image export_name sources _review_key; do
        if [[ "${row_family}" == "${family}" && "${row_component}" == "${component}" ]]; then
            printf '%s\t%s\t%s\t%s\n' "${dockerfile}" "${image}" "${export_name}" "${sources}"
            return 0
        fi
    done <"${catalog}"
    return 1
}
