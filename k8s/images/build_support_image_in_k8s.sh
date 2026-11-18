#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push support images from their declared source contexts inside Kubernetes.
#
# Usage:
#   TAG=20260609-mcp-gpu bash k8s/images/build_support_image_in_k8s.sh
#
# Sorter runtime image example:
#   IMAGE_NAME=ihv-sort-unsorted TAG=20260616-rclone2 \
#     DOCKERFILE=ingestion/sorter/k8s/Dockerfile.sort-unsorted bash k8s/images/build_support_image_in_k8s.sh
#
# Set BUILD_CONTEXT_OUTPUT to a new path to export the context without upload or publication.
#
# Optional environment:
#   K8S_NAMESPACE            Namespace for upload/build Jobs (default: ihv-cenic)
#   REGISTRY_REPO            Destination registry repo prefix
#   IMAGE_NAME               Destination image name (default: ihv-sort-unsorted)
#   TAG                      Published image tag (default: yyyymmdd-hhmmss)
#   DOCKERFILE               Dockerfile path in the build context (default: ingestion/sorter/k8s/Dockerfile.sort-unsorted)
#   S3_SECRET_NAME           Secret used for S3 build-context upload
#   S3_CONTEXT_BUCKET        Bucket for the temporary build-context tarball
#   S3_CONTEXT_KEY_PREFIX    S3 key prefix for the uploaded build-context tarball
#   REGISTRY_SECRET_NAME     Registry Secret for image publication auth
#   KANIKO_IMAGE             Kaniko executor image
#   IMAGE_ARCHIVE_PUBLISHER_IMAGE  Canonical image-archive publisher image
#   SKIP_CONTEXT_UPLOAD      Set to 1 to reuse an existing S3 context object
#   WAIT_FOR_COMPLETION      Set to 0 to submit the build and return immediately

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../splat/scripts/manifest_rendering.sh
source "${root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=./k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=./k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-sort-unsorted}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${DOCKERFILE:=ingestion/sorter/k8s/Dockerfile.sort-unsorted}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"
: "${SKIP_CONTEXT_UPLOAD:=0}"
: "${WAIT_FOR_COMPLETION:=1}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd tar

if [[ -z "${BUILD_CONTEXT_INPUT:-}" ]]; then
    [[ -f "${root}/${DOCKERFILE}" ]] || {
        echo "Missing Dockerfile: ${root}/${DOCKERFILE}" >&2
        exit 2
    }
    [[ -f "${root}/requirements.txt" ]] || {
        echo "Missing requirements.txt" >&2
        exit 2
    }
