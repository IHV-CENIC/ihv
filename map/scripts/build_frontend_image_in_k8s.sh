#!/usr/bin/env bash
set -euo pipefail

# Build, push, and resolve the immutable MapLibre frontend image inside Kubernetes.
#
# The build context contains only the checked-in frontend sources, dependency lockfile, and
# Dockerfile. Kaniko builds an image tarball and the skopeo sidecar pushes it through the
# namespace's registry Secret. The resulting digest, rather than the mutable tag, is printed
# for map/scripts/deploy_map_stack.sh.
#
# Usage:
#   eval "$(TAG=20260716-frontend-image bash map/scripts/build_frontend_image_in_k8s.sh)"
#   MAP_FRONTEND_IMAGE="$MAP_FRONTEND_IMAGE" bash map/scripts/deploy_map_stack.sh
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
#   IMAGE_ARCHIVE_PUBLISHER_IMAGE  Immutable repo-owned image used by the push step.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/../.." && pwd)"

# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=../../scripts/k8s_runtime_images.sh
source "${root}/scripts/k8s_runtime_images.sh"
# shellcheck source=../../scripts/k8s_image_build_common.sh
source "${root}/scripts/k8s_image_build_common.sh"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-map-frontend}"
: "${TAG:=$(date +%Y%m%d-%H%M%S)}"
: "${REGISTRY_SECRET_NAME:=gitlab-registry-push}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${S3_CONTEXT_BUCKET:=ihv-cenic}"
: "${S3_CONTEXT_KEY_PREFIX:=buildctx}"
: "${KANIKO_REGISTRY_MIRROR:=mirror.gcr.io}"
: "${KANIKO_IMAGE_DOWNLOAD_RETRY:=3}"
: "${IMAGE_ARCHIVE_PUBLISHER_IMAGE:=$(image_archive_publisher_default_image)}"

dockerfile_path="${root}/map/k8s/Dockerfile.frontend"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
frontend_path="${root}/map/frontend"

k8s_image_require_cmd kubectl
k8s_image_require_cmd python3
k8s_image_require_cmd tar
[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${frontend_path}/package.json" ]] || { echo "Missing frontend package manifest" >&2; exit 2; }
[[ -f "${frontend_path}/package-lock.json" ]] || {
	echo "Missing frontend dependency lockfile: ${frontend_path}/package-lock.json" >&2
	exit 2
}
[[ -f "${frontend_path}/nginx.conf" ]] || { echo "Missing frontend Nginx config" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing build template: ${template_path}" >&2; exit 2; }
[[ -f "${root}/splat/scripts/upload_buildctx_from_archive.sh" ]] || {
	echo "Missing upload helper: ${root}/splat/scripts/upload_buildctx_from_archive.sh" >&2
	exit 2
}
[[ -x "${root}/scripts/wait_job.sh" ]] || {
	echo "Missing wait helper: ${root}/scripts/wait_job.sh" >&2
	exit 2
}

TAG="$(k8s_image_sanitize_tag "${TAG}")"
[[ -n "${TAG}" ]] || { echo "Resolved empty tag after sanitization." >&2; exit 2; }

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(k8s_image_sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

# Keep the uploaded context small and deterministic. The local build output and node_modules
# are deliberately excluded: the Dockerfile installs from the checked-in lockfile and rebuilds.
tar \
	--exclude='map/frontend/.DS_Store' \
	--exclude='map/frontend/dist' \
	--exclude='map/frontend/node_modules' \
	-czf "${tmpdir}/map-frontend-context.tgz" \
	-C "${root}" \
	map/frontend map/k8s/Dockerfile.frontend

ARCHIVE_PATH="${tmpdir}/map-frontend-context.tgz" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${root}/splat/scripts/upload_buildctx_from_archive.sh"

job_yaml="${tmpdir}/build-map-frontend.yaml"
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
	"/workspace/map/k8s/Dockerfile.frontend" >"${job_yaml}"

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
echo "Built and pushed immutable frontend image: ${immutable_image}" >&2
echo "export MAP_FRONTEND_IMAGE=${immutable_image}"
echo "export MAP_FRONTEND_IMAGE_TAG=${destination_image}"
echo "export MAP_FRONTEND_BUILD_JOB=${job_name}"
