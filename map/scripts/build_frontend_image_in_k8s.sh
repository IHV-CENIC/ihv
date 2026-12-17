#!/usr/bin/env bash
set -euo pipefail

# Set BUILD_CONTEXT_INPUT to use a prepared archive. Keep it unchanged until this command
# returns. The caller owns the archive. Do not also set BUILD_CONTEXT_OUTPUT.

# Build, push, and resolve the immutable MapLibre frontend image inside Kubernetes.
#
# The build context contains only the checked-in frontend sources, dependency lockfile, and
# Dockerfile. Kaniko builds the image and pushes it through the namespace's registry Secret.
# The script prints the resulting digest, rather than the mutable tag, for
# `python3 -m dev.tools.image_pins update`.
#
# Usage:
#   eval "$(TAG=20260716-frontend-image bash map/scripts/build_frontend_image_in_k8s.sh)"
#   python3 -m dev.tools.image_pins update "$MAP_FRONTEND_IMAGE" \
#     --from gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-frontend
#
# Optional environment:
#   K8S_NAMESPACE            Namespace for upload/build Jobs (default: ihv-cenic).
#   REGISTRY_REPO            Destination registry prefix.
#   IMAGE_NAME               Destination image name (default: ihv-map-frontend).
#   TAG                      Published image tag (default: yyyymmdd-hhmmss).
#   REGISTRY_SECRET_NAME     Docker config Secret for Kaniko, publishing, and registry probing.
#   S3_SECRET_NAME           Secret used by the build-context upload path.
#   S3_CONTEXT_BUCKET        Bucket for temporary build-context tarballs.
#   S3_CONTEXT_KEY_PREFIX    S3 key prefix for temporary build-context tarballs.
#   KANIKO_REGISTRY_MIRROR   Kaniko registry mirror override (default: mirror.gcr.io).
#   KANIKO_IMAGE_DOWNLOAD_RETRY  Base-image download retry count (default: 3).

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../k8s/jobs/manifest_rendering.sh
source "${root}/k8s/jobs/manifest_rendering.sh"
# shellcheck source=../../k8s/images/k8s_runtime_images.sh
source "${root}/k8s/images/k8s_runtime_images.sh"
# shellcheck source=../../k8s/images/k8s_image_build_common.sh
source "${root}/k8s/images/k8s_image_build_common.sh"

: "${IMAGE_NAME:=ihv-map-frontend}"

dockerfile_path="${root}/map/k8s/Dockerfile.frontend"
frontend_path="${root}/map/frontend"

[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${frontend_path}/package.json" ]] || { echo "Missing frontend package manifest" >&2; exit 2; }
[[ -f "${frontend_path}/package-lock.json" ]] || {
	echo "Missing frontend dependency lockfile: ${frontend_path}/package-lock.json" >&2
	exit 2
}
[[ -f "${frontend_path}/nginx.conf" ]] || { echo "Missing frontend Nginx config" >&2; exit 2; }

# Pack the context into $1 straight from the checkout. Keep the uploaded context small and
# deterministic. The local build output and node_modules are deliberately excluded: the
# Dockerfile installs from the checked-in lockfile and rebuilds.
write_frontend_context() {
    tar \
        --exclude='map/frontend/.DS_Store' \
        --exclude='map/frontend/dist' \
        --exclude='map/frontend/node_modules' \
        -czf "$1" \
        -C "${root}" \
        map/frontend map/k8s/Dockerfile.frontend ingestion/config/boundary_aliases.json \
        dev/install/install_npm.sh
}

k8s_image_build_prepare "${IMAGE_NAME}" write_frontend_context

# The Kaniko container peaked at 0.28 GiB in the builds before December 13.
k8s_image_build_publish "${root}" "map/k8s/Dockerfile.frontend" 8Gi

echo "Built and pushed immutable frontend image: ${immutable_image}" >&2
echo "export MAP_FRONTEND_IMAGE=${immutable_image}"
echo "export MAP_FRONTEND_IMAGE_TAG=${destination_image}"
echo "export MAP_FRONTEND_BUILD_JOB=${job_name}"