fi
[[ -f "${root}/k8s/jobs/build-support-image.job.yaml" ]] || {
	echo "Missing Kaniko Job template" >&2
	exit 2
}
[[ -f "${root}/splat/scripts/upload_buildctx_from_archive.sh" ]] || {
	echo "Missing upload helper: ${root}/splat/scripts/upload_buildctx_from_archive.sh" >&2
	exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || {
	echo "Resolved empty tag after sanitization." >&2
	exit 2
}

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
job_name="$(k8s_image_build_job_name "${job_name}")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'k8s_image_cleanup_context "${tmpdir}"' EXIT

if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
    k8s_image_require_build_context_input
    archive_path="${BUILD_CONTEXT_INPUT}"
else
    archive_path="${tmpdir}/support-context.tgz"
    mkdir -p "${tmpdir}/context"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "requirements.txt"
    mkdir -p "${tmpdir}/context/$(dirname "${DOCKERFILE}")"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "${DOCKERFILE}"
    mkdir -p "${tmpdir}/context/common" "${tmpdir}/context/storage" "${tmpdir}/context/dev"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/environment.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/numeric_values.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/time_helpers.py"
    k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/subprocess_helpers.py"
    if [[ "${DOCKERFILE}" == "k8s/images/Dockerfile.image-archive-publisher" ]]; then
        mkdir -p "${tmpdir}/context/k8s/images"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/images/publish_image_archive.sh"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/images/publish_image_directory_chunks.sh"
    fi
    if [[ "${DOCKERFILE}" == "ingestion/sorter/k8s/Dockerfile.sort-unsorted" ]]; then
        # shellcheck source=./failure_logging_asset_paths.sh
        source "${root}/k8s/failure_logging/failure_logging_asset_paths.sh"
        mkdir -p \
            "${tmpdir}/context/GIS" \
            "${tmpdir}/context/map"
        cp -R "${root}/GIS/kmz" "${tmpdir}/context/GIS/kmz"
        cp -R "${root}/GIS/scripts" "${tmpdir}/context/GIS/scripts"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postgres_json.py"
        cp -R "${root}/ingestion/." "${tmpdir}/context/ingestion"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "dev/install/install_aws_cli.sh"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "dev/install/install_exiftool.sh"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "dev/install/install_rclone.sh"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/numeric_values.py"
        cp -R "${root}/storage/s3/." "${tmpdir}/context/storage/s3/"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/diagnostics/nextcloud_temp_files.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_cli.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_object_metadata.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_uri.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/text_values.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/geographic_distance.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/values/summary_values.py"
        mkdir -p "${tmpdir}/context/k8s"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "k8s/runtime/incluster_runtime.py"
            while IFS= read -r relative_path; do
            case "${relative_path}" in
            *.py)
                k8s_image_stage_source_file "${root}" "${tmpdir}/context" "${relative_path}"
                ;;
            esac
        done < <(failure_logging_asset_paths)
    fi
    find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${tmpdir}/context" -type f -name '*.pyc' -delete
    tar -czf "${archive_path}" -C "${tmpdir}/context" .
fi

if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
    k8s_image_export_build_context "${archive_path}" "${BUILD_CONTEXT_OUTPUT}"
    exit 0
fi

if [[ "${SKIP_CONTEXT_UPLOAD}" != "1" ]]; then
	ARCHIVE_PATH="${archive_path}" \
		K8S_NAMESPACE="${K8S_NAMESPACE}" \
		S3_SECRET_NAME="${S3_SECRET_NAME}" \
		S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
		S3_CONTEXT_KEY="${s3_context_key}" \
		bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"
else
	echo "Reusing existing S3 build context: s3://${S3_CONTEXT_BUCKET}/${s3_context_key}" >&2
fi

job_yaml="${tmpdir}/build-support-image.yaml"
render_placeholder_template \
	"${root}/k8s/jobs/build-support-image.job.yaml" \
	JOB_NAME "${job_name}" \
	DESTINATION_IMAGE "${destination_image}" \
	DOCKERFILE "${DOCKERFILE}" \
	REGISTRY_SECRET_NAME "${REGISTRY_SECRET_NAME}" \
	S3_SECRET_NAME "${S3_SECRET_NAME}" \
	S3_CONTEXT_BUCKET "${S3_CONTEXT_BUCKET}" \
	S3_CONTEXT_KEY "${s3_context_key}" \
	KANIKO_IMAGE "${KANIKO_IMAGE}" \
	IMAGE_ARCHIVE_PUBLISHER_IMAGE "${IMAGE_ARCHIVE_PUBLISHER_IMAGE}" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"

published_image="${destination_image}"
if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
	[[ -x "${root}/k8s/jobs/wait_job.sh" ]] || {
		echo "Missing wait helper: ${root}/k8s/jobs/wait_job.sh" >&2
		exit 2
	}
	WAIT_TIMEOUT=2h "${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"
	image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
	    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"
	published_image="${REGISTRY_REPO}/${IMAGE_NAME}@${image_digest}"
	echo "Built and pushed immutable image: ${published_image}" >&2
else
	echo "Submitted in-cluster support image build: ${job_name}" >&2
	echo "Track it with: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${job_name} --all-containers --tail=200" >&2
fi

echo "export SUPPORT_IMAGE=${published_image}"
# Retain the original output for existing operator callers.
echo "export MCP_IMAGE=${published_image}"
echo "export MCP_IMAGE_TAG=${destination_image}"
echo "export MCP_IMAGE_BUILD_JOB=${job_name}"
