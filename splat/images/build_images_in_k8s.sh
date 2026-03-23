#!/usr/bin/env bash
set -euo pipefail

# Build the `colmap-runner` and `splat-trainer` images inside Kubernetes with Kaniko.
#
# This is the preferred image-build path for the Nautilus workflow because it keeps Docker
# off the operator laptop and uses the same cluster-side registry access pattern that was
# validated during the successful `20260318-ptest5` COLMAP rerun and the subsequent trainer
# replay work.
#
# Required env vars:
#   K8S_NAMESPACE
#   REGISTRY_REPO              e.g. ghcr.io/joeording3 or registry.example.com/myteam
#   REGISTRY_SECRET_NAME       secret containing .dockerconfigjson (default: regcred)
# Optional env vars:
#   TAG                        image tag (default: yyyymmdd-hhmmss)
#   BUILD_COLMAP               set to 0 to skip building colmap-runner (default: 1)
#   BUILD_TRAIN                set to 0 to skip building splat-trainer (default: 1)
#   TRAIN_DOCKERFILE            path to trainer Dockerfile under the build context (default: images/splat-trainer/Dockerfile)
#   BASE_TRAIN_IMAGE            if set, forwarded as a build-arg (useful for Dockerfile.patch)
#   GIT_CLONE_URL              repo URL to clone inside the cluster (default: https://github.com/joeording3/ihv.git)
#   GIT_CLONE_REF              git ref (branch/tag/commit) to checkout (default: main)
#   GIT_CLONE_SECRET_NAME      optional secret with keys: username, token (for private repos)
#   S3_SECRET_NAME             secret with keys: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_ENDPOINT_URL (default: s3-credentials)
#   S3_CONTEXT_BUCKET          if set, fetch build context tarball from S3 instead of git
#   S3_CONTEXT_KEY             S3 key for the tarball (e.g. buildctx/splat-ctx.tgz)
#   CONTEXT_SUBPATH            repo subdir used as build context (default: splat)
#   NERFSTUDIO_GIT_REF         forwarded to trainer image build
#   TORCH_CUDA_INDEX_URL       forwarded to trainer image build
#   WAIT_FOR_COMPLETION        set to 0 to submit builds and exit (default: 1)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		echo "Missing required env var: ${name}" >&2
		exit 2
	fi
}

require K8S_NAMESPACE
require REGISTRY_REPO

REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME:-regcred}"
GIT_CLONE_URL="${GIT_CLONE_URL:-https://github.com/joeording3/ihv.git}"
GIT_CLONE_REF="${GIT_CLONE_REF:-main}"
GIT_CLONE_SECRET_NAME="${GIT_CLONE_SECRET_NAME:-}"
S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET:-}"
S3_CONTEXT_KEY="${S3_CONTEXT_KEY:-}"
CONTEXT_SUBPATH="${CONTEXT_SUBPATH:-splat}"
TAG="${TAG:-$(date +%Y%m%d-%H%M%S)}"
BUILD_COLMAP="${BUILD_COLMAP:-1}"
BUILD_TRAIN="${BUILD_TRAIN:-1}"
WAIT_FOR_COMPLETION="${WAIT_FOR_COMPLETION:-1}"
TRAIN_DOCKERFILE="${TRAIN_DOCKERFILE:-images/splat-trainer/Dockerfile}"

if [[ -n "${S3_CONTEXT_BUCKET}" || -n "${S3_CONTEXT_KEY}" ]]; then
	if [[ -z "${S3_CONTEXT_BUCKET}" || -z "${S3_CONTEXT_KEY}" ]]; then
		echo "If using S3 build context, set both S3_CONTEXT_BUCKET and S3_CONTEXT_KEY" >&2
		exit 2
	fi
	# Disable git clone when S3 build context is provided.
	GIT_CLONE_URL=""
	GIT_CLONE_REF=""
fi

git_auth_env_block=""
if [[ -n "${GIT_CLONE_SECRET_NAME}" ]]; then
	git_auth_env_block=$'            - name: GIT_USERNAME\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: username\n                  optional: true\n            - name: GIT_TOKEN\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: token\n                  optional: true\n'
fi

# sanitize_k8s_name converts an arbitrary string into a K8s-friendly name.
# Args:
#   $1: raw string
sanitize_k8s_name() {
	# K8s name: lowercase alnum + '-' and must start/end with alnum.
	local raw="$1"
	raw="${raw,,}"
	raw="${raw//[^a-z0-9-]/-}"
	raw="${raw#-}"
	raw="${raw%-}"
	echo "$raw"
}

# sanitize_tag converts an arbitrary string into a Docker tag-safe string.
# Args:
#   $1: raw tag
sanitize_tag() {
	# Docker tags must match [A-Za-z0-9_][A-Za-z0-9_.-]{0,127}
	local raw="$1"
	raw="${raw//\//-}"
	raw="${raw//:/-}"
	raw="${raw//@/-}"
	raw="${raw// /-}"
	echo "$raw" | tr -cd 'A-Za-z0-9_.-'
}

TAG="$(sanitize_tag "$TAG")"
run_id="$(date +%Y%m%d-%H%M%S)"

colmap_image="${REGISTRY_REPO}/colmap-runner:${TAG}"
train_image="${REGISTRY_REPO}/splat-trainer:${TAG}"

colmap_job="$(sanitize_k8s_name "build-colmap-${run_id}")"
train_job="$(sanitize_k8s_name "build-train-${run_id}")"

