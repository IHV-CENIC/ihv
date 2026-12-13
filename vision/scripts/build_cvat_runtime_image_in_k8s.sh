#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push one CVAT runtime image from a minimal, checkout-owned context.
#
# Usage:
#   CVAT_COMPONENT=server TAG=20260813-runtime bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=sam3 TAG=20260813-runtime bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=yolo26 TAG=20260813-runtime bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=gateway TAG=20260813-runtime bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-frontend TAG=20260926 bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-launcher TAG=20260926 bash vision/scripts/build_cvat_runtime_image_in_k8s.sh
#
# Build inputs: the context holds the Dockerfile plus each file and folder that the component's
# source list names. The sources column of k8s/images/native-image-catalog.tsv gives that list.
# The semantic-frontend context also gets the pinned upstream CVAT source, which
# vision/cvat_ui/prepare_source.py downloads.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../k8s/jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=../../k8s/images/k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=../../k8s/images/k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${CVAT_COMPONENT:=server}"
: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"
: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"

component_spec="$(k8s_image_component_spec "${root}/k8s/images/native-image-catalog.tsv" cvat "${CVAT_COMPONENT}")" || {
    echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}" >&2
    exit 2
}
IFS=$'\t' read -r dockerfile_relative_path image_name export_name component_sources_file kaniko_memory \
    <<<"${component_spec}"
dockerfile_name="${dockerfile_relative_path##*/}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd tar

dockerfile_path="${root}/${dockerfile_relative_path}"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing ${template_path}" >&2; exit 2; }
[[ -x "${root}/k8s/jobs/wait_job.sh" ]] || {
    echo "Missing ${root}/k8s/jobs/wait_job.sh" >&2
    exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty image tag." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${image_name}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${image_name}-${TAG}-$(date +%H%M%S)")"
job_name="${job_name:0:63}"
job_name="${job_name%-}"
job_name="$(k8s_image_build_job_name "${job_name}")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${image_name}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT
if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
    k8s_image_require_build_context_input
    archive_path="${BUILD_CONTEXT_INPUT}"
else
    [[ -f "${root}/${component_sources_file}" ]] || {
        echo "Missing source list for ${CVAT_COMPONENT}: ${component_sources_file} (native-image-catalog.tsv)" >&2
        exit 2
    }
    mkdir -p "${tmpdir}/context/vision/k8s"
    cp "${dockerfile_path}" "${tmpdir}/context/vision/k8s/${dockerfile_name}"

    if [[ "${CVAT_COMPONENT}" == "semantic-frontend" ]]; then
        python3 "${root}/vision/cvat_ui/prepare_source.py" "${tmpdir}/context/cvat-source"
    fi
    k8s_image_stage_source_list "${root}" "${tmpdir}/context" "${root}/${component_sources_file}"
    find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${tmpdir}/context" -type f -name '*.pyc' -delete

    archive_path="${tmpdir}/${image_name}-context.tgz"
    COPYFILE_DISABLE=1 tar --exclude='._*' --exclude='.DS_Store' -czf "${archive_path}" -C "${tmpdir}/context" .
fi
if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
    k8s_image_export_build_context "${archive_path}" "${BUILD_CONTEXT_OUTPUT}"
    exit 0
fi

# Wait as long as the Job's own deadline. A large image can still be publishing after an
# hour, and the wait returns early when the Job fails.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-${IMAGE_BUILD_DEADLINE_SECONDS:-14400}s}" \
    k8s_image_run_archive_build "${root}" "${archive_path}" "${s3_context_key}" \
    "${job_name}" "${destination_image}" "vision/k8s/${dockerfile_name}" "${kaniko_memory}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}")"

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable CVAT image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
echo "export ${export_name}_TAG=${destination_image}"
echo "export CVAT_BUILD_JOB=${job_name}"
