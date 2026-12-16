#!/usr/bin/env bash

# Purpose: Validate build inputs, select native recipes, run archive builds, and resolve digests.
# Usage: Source from an in-cluster image build or rollout script after enabling its shell mode.
#   A builder supplies its context function to k8s_image_build_prepare, then publishes with
#   k8s_image_build_publish or with its own Job template.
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

# k8s_image_registry_digest prints the manifest digest of one tagged registry image.
# Args:
#   $1: repository checkout root containing the Python package
#   $2: tagged destination image, including registry host and repository path
#   $3: namespace containing the registry credential Secret
#   $4: registry credential Secret name
# Outputs:
#   The sha256 digest on stdout. The reason goes to stderr when the lookup fails.
# Returns:
#   0 with a digest, or 1 when the manifest is absent or the lookup fails. A lost request
#   repeats after 5, 10, and 20 seconds, because a build runs this after it publishes.
k8s_image_registry_digest() {
	local root="$1" destination_image="$2" namespace="$3" secret_name="$4"
	PYTHONPATH="${root}${PYTHONPATH:+:${PYTHONPATH}}" python3 -m k8s.images.gitlab_registry \
		"${destination_image}" --secret-namespace "${namespace}" --secret-name "${secret_name}"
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

# Pack one staged context without Python bytecode or macOS metadata.
# Args: $1 is the staged context folder and $2 the new archive path.
# Notes: COPYFILE_DISABLE and the ._* exclusion keep AppleDouble files out of the archive.
k8s_image_pack_context() {
    local context="$1" archive="$2"
    find "${context}" -type d -name __pycache__ -prune -exec rm -rf {} + || return $?
    find "${context}" -type f -name '*.pyc' -delete || return $?
    COPYFILE_DISABLE=1 tar --exclude='._*' --exclude='.DS_Store' -czf "${archive}" -C "${context}" .
}

# Copy a prepared archive to a new local destination without replacing existing data.
# Args: $1 is the prepared archive; $2 is the requested output path.
k8s_image_export_build_context() {
    local archive="$1" output="$2"
    (set -o noclobber; cat "${archive}" >"${output}") || return $?
    printf 'Build context: %s\n' "${output}"
}

# Render the shared archive-backed Kaniko Job, which pushes the image itself.
# Requires: render_kaniko_job_template is loaded by the calling builder.
# Args: $1 is the template, $2 the Job name, $3 the image, and $4 the Dockerfile.
# Environment: Registry, S3 context, mirror, and retry settings select the build.
# Outputs: Writes the manifest to stdout. No upload or Kubernetes mutation occurs.
k8s_image_render_archive_job() {
    local template_path="$1" job_name="$2" destination_image="$3" dockerfile="$4"
    KANIKO_CONTEXT="/workspace" \
    REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
    GIT_CLONE_URL="" \
    GIT_CLONE_REF="" \
    GIT_AUTH_ENV_BLOCK="" \
    S3_SECRET_NAME="${S3_SECRET_NAME}" \
    S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
    S3_CONTEXT_KEY="${S3_CONTEXT_KEY}" \
    KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
    KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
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
#   name, $5 the image, $6 the Dockerfile path inside the context, and the optional $7 the
#   Kaniko memory for this image. An exported IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY wins
#   over $7, and without either the Job keeps the default of k8s_image_build_resources.sh.
# Environment: K8S_NAMESPACE, S3_SECRET_NAME, S3_CONTEXT_BUCKET, the render settings, and
#   WAIT_TIMEOUT, which only the Job wait reads.
# Outputs: Upload, apply, and wait progress. The caller reads the pushed digest after this.
k8s_image_run_archive_build() {
    local root="$1" archive="$2" context_key="$3" job_name="$4" destination_image="$5"
    local dockerfile="$6" kaniko_memory="${IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY:-${7:-}}"
    local manifest status
    ARCHIVE_PATH="${archive}" \
    K8S_NAMESPACE="${K8S_NAMESPACE}" \
    S3_SECRET_NAME="${S3_SECRET_NAME}" \
    S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
    S3_CONTEXT_KEY="${context_key}" \
        bash "${root}/k8s/images/upload_buildctx_from_archive.sh" || return $?
    # Render the whole manifest before kubectl reads it. The assignment stays a plain command,
    # because a || list would turn off errexit for every step of the render.
    manifest="$(
        set -e
        if [[ -n "${kaniko_memory}" ]]; then
            export IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY="${kaniko_memory}"
        fi
        S3_CONTEXT_KEY="${context_key}" \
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

# Settle one image build: shared settings, build identity, and the context archive.
# Args: $1 is the image name under REGISTRY_REPO. $2 names the builder's context function,
#   which this function calls as `$2 ARCHIVE SCRATCH`. The context function writes the new
#   ARCHIVE. SCRATCH is an empty private folder that also holds ARCHIVE, so stage the context
#   in a subfolder. A prepared BUILD_CONTEXT_INPUT archive skips the context function.
# Environment: Sets the defaults of K8S_NAMESPACE, REGISTRY_REPO, TAG, REGISTRY_SECRET_NAME,
#   S3_SECRET_NAME, S3_CONTEXT_BUCKET, S3_CONTEXT_KEY_PREFIX, KANIKO_REGISTRY_MIRROR, and
#   KANIKO_IMAGE_DOWNLOAD_RETRY, and sanitizes TAG. IHV_IMAGE_BUILD_JOB_NAME can name the Job.
# Sets: destination_image, job_name, s3_context_key, archive_path, and build_scratch. The
#   EXIT trap removes build_scratch, and replaces any earlier EXIT trap.
# Exits: 2 for a missing command, an empty tag, a bad Job name, or a bad prepared archive.
#   0 after it exports the context to BUILD_CONTEXT_OUTPUT, before any cluster command.
#   Call it as a plain command, so that errexit stays on in the context function.
k8s_image_build_prepare() {
    local image_name="$1" write_context="$2"
    : "${K8S_NAMESPACE:=ihv-cenic}"
    : "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
    : "${TAG:=$(date +%Y%m%d-%H%M%S)}"
    : "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
    : "${S3_SECRET_NAME:=s3-credentials}"
    : "${S3_CONTEXT_BUCKET:=ihv-cenic}"
    : "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
    : "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
    : "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"
    k8s_image_require_cmd kubectl
    k8s_image_require_cmd python3
    k8s_image_require_cmd tar

    TAG="$(k8s_image_sanitize_tag "${TAG}")"
    if [[ -z "${TAG}" ]]; then
        echo "Resolved empty tag after sanitization." >&2
        exit 2
    fi
    destination_image="${REGISTRY_REPO}/${image_name}:${TAG}"
    job_name="$(k8s_image_sanitize_k8s_name "build-${image_name}-${TAG}-$(date +%H%M%S)")"
    job_name="$(k8s_image_build_job_name "${job_name}")" || exit 2
    s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${image_name}-${TAG}.tgz"

    build_scratch="$(mktemp -d)"
    trap 'k8s_image_cleanup_context "${build_scratch}"' EXIT
    if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
        k8s_image_require_build_context_input
        archive_path="${BUILD_CONTEXT_INPUT}"
        return 0
    fi
    archive_path="${build_scratch}/context.tgz"
    "${write_context}" "${archive_path}" "${build_scratch}"
    if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
        k8s_image_export_build_context "${archive_path}" "${BUILD_CONTEXT_OUTPUT}"
        exit 0
    fi
}

# Publish the build that k8s_image_build_prepare settled, and resolve its pushed digest.
# Requires: render_kaniko_job_template is loaded by the calling builder.
# Args: $1 is the checkout root, $2 the Dockerfile path inside the context, and the optional
#   $3 the Kaniko memory for this image, as k8s_image_run_archive_build reads it.
# Environment: The settings of k8s_image_build_prepare, and WAIT_TIMEOUT for the Job wait.
# Sets: immutable_image, the pushed image by digest.
# Exits: 2 when the Job template, the upload helper, or the wait helper is missing. Call it as a
#   plain command, so that errexit stays on through the render of the Job.
k8s_image_build_publish() {
    local root="$1" dockerfile="$2" kaniko_memory="${3:-}" image_digest
    local template="${root}/splat/k8s/jobs/build-train-image.job.yaml"
    local upload_helper="${root}/k8s/images/upload_buildctx_from_archive.sh"
    local wait_helper="${root}/k8s/jobs/wait_job.sh"
    [[ -f "${template}" ]] || { echo "Missing job template: ${template}" >&2; exit 2; }
    [[ -f "${upload_helper}" ]] || { echo "Missing upload helper: ${upload_helper}" >&2; exit 2; }
    [[ -x "${wait_helper}" ]] || { echo "Missing wait helper: ${wait_helper}" >&2; exit 2; }

    k8s_image_run_archive_build "${root}" "${archive_path}" "${s3_context_key}" "${job_name}" \
        "${destination_image}" "${dockerfile}" "${kaniko_memory}"
    image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
        "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"
    # shellcheck disable=SC2034 # The calling builder prints immutable_image.
    immutable_image="${destination_image%:*}@${image_digest}"
}

# Select one native image recipe without invoking Python or a cluster command.
# Args: $1 is the catalog, $2 the family, and $3 the component.
# Outputs: Tab-separated Dockerfile, image, export, source-list, and Kaniko memory fields.
# Returns: 1 when no component matches. Catalog read errors remain failures.
k8s_image_component_spec() {
    local catalog="$1" family="$2" component="$3"
    local row_family row_component dockerfile image export_name sources _review_key memory
    while IFS=$'\t' read -r row_family row_component dockerfile image export_name sources _review_key memory; do
        if [[ "${row_family}" == "${family}" && "${row_component}" == "${component}" ]]; then
            printf '%s\t%s\t%s\t%s\t%s\n' "${dockerfile}" "${image}" "${export_name}" "${sources}" "${memory}"
            return 0
        fi
    done <"${catalog}"
    return 1
}
