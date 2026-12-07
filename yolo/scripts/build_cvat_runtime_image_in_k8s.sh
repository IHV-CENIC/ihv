#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build and push one CVAT runtime image from a minimal, checkout-owned context.
#
# Usage:
#   CVAT_COMPONENT=server TAG=20260813-runtime bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=sam3 TAG=20260813-runtime bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=yolo26 TAG=20260813-runtime bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=gateway TAG=20260813-runtime bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-frontend TAG=20260926 bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh
#   CVAT_COMPONENT=semantic-launcher TAG=20260926 bash yolo/scripts/build_cvat_runtime_image_in_k8s.sh

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${root}/splat/scripts/manifest_rendering.sh"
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
: "${IMAGE_PUBLISH_PARALLEL_COPIES:=1}"

component_spec="$(k8s_image_component_spec "${root}/k8s/images/native-image-catalog.tsv" cvat "${CVAT_COMPONENT}")" || {
    echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}" >&2
    exit 2
}
IFS=$'\t' read -r dockerfile_relative_path image_name export_name _component_sources_file <<<"${component_spec}"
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
    mkdir -p "${tmpdir}/context/yolo/k8s"
    cp "${dockerfile_path}" "${tmpdir}/context/yolo/k8s/${dockerfile_name}"

    case "${CVAT_COMPONENT}" in
    server)
        cp -R "${root}/yolo/cvat_server" "${tmpdir}/context/yolo/cvat_server"
        ;;
    sam3)
        cp -R "${root}/yolo/sam3_shim" "${tmpdir}/context/yolo/sam3_shim"
        ;;
    yolo26)
        cp -R "${root}/yolo/yolo26_shim" "${tmpdir}/context/yolo/yolo26_shim"
        ;;
    gateway)
        cp -R "${root}/yolo/serverless_gateway" "${tmpdir}/context/yolo/serverless_gateway"
        ;;
    semantic-frontend)
        python3 "${root}/yolo/cvat_ui/prepare_source.py" "${tmpdir}/context/cvat-source"
        mkdir -p "${tmpdir}/context/yolo/semantic_launcher"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/semantic_launcher/cvat-plugin.js"
        ;;
    semantic-launcher)
        mkdir -p "${tmpdir}/context/storage"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_client.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/scripts/sam3_dense_semantic_i360_p.py"
        cp -R "${root}/yolo/semantic_launcher" "${tmpdir}/context/yolo/semantic_launcher"
        ;;
    esac

    # Both runtimes import the same file digest owner from the staged package.
    if [[ "${CVAT_COMPONENT}" == "yolo26" || "${CVAT_COMPONENT}" == "semantic-launcher" ]]; then
        mkdir -p "${tmpdir}/context/common"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/file_hashes.py"
    fi

    if [[ "${CVAT_COMPONENT}" == "sam3" || "${CVAT_COMPONENT}" == "yolo26" || "${CVAT_COMPONENT}" == "gateway" ]]; then
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shim_routes.py"
    fi
    if [[ "${CVAT_COMPONENT}" == "sam3" || "${CVAT_COMPONENT}" == "yolo26" ]]; then
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shim_support.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shim_contracts.py"
        k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shim_http.py"
    fi
    find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "${tmpdir}/context" -type f -name '*.pyc' -delete

    archive_path="${tmpdir}/${image_name}-context.tgz"
    tar -czf "${archive_path}" -C "${tmpdir}/context" .
fi
if [[ -n "${BUILD_CONTEXT_OUTPUT:-}" ]]; then
    k8s_image_export_build_context "${archive_path}" "${BUILD_CONTEXT_OUTPUT}"
    exit 0
fi

ARCHIVE_PATH="${archive_path}" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"

job_yaml="${tmpdir}/build-${image_name}.yaml"
S3_CONTEXT_KEY="${s3_context_key}" \
IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}" \
k8s_image_render_archive_job \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/yolo/k8s/${dockerfile_name}" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
# Wait as long as the Job's own deadline. A large image can still be publishing after an
# hour, and the wait returns early when the Job fails.
WAIT_TIMEOUT="${WAIT_TIMEOUT:-${IMAGE_BUILD_DEADLINE_SECONDS:-14400}s}" \
    "${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}" "digest")"

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable CVAT image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
echo "export ${export_name}_TAG=${destination_image}"
echo "export CVAT_BUILD_JOB=${job_name}"
