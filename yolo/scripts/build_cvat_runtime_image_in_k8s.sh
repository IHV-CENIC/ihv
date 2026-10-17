#!/usr/bin/env bash
set -euo pipefail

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
# shellcheck source=../../k8s/k8s_runtime_images.sh
source "${root}/k8s/k8s_runtime_images.sh"
# shellcheck source=../../k8s/k8s_image_build_common.sh
source "${root}/k8s/k8s_image_build_common.sh"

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

case "${CVAT_COMPONENT}" in
server)
    dockerfile_name="Dockerfile.cvat-server"
    image_name="cvat-server-ihv"
    export_name="CVAT_SERVER_IMAGE"
    ;;
sam3)
    dockerfile_name="Dockerfile.sam3-shim"
    image_name="cvat-sam3-shim"
    export_name="CVAT_SAM3_IMAGE"
    ;;
yolo26)
    dockerfile_name="Dockerfile.cvat-yolo26-shim"
    image_name="cvat-yolo26-shim"
    export_name="CVAT_YOLO26_IMAGE"
    ;;
gateway)
    dockerfile_name="Dockerfile.cvat-serverless-gateway"
    image_name="cvat-serverless-gateway"
    export_name="CVAT_GATEWAY_IMAGE"
    ;;
semantic-frontend)
    dockerfile_name="Dockerfile.cvat-semantic-frontend"
    image_name="cvat-semantic-frontend"
    export_name="CVAT_SEMANTIC_FRONTEND_IMAGE"
    ;;
semantic-launcher)
    dockerfile_name="Dockerfile.cvat-semantic-launcher"
    image_name="cvat-semantic-launcher"
    export_name="CVAT_SEMANTIC_LAUNCHER_IMAGE"
    ;;
*)
    echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}" >&2
    exit 2
    ;;
esac

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd tar

dockerfile_path="${root}/yolo/k8s/${dockerfile_name}"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
[[ -f "${dockerfile_path}" ]] || { echo "Missing ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing ${template_path}" >&2; exit 2; }
[[ -x "${root}/k8s/wait_job.sh" ]] || {
    echo "Missing ${root}/k8s/wait_job.sh" >&2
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
    cp "${root}/yolo/semantic_launcher/cvat-plugin.js" "${tmpdir}/context/yolo/semantic_launcher/cvat-plugin.js"
    ;;
semantic-launcher)
    cp -R "${root}/yolo/semantic_launcher" "${tmpdir}/context/yolo/semantic_launcher"
    ;;
esac

# Both runtimes import the same file digest owner from the staged package.
if [[ "${CVAT_COMPONENT}" == "yolo26" || "${CVAT_COMPONENT}" == "semantic-launcher" ]]; then
    mkdir -p "${tmpdir}/context/common"
    cp "${root}/common/__init__.py" "${tmpdir}/context/common/__init__.py"
    cp "${root}/common/file_hashes.py" "${tmpdir}/context/common/file_hashes.py"
fi

if [[ "${CVAT_COMPONENT}" == "sam3" || "${CVAT_COMPONENT}" == "yolo26" || "${CVAT_COMPONENT}" == "gateway" ]]; then
    cp "${root}/yolo/cvat_shim_routes.py" "${tmpdir}/context/yolo/cvat_shim_routes.py"
fi
if [[ "${CVAT_COMPONENT}" == "sam3" || "${CVAT_COMPONENT}" == "yolo26" ]]; then
    cp "${root}/yolo/cvat_shim_support.py" "${tmpdir}/context/yolo/cvat_shim_support.py"
    cp "${root}/yolo/cvat_shim_contracts.py" "${tmpdir}/context/yolo/cvat_shim_contracts.py"
    cp "${root}/yolo/cvat_shim_http.py" "${tmpdir}/context/yolo/cvat_shim_http.py"
fi
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
find "${tmpdir}/context" -type f -name '*.pyc' -delete

archive_path="${tmpdir}/${image_name}-context.tgz"
tar -czf "${archive_path}" -C "${tmpdir}/context" .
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
KANIKO_CONTEXT="/workspace" \
IMAGE_TAR_PATH="/image-tar/${job_name}/image.tar" \
IMAGE_TAR_VOLUME_BLOCK=$'        - name: image-tar\n          emptyDir: {}' \
REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
GIT_CLONE_URL="" \
GIT_CLONE_REF="" \
GIT_AUTH_ENV_BLOCK="" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
IMAGE_ARCHIVE_PUBLISHER_IMAGE="${IMAGE_ARCHIVE_PUBLISHER_IMAGE}" \
IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}" \
GIT_SSH_ENV_BLOCK="" \
GIT_SSH_VOLUME_BLOCK="" \
GIT_SSH_VOLUME_MOUNT_BLOCK="" \
KANIKO_BUILD_ARGS_BLOCK="" \
render_kaniko_job_template \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/yolo/k8s/${dockerfile_name}" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-60m}" \
    "${root}/k8s/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}" \
    "${K8S_NAMESPACE}" "${REGISTRY_SECRET_NAME}" "digest")"

immutable_image="${REGISTRY_REPO}/${image_name}@${image_digest}"
echo "Built and pushed immutable CVAT image: ${immutable_image}" >&2
echo "export ${export_name}=${immutable_image}"
echo "export ${export_name}_TAG=${destination_image}"
echo "export CVAT_BUILD_JOB=${job_name}"
