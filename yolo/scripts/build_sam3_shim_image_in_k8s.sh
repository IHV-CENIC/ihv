#!/usr/bin/env bash
set -euo pipefail

# Build and push the CVAT SAM3 Nuclio-compatible shim image from inside Kubernetes.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/common_manifest_jobs.sh
source "${root}/splat/scripts/common_manifest_jobs.sh"
# shellcheck source=../../scripts/k8s_image_build_common.sh
source "${root}/scripts/k8s_image_build_common.sh"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=cvat-sam3-shim}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"
: "${SKOPEO_IMAGE:=quay.io/skopeo/stable:v1.21.0}"
: "${UPLOAD_BUILDCTX_HELPER:=${root}/splat/scripts/upload_buildctx_from_archive.sh}"
: "${WAIT_JOB_HELPER:=${root}/scripts/wait_job.sh}"

dockerfile_path="${root}/yolo/k8s/Dockerfile.sam3-shim"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd tar
[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing job template: ${template_path}" >&2; exit 2; }
[[ -f "${UPLOAD_BUILDCTX_HELPER}" ]] || { echo "Missing upload helper: ${UPLOAD_BUILDCTX_HELPER}" >&2; exit 2; }
[[ -x "${WAIT_JOB_HELPER}" ]] || { echo "Missing wait helper: ${WAIT_JOB_HELPER}" >&2; exit 2; }

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty tag after sanitization." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

mkdir -p "${tmpdir}/context/yolo/k8s" "${tmpdir}/context/yolo/sam3_shim"
cp "${dockerfile_path}" "${tmpdir}/context/yolo/k8s/Dockerfile.sam3-shim"
cp -R "${root}/yolo/sam3_shim/." "${tmpdir}/context/yolo/sam3_shim/"
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +
find "${tmpdir}/context" -type f -name '*.pyc' -delete
tar -czf "${tmpdir}/sam3-shim-context.tgz" -C "${tmpdir}/context" .

ARCHIVE_PATH="${tmpdir}/sam3-shim-context.tgz" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${UPLOAD_BUILDCTX_HELPER}"

job_yaml="${tmpdir}/build-sam3-shim.yaml"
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
SKOPEO_IMAGE="${SKOPEO_IMAGE}" \
GIT_SSH_ENV_BLOCK="" \
GIT_SSH_VOLUME_BLOCK="" \
GIT_SSH_VOLUME_MOUNT_BLOCK="" \
KANIKO_BUILD_ARGS_BLOCK="" \
render_kaniko_job_template \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/yolo/k8s/Dockerfile.sam3-shim" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
"${WAIT_JOB_HELPER}" "${job_name}" "${K8S_NAMESPACE}"

echo "Built & pushed in-cluster: ${destination_image}" >&2
echo "export SAM3_SHIM_IMAGE=${destination_image}"
echo "export SAM3_SHIM_BUILD_JOB=${job_name}"

