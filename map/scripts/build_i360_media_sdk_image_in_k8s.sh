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
#   REGISTRY_SECRET_NAME    Docker config Secret for Kaniko auth.
#   S3_SECRET_NAME          Secret used by the build-context upload path.
#   S3_CONTEXT_BUCKET       Bucket for temporary build-context tarballs.
#   S3_CONTEXT_KEY_PREFIX   S3 key prefix for uploaded build-context tarballs.
#   BUILD_CONTEXT_OUTPUT    New path to export the context without upload or publication.
#   BUILD_CONTEXT_INPUT     Prepared archive to upload in place of a new context. The SDK zip
#                           checks still run. Do not also set BUILD_CONTEXT_OUTPUT.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

: "${I360_SDK_ZIP_PATH:=/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip}"
: "${IMAGE_NAME:=ihv-map-i360-media-sdk}"

dockerfile_path="${root}/map/k8s/Dockerfile.i360-media-sdk"

# shellcheck source=../../k8s/jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=../../k8s/images/k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=../../k8s/images/k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

k8s_image_require_cmd shasum
k8s_image_require_cmd unzip

[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -s "${I360_SDK_ZIP_PATH}" ]] || { echo "Missing non-empty SDK zip: ${I360_SDK_ZIP_PATH}" >&2; exit 2; }

unzip -t "${I360_SDK_ZIP_PATH}" >/dev/null

# Stage the Dockerfile, the Python adapter, and the SDK zip in $2/context, then pack them into $1.
write_i360_context() {
    local archive="$1" context="$2/context" source_path
    mkdir -p \
      "${context}/map/k8s" \
      "${context}/sdk"
    cp "${dockerfile_path}" "${context}/map/k8s/Dockerfile.i360-media-sdk"
    for source_path in \
      common/config/__init__.py \
      common/io/file_hashes.py \
      common/io/json_helpers.py \
      dev/install/install_exiftool.sh \
      map/postgres/__init__.py \
      ingestion/commands/__init__.py \
      ingestion/media/i360_media_sdk_adapter.py \
      ingestion/media/i360_metadata_attachment.py \
      ingestion/media/i360_metadata_attachment_contracts.py \
      ingestion/media/i360_metadata_attachment_decoder.py \
      ingestion/media/i360_metadata_attachment_encoder.py \
      ingestion/media/i360_stitch_validation.py; do
      k8s_image_stage_source_file "${root}" "${context}" "${source_path}"
    done
    cp "${I360_SDK_ZIP_PATH}" "${context}/sdk/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip"
    k8s_image_pack_context "${context}" "${archive}"
}

k8s_image_build_prepare "${IMAGE_NAME}" write_i360_context
k8s_image_build_publish "${root}" "map/k8s/Dockerfile.i360-media-sdk"

echo "Built and pushed immutable I360 MediaSDK image: ${immutable_image}" >&2
echo "export MAP_I360_STITCH_IMAGE=${immutable_image}"
echo "export MAP_I360_STITCH_BUILD_JOB=${job_name}"
