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
#     DOCKERFILE=ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted bash k8s/images/build_support_image_in_k8s.sh
#
# Set BUILD_CONTEXT_OUTPUT to a new path to export the context without upload or publication.
#
# Build inputs: the context holds the Dockerfile plus each file and folder that its source
# list names. The list sits beside the Dockerfile as <name>-sources.list. For example, the
# builder stages sort-unsorted-sources.list for Dockerfile.sort-unsorted. The sorter context
# also gets the failure-logging Python modules that
# k8s/failure_logging/failure_logging_asset_paths.sh lists.
#
# Optional environment:
#   K8S_NAMESPACE            Namespace for upload/build Jobs (default: ihv-cenic)
#   REGISTRY_REPO            Destination registry repo prefix
#   IMAGE_NAME               Destination image name (default: ihv-sort-unsorted)
#   TAG                      Published image tag (default: yyyymmdd-hhmmss)
#   DOCKERFILE               Dockerfile path in the build context (default: ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted)
#                            Its source list must exist unless BUILD_CONTEXT_INPUT is set.
#   S3_SECRET_NAME           Secret used for S3 build-context upload
#   S3_CONTEXT_BUCKET        Bucket for the temporary build-context tarball
#   S3_CONTEXT_KEY_PREFIX    S3 key prefix for the uploaded build-context tarball
#   REGISTRY_SECRET_NAME     Registry Secret for the Kaniko push
#   KANIKO_IMAGE             Kaniko executor image
#   SKIP_CONTEXT_UPLOAD      Set to 1 to reuse an existing S3 context object
#   WAIT_FOR_COMPLETION      Set to 0 to submit the build and return immediately

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=./k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=./k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${IMAGE_NAME:=ihv-sort-unsorted}"
: "${DOCKERFILE:=ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted}"
: "${SKIP_CONTEXT_UPLOAD:=0}"
: "${WAIT_FOR_COMPLETION:=1}"

dockerfile_name="${DOCKERFILE##*/}"
source_list="${DOCKERFILE%/*}/${dockerfile_name#Dockerfile.}-sources.list"
if [[ -z "${BUILD_CONTEXT_INPUT:-}" ]]; then
    [[ -f "${root}/${DOCKERFILE}" ]] || {
        echo "Missing Dockerfile: ${root}/${DOCKERFILE}" >&2
        exit 2
    }
    [[ -f "${root}/${source_list}" ]] || {
        echo "Missing source list: ${root}/${source_list} (Dockerfile.<name> reads <name>-sources.list beside it)" >&2
        exit 2
    }
fi
[[ -f "${root}/k8s/jobs/build-support-image.job.yaml" ]] || {
	echo "Missing Kaniko Job template" >&2
	exit 2
}
[[ -f "${root}/k8s/images/upload_buildctx_from_archive.sh" ]] || {
	echo "Missing upload helper: ${root}/k8s/images/upload_buildctx_from_archive.sh" >&2
	exit 2
}

# Stage the Dockerfile and its source list in $2/context, then pack them into $1.
write_support_context() {
    local archive="$1" scratch="$2" context="$2/context"
    k8s_image_stage_source_file "${root}" "${context}" "${DOCKERFILE}"
    k8s_image_stage_source_list "${root}" "${context}" "${root}/${source_list}"
    if [[ "${DOCKERFILE}" == "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted" ]]; then
        # The sorter also carries the failure-logging Python modules. Their owner lists them.
        # shellcheck source=../failure_logging/failure_logging_asset_paths.sh
        source "${root}/k8s/failure_logging/failure_logging_asset_paths.sh"
        failure_logging_asset_paths | grep '\.py$' >"${scratch}/failure-logging-python.list"
        k8s_image_stage_source_list "${root}" "${context}" \
            "${scratch}/failure-logging-python.list"
    fi
    k8s_image_pack_context "${context}" "${archive}"
}

k8s_image_build_prepare "${IMAGE_NAME}" write_support_context

if [[ "${SKIP_CONTEXT_UPLOAD}" != "1" ]]; then
	ARCHIVE_PATH="${archive_path}" \
		K8S_NAMESPACE="${K8S_NAMESPACE}" \
		S3_SECRET_NAME="${S3_SECRET_NAME}" \
		S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
		S3_CONTEXT_KEY="${s3_context_key}" \
		bash "${root}/k8s/images/upload_buildctx_from_archive.sh"
else
	echo "Reusing existing S3 build context: s3://${S3_CONTEXT_BUCKET}/${s3_context_key}" >&2
fi

job_yaml="${build_scratch}/build-support-image.yaml"
render_placeholder_template \
	"${root}/k8s/jobs/build-support-image.job.yaml" \
	JOB_NAME "${job_name}" \
	DESTINATION_IMAGE "${destination_image}" \
	DOCKERFILE "${DOCKERFILE}" \
	REGISTRY_SECRET_NAME "${REGISTRY_SECRET_NAME}" \
	S3_SECRET_NAME "${S3_SECRET_NAME}" \
	S3_CONTEXT_BUCKET "${S3_CONTEXT_BUCKET}" \
	S3_CONTEXT_KEY "${s3_context_key}" \
	KANIKO_IMAGE "${KANIKO_IMAGE}" >"${job_yaml}"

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