build_args_block=""
if [[ -n "${NERFSTUDIO_GIT_REF:-}" ]]; then
	build_args_block+=$'            - --build-arg=NERFSTUDIO_GIT_REF='"${NERFSTUDIO_GIT_REF}"$'\n'
fi
if [[ -n "${TORCH_CUDA_INDEX_URL:-}" ]]; then
	build_args_block+=$'            - --build-arg=TORCH_CUDA_INDEX_URL='"${TORCH_CUDA_INDEX_URL}"$'\n'
fi
if [[ -n "${BASE_TRAIN_IMAGE:-}" ]]; then
	build_args_block+=$'            - --build-arg=BASE_TRAIN_IMAGE='"${BASE_TRAIN_IMAGE}"$'\n'
fi

# render writes a Kaniko Job manifest with the selected build context and destination image.
# The job template stays generic; this helper injects the repo/S3 source, registry target, and
# optional build args so the checked-in YAML does not need per-run edits.
# Args:
#   $1: template file path
#   $2: job name
#   $3: destination image (including tag)
#   $4: dockerfile path (relative to build context)
render() {
	local src="$1"
	# Use Python for templating because macOS/BSD sed can't safely replace
	# multi-line blocks (e.g. build args) in-place.
	CONTEXT_SUBPATH="${CONTEXT_SUBPATH}" \
		REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
		GIT_CLONE_URL="${GIT_CLONE_URL}" \
		GIT_CLONE_REF="${GIT_CLONE_REF}" \
		S3_SECRET_NAME="${S3_SECRET_NAME}" \
		S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET}" \
		S3_CONTEXT_KEY="${S3_CONTEXT_KEY}" \
		GIT_AUTH_ENV_BLOCK="${git_auth_env_block}" \
		KANIKO_BUILD_ARGS_BLOCK="${build_args_block}" \
		python3 - "${src}" "${2}" "${3}" "${4}" <<'PY'
import os
import sys

path, job_name, destination_image, dockerfile = sys.argv[1:]
text = open(path, "r", encoding="utf-8").read()

repls = {
    "__JOB_NAME__": job_name,
    "__DESTINATION_IMAGE__": destination_image,
    "__CONTEXT_SUBPATH__": os.environ.get("CONTEXT_SUBPATH", ""),
    "__REGISTRY_SECRET_NAME__": os.environ.get("REGISTRY_SECRET_NAME", ""),
    "__GIT_CLONE_URL__": os.environ.get("GIT_CLONE_URL", ""),
    "__GIT_CLONE_REF__": os.environ.get("GIT_CLONE_REF", ""),
    "__S3_SECRET_NAME__": os.environ.get("S3_SECRET_NAME", ""),
    "__S3_CONTEXT_BUCKET__": os.environ.get("S3_CONTEXT_BUCKET", ""),
    "__S3_CONTEXT_KEY__": os.environ.get("S3_CONTEXT_KEY", ""),
    "__DOCKERFILE__": dockerfile,
}

for key, value in repls.items():
    text = text.replace(key, value)

git_block = os.environ.get("GIT_AUTH_ENV_BLOCK", "")
kaniko_block = os.environ.get("KANIKO_BUILD_ARGS_BLOCK", "")

# Replace full lines (including indentation) so inserted YAML doesn't accidentally become
# a continuation of the previous scalar (a common failure mode when injecting multi-line
# blocks into list contexts).
text = text.replace("            # __GIT_AUTH_ENV_BLOCK__", git_block.rstrip("\n"))
text = text.replace("            # __KANIKO_BUILD_ARGS_BLOCK__", kaniko_block.rstrip("\n"))

sys.stdout.write(text)
PY
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render "${root}/k8s/jobs/build-colmap-image.job.yaml" "$colmap_job" "$colmap_image" "images/colmap-runner/Dockerfile" >"${tmpdir}/build-colmap.yaml"
render "${root}/k8s/jobs/build-train-image.job.yaml" "$train_job" "$train_image" "${TRAIN_DOCKERFILE}" >"${tmpdir}/build-train.yaml"

if [[ "${BUILD_COLMAP}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/build-colmap.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		"${here}/wait_job.sh" "${colmap_job}" "${K8S_NAMESPACE}"
	fi
else
	colmap_image=""
fi

if [[ "${BUILD_TRAIN}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply -f "${tmpdir}/build-train.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		"${here}/wait_job.sh" "${train_job}" "${K8S_NAMESPACE}"
	fi
else
	train_image=""
fi

if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
	echo "Built & pushed:" >&2
else
	echo "Submitted build jobs (running in-cluster):" >&2
fi
[[ -n "${colmap_image}" ]] && echo "  ${colmap_image}" >&2
[[ -n "${train_image}" ]] && echo "  ${train_image}" >&2

if [[ "${WAIT_FOR_COMPLETION}" != "1" ]]; then
	[[ -n "${colmap_image}" ]] && echo "Track colmap build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${colmap_job} --all-containers --tail=200" >&2
	[[ -n "${train_image}" ]] && echo "Track train build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${train_job} --all-containers --tail=200" >&2
	[[ -n "${colmap_image}" ]] && echo "Check colmap status: ./splat/scripts/check_job.sh ${colmap_job} ${K8S_NAMESPACE}" >&2
	[[ -n "${train_image}" ]] && echo "Check train status: ./splat/scripts/check_job.sh ${train_job} ${K8S_NAMESPACE}" >&2
fi

# Print exports to make chaining easy.
[[ -n "${colmap_image}" ]] && echo "export COLMAP_IMAGE=${colmap_image}"
[[ -n "${train_image}" ]] && echo "export TRAIN_IMAGE=${train_image}"

exit 0
