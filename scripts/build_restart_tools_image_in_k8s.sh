#!/usr/bin/env bash
set -euo pipefail

# Build the restart-tools image inside Kubernetes using the checked-in Kaniko+skopeo template.
#
# Usage:
#   TAG=20260603-k8s1 bash scripts/build_restart_tools_image_in_k8s.sh
#
# Optional environment:
#   K8S_NAMESPACE            Namespace for the build/upload Jobs (default: ihv-cenic)
#   REGISTRY_REPO            Registry repo prefix (default: gitlab-registry.../ihv)
#   IMAGE_NAME               Image name (default: ihv-k8s-restart-tools)
#   TAG                      Published image tag (default: yyyymmdd-hhmmss)
#   REGISTRY_SECRET_NAME     Registry Secret for Kaniko + skopeo auth
#   S3_SECRET_NAME           Secret used by the in-cluster build-context upload Job
#   S3_CONTEXT_BUCKET        Bucket for the temporary build-context tarball
#   S3_CONTEXT_KEY_PREFIX    S3 key prefix for the uploaded build-context tarball
#   KANIKO_REGISTRY_MIRROR   Kaniko registry mirror override
#   KANIKO_IMAGE_DOWNLOAD_RETRY Base-image pull retry count
#   SKOPEO_IMAGE             skopeo image used by the push container

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${REGISTRY_REPO:=gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv}"
: "${IMAGE_NAME:=ihv-k8s-restart-tools}"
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

dockerfile_path="${root}/k8s/Dockerfile.restart-tools"
template_path="${root}/splat/k8s/jobs/build-train-image.job.yaml"
common_manifest_jobs_sh="${root}/splat/scripts/common_manifest_jobs.sh"

if [[ ! -f "${common_manifest_jobs_sh}" ]]; then
	echo "Missing manifest helper: ${common_manifest_jobs_sh}" >&2
	exit 2
fi

# shellcheck source=../splat/scripts/common_manifest_jobs.sh
source "${common_manifest_jobs_sh}"

require_cmd() {
	local name="$1"
	if ! command -v "${name}" >/dev/null 2>&1; then
		echo "Missing required command: ${name}" >&2
		exit 2
	fi
}

sanitize_k8s_name() {
	local raw="$1"
	raw="${raw,,}"
	raw="${raw//[^a-z0-9-]/-}"
	raw="${raw#-}"
	raw="${raw%-}"
	printf '%s\n' "${raw}"
}

sanitize_tag() {
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	printf '%s\n' "${raw}" | tr -cd 'A-Za-z0-9_.-'
}

require_cmd kubectl
require_cmd python3
[[ -f "${dockerfile_path}" ]] || { echo "Missing Dockerfile: ${dockerfile_path}" >&2; exit 2; }
[[ -f "${template_path}" ]] || { echo "Missing job template: ${template_path}" >&2; exit 2; }
[[ -f "${UPLOAD_BUILDCTX_HELPER}" ]] || { echo "Missing upload helper: ${UPLOAD_BUILDCTX_HELPER}" >&2; exit 2; }
[[ -x "${WAIT_JOB_HELPER}" ]] || { echo "Missing wait helper: ${WAIT_JOB_HELPER}" >&2; exit 2; }

TAG="$(sanitize_tag "${TAG}")"
if [[ -z "${TAG}" ]]; then
	echo "Resolved empty tag after sanitization." >&2
	exit 2
fi

destination_image="${REGISTRY_REPO}/${IMAGE_NAME}:${TAG}"
job_name="$(sanitize_k8s_name "build-${IMAGE_NAME}-${TAG}-$(date +%H%M%S)")"
s3_context_key="${S3_CONTEXT_KEY_PREFIX%/}/${IMAGE_NAME}-${TAG}.tgz"

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

mkdir -p "${tmpdir}/context"
cp "${dockerfile_path}" "${tmpdir}/context/Dockerfile.restart-tools"
tar -czf "${tmpdir}/restart-tools-context.tgz" -C "${tmpdir}/context" .

ARCHIVE_PATH="${tmpdir}/restart-tools-context.tgz" \
K8S_NAMESPACE="${K8S_NAMESPACE}" \
S3_SECRET_NAME="${S3_SECRET_NAME}" \
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
S3_CONTEXT_KEY="${s3_context_key}" \
bash "${UPLOAD_BUILDCTX_HELPER}"

job_yaml="${tmpdir}/build-restart-tools.yaml"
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
render_kaniko_job_template "${template_path}" "${job_name}" "${destination_image}" "/workspace/Dockerfile.restart-tools" >"${job_yaml}"

kubectl -n "${K8S_NAMESPACE}" apply -f "${job_yaml}"
"${WAIT_JOB_HELPER}" "${job_name}" "${K8S_NAMESPACE}"

echo "Built & pushed in-cluster: ${destination_image}" >&2
echo "export RESTART_TOOLS_IMAGE=${destination_image}"
echo "export RESTART_TOOLS_BUILD_JOB=${job_name}"