#!/usr/bin/env bash
set -euo pipefail

# Build and push the I360 MediaSDK stitching runtime image inside Kubernetes.
#
# The Linux SDK zip is intentionally staged from local/operator storage into the temporary build
# context instead of being checked into git. Kaniko builds on an Ubuntu 22.04 CUDA 11.7 base image,
# installs the packaged libMediaSDK deb, compiles the packaged sample stitcher, and adds the
# repo-owned Python adapter as `ihv-i360-media-sdk-stitch`.
#
# Usage:
#   eval "$(TAG=20260726-i360-mediasdk bash map/scripts/build_i360_media_sdk_image_in_k8s.sh)"
#
# Optional environment:
#   I360_SDK_ZIP_PATH       Local path to Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip
#                           (default: /Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/...).
#   K8S_NAMESPACE           Namespace for build/upload Jobs (default: ihv-cenic).
#   REGISTRY_REPO           Registry repo prefix
#                           (default: gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv).
#   IMAGE_NAME              Image name under REGISTRY_REPO (default: ihv-map-i360-media-sdk).
#   TAG                     Published image tag (default: yyyymmdd-hhmmss).
#   REGISTRY_SECRET_NAME    Docker config Secret for Kaniko + publisher auth.
#   S3_SECRET_NAME          Secret used by the build-context upload path.
#   S3_CONTEXT_BUCKET       Bucket for temporary build-context tarballs.
#   S3_CONTEXT_KEY_PREFIX   S3 key prefix for uploaded build-context tarballs.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

: "${I360_SDK_ZIP_PATH:=/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip}"
: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-map-i360-media-sdk}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"

dockerfile_path="${root}/map/k8s/Dockerfile.i360-media-sdk"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
manifest_rendering_sh="${root}/splat/scripts/manifest_rendering.sh"
image_build_common_sh="${root}/scripts/k8s_image_build_common.sh"
upload_helper="${root}/splat/scripts/upload_buildctx_from_archive.sh"

# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${manifest_rendering_sh}"
# shellcheck source=../../scripts/k8s_runtime_images.sh
source "${root}/scripts/k8s_runtime_images.sh"
# shellcheck source=../../scripts/k8s_image_build_common.sh
source "${image_build_common_sh}"

: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd shasum
k8s_image_require_cmd tar
k8s_image_require_cmd unzip

[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing job template: ${template_path}" >&2; exit 2; }
[[ -f "${upload_helper}" ]] || { echo "Missing upload helper: ${upload_helper}" >&2; exit 2; }
[[ -x "${root}/scripts/wait_job.sh" ]] || { echo "Missing wait helper: ${root}/scripts/wait_job.sh" >&2; exit 2; }
[[ -s "${I360_SDK_ZIP_PATH}" ]] || { echo "Missing non-empty SDK zip: ${I360_SDK_ZIP_PATH}" >&2; exit 2; }

unzip -t "${I360_SDK_ZIP_PATH}" >/dev/null

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty registry tag." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
job_name="${job_name:0:63}"
job_name="${job_name%-}"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

mkdir -p \
  "${tmpdir}/context/map/k8s" \
  "${tmpdir}/context/map/ingestion" \
  "${tmpdir}/context/scripts" \
  "${tmpdir}/context/sdk"
cp "${dockerfile_path}" "${tmpdir}/context/map/k8s/Dockerfile.i360-media-sdk"
cp "${root}/scripts/__init__.py" "${tmpdir}/context/scripts/__init__.py"
cp "${root}/scripts/file_hashes.py" "${tmpdir}/context/scripts/file_hashes.py"
cp "${root}/scripts/json_helpers.py" "${tmpdir}/context/scripts/json_helpers.py"
cp "${root}/map/__init__.py" "${tmpdir}/context/map/__init__.py"
cp "${root}/map/ingestion/__init__.py" "${tmpdir}/context/map/ingestion/__init__.py"
cp "${root}/map/ingestion/i360_media_sdk_adapter.py" "${tmpdir}/context/map/ingestion/i360_media_sdk_adapter.py"
cp "${root}/map/ingestion/i360_media_sdk_command.py" "${tmpdir}/context/map/ingestion/i360_media_sdk_command.py"
cp "${root}/map/ingestion/i360_metadata_attachment.py" "${tmpdir}/context/map/ingestion/i360_metadata_attachment.py"
cp "${root}/map/ingestion/i360_metadata_attachment_contracts.py" "${tmpdir}/context/map/ingestion/i360_metadata_attachment_contracts.py"
cp "${root}/map/ingestion/i360_metadata_attachment_decoder.py" "${tmpdir}/context/map/ingestion/i360_metadata_attachment_decoder.py"
cp "${root}/map/ingestion/i360_metadata_attachment_encoder.py" "${tmpdir}/context/map/ingestion/i360_metadata_attachment_encoder.py"
cp "${I360_SDK_ZIP_PATH}" "${tmpdir}/context/sdk/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip"
find "${tmpdir}/context" -type d -name __pycache__ -prune -exec rm -rf {} +

archive_path="${tmpdir}/${IMAGE_NAME}-context.tgz"
tar -czf "${archive_path}" -C "${tmpdir}/context" .

ARCHIVE_PATH="${archive_path}" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${upload_helper}"

job_yaml="${tmpdir}/build-${IMAGE_NAME}.yaml"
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
GIT_SSH_ENV_BLOCK="" \
GIT_SSH_VOLUME_BLOCK="" \
GIT_SSH_VOLUME_MOUNT_BLOCK="" \
KANIKO_BUILD_ARGS_BLOCK="" \
render_kaniko_job_template \
    "${template_path}" \
    "${job_name}" \
    "${destination_image}" \
    "/workspace/map/k8s/Dockerfile.i360-media-sdk" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
"${root}/scripts/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"

registry_repo="${REGISTRY_REPO#*/}"
probe_output="$(
    PYTHONPATH="${root}:${root}/mcp/src${PYTHONPATH:+:${PYTHONPATH}}" python3 -m scripts.dev.gitlab_registry_v2_probe \
        --registry-host "${REGISTRY_REPO%%/*}" \
        --registry-repo "${registry_repo}/${IMAGE_NAME}" \
        --tag "${TAG}" \
        --secret-namespace "${K8S_NAMESPACE}" \
        --secret-name "${REGISTRY_SECRET_NAME}" \
        --layer-limit 0
)"
image_digest="$(awk '$1 == "MANIFEST_GET" && $3 ~ /^sha256:[0-9a-f]+$/ && length($3) == 71 { print $3; exit }' <<<"${probe_output}")"
if [[ -z "${image_digest}" ]]; then
    echo "Registry probe did not return a manifest digest for ${destination_image}." >&2
    echo "${probe_output}" >&2
    exit 1
fi

immutable_image="${REGISTRY_REPO}/${IMAGE_NAME}@${image_digest}"
echo "Built and pushed immutable I360 MediaSDK image: ${immutable_image}" >&2
echo "export MAP_I360_STITCH_IMAGE=${immutable_image}"
echo "export MAP_I360_STITCH_BUILD_JOB=${job_name}"
