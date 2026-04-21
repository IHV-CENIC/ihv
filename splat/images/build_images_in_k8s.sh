#!/usr/bin/env bash
set -euo pipefail

# Build the `colmap-runner` image plus the split trainer base/final images inside Kubernetes with Kaniko.
#
# This is the preferred image-build path for the Nautilus workflow because it keeps Docker
# off the operator laptop and uses the same cluster-side registry access pattern that was
# validated during the successful `20260318-ptest5` COLMAP rerun and the subsequent trainer
# replay work.
#
# Required env vars:
#   K8S_NAMESPACE
#   REGISTRY_REPO              e.g. ghcr.io/joeording3 or registry.example.com/myteam
#   REGISTRY_SECRET_NAME       registry secret with .dockerconfigjson for Kaniko build auth and skopeo push/pull
#                              (GitLab registry auth exchanges these creds at /jwt/auth)
#                              (default: gitlab-registry-push)
# Optional env vars:
#   TAG                        image tag (default: yyyymmdd-hhmmss)
#   BUILD_COLMAP               set to 0 to skip building colmap-runner (default: 1)
#   BUILD_TRAIN                set to 0 to skip building the trainer base + final images (default: 1)
#   BUILD_CONTEXT_SOURCE       build context selector: auto (default), git, or s3
#                              auto prefers repo clone when clone auth is configured and only
#                              falls back to S3 when clone auth is unavailable
#   TRAIN_CONTEXT_SUBPATH       trainer build context subdir (default: splat/images/splat-trainer)
#   TRAIN_BASE_DOCKERFILE       trainer base Dockerfile under TRAIN_CONTEXT_SUBPATH (default: Dockerfile)
#   TRAIN_DOCKERFILE            thin trainer Dockerfile under TRAIN_CONTEXT_SUBPATH (default: Dockerfile.patch)
#   GIT_CLONE_URL              repo URL to clone inside the cluster (default: git@gitlab.nrp-nautilus.io:ihv-cenic1/ihv.git)
#   GIT_CLONE_REF              git ref (branch/tag/commit) to checkout (default: main)
#   GIT_CLONE_SECRET_NAME      secret with keys: username, password for HTTPS clone auth
#   GIT_CLONE_SSH_SECRET_NAME  secret with key: id_ed25519 for SSH clone auth
#   GIT_CLONE_SSH_PORT         SSH port for GitLab (default: 30622)
#   S3_SECRET_NAME             secret with keys: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_ENDPOINT_URL (default: s3-credentials)
#   S3_CONTEXT_BUCKET          when BUILD_CONTEXT_SOURCE resolves to s3, fetch build context
#                              tarball from this bucket instead of cloning the repo
#   S3_CONTEXT_KEY             when BUILD_CONTEXT_SOURCE resolves to s3, use this tarball
#                              key (e.g. buildctx/splat-ctx.tgz)
#   COLMAP_S3_CONTEXT_KEY      optional S3 override for the COLMAP tarball when using s3 mode
#   Trainer repo-clone builds use `splat/images/splat-trainer`; S3 trainer tarballs are
#   extracted at the archive root. Colmap keeps using `splat/`.
#   IMAGE_TAR_PVC_NAME         optional PVC name used to store `/workspace/image.tar` off the
#                              build context volume while preserving the same in-pod path for
#                              skopeo and relay recovery
#   KANIKO_REGISTRY_MIRROR     registry mirror for Docker Hub pulls (default: mirror.gcr.io)
#   KANIKO_IMAGE_DOWNLOAD_RETRY retry count for base image pulls (default: 3)
#   SKOPEO_IMAGE               image used for the registry push step (default: quay.io/skopeo/stable:v1.21.0)
#   KUBECTL_VALIDATE           set to false to skip kubectl OpenAPI validation on apply
#   NERFSTUDIO_GIT_REF         forwarded to trainer base image build
#   TORCH_CUDA_INDEX_URL       forwarded to trainer base image build
#   WAIT_FOR_COMPLETION        set to 0 to submit the trainer build and exit after the base image is ready (default: 1)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"
wait_job_helper="${root}/scripts/wait_job.sh"
if [[ ! -x "${wait_job_helper}" ]]; then
	wait_job_helper="${root}/../scripts/wait_job.sh"
fi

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

REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME:-gitlab-registry-push}"
BUILD_CONTEXT_SOURCE="${BUILD_CONTEXT_SOURCE:-auto}"
GIT_CLONE_URL="${GIT_CLONE_URL:-git@gitlab.nrp-nautilus.io:ihv-cenic1/ihv.git}"
GIT_CLONE_REF="${GIT_CLONE_REF:-main}"
GIT_CLONE_SECRET_NAME="${GIT_CLONE_SECRET_NAME:-}"
GIT_CLONE_SSH_SECRET_NAME="${GIT_CLONE_SSH_SECRET_NAME:-}"
GIT_CLONE_SSH_PORT="${GIT_CLONE_SSH_PORT:-30622}"
S3_SECRET_NAME="${S3_SECRET_NAME:-s3-credentials}"
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET:-}"
S3_CONTEXT_KEY="${S3_CONTEXT_KEY:-}"
COLMAP_S3_CONTEXT_KEY="${COLMAP_S3_CONTEXT_KEY:-}"
KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR:-mirror.gcr.io}"
KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY:-3}"
SKOPEO_IMAGE="${SKOPEO_IMAGE:-quay.io/skopeo/stable:v1.21.0}"
KUBECTL_VALIDATE="${KUBECTL_VALIDATE:-true}"
TAG="${TAG:-$(date +%Y%m%d-%H%M%S)}"
BUILD_COLMAP="${BUILD_COLMAP:-1}"
BUILD_TRAIN="${BUILD_TRAIN:-1}"
WAIT_FOR_COMPLETION="${WAIT_FOR_COMPLETION:-1}"
TRAIN_CONTEXT_SUBPATH="${TRAIN_CONTEXT_SUBPATH:-splat/images/splat-trainer}"
TRAIN_BASE_DOCKERFILE="${TRAIN_BASE_DOCKERFILE:-Dockerfile}"
TRAIN_DOCKERFILE="${TRAIN_DOCKERFILE:-Dockerfile.patch}"
IMAGE_TAR_PVC_NAME="${IMAGE_TAR_PVC_NAME:-}"

require_s3_build_context() {
	if [[ -z "${S3_CONTEXT_BUCKET}" || -z "${S3_CONTEXT_KEY}" ]]; then
		echo "If using S3 build context, set both S3_CONTEXT_BUCKET and S3_CONTEXT_KEY" >&2
		exit 2
	fi
}

resolve_build_context_source() {
	case "${BUILD_CONTEXT_SOURCE}" in
	auto)
		if [[ -n "${GIT_CLONE_SSH_SECRET_NAME}" || -n "${GIT_CLONE_SECRET_NAME}" ]]; then
			printf 'git\n'
			return 0
		fi
		if [[ -n "${S3_CONTEXT_BUCKET}" || -n "${S3_CONTEXT_KEY}" ]]; then
			require_s3_build_context
			printf 's3\n'
			return 0
		fi
		echo "No build context source available. Set GIT_CLONE_SSH_SECRET_NAME or GIT_CLONE_SECRET_NAME for repo-clone builds, or set BUILD_CONTEXT_SOURCE=s3 with S3_CONTEXT_BUCKET and S3_CONTEXT_KEY." >&2
		exit 2
		;;
	git)
		if [[ -z "${GIT_CLONE_URL}" ]]; then
			echo "BUILD_CONTEXT_SOURCE=git requires GIT_CLONE_URL" >&2
			exit 2
		fi
		if [[ -z "${GIT_CLONE_SSH_SECRET_NAME}" && -z "${GIT_CLONE_SECRET_NAME}" ]]; then
			echo "BUILD_CONTEXT_SOURCE=git requires GIT_CLONE_SSH_SECRET_NAME or GIT_CLONE_SECRET_NAME for this repo" >&2
			exit 2
		fi
		printf 'git\n'
		;;
	s3)
		require_s3_build_context
		printf 's3\n'
		;;
	*)
		echo "Unsupported BUILD_CONTEXT_SOURCE: ${BUILD_CONTEXT_SOURCE} (expected auto, git, or s3)" >&2
		exit 2
		;;
	esac
}

build_context_source="$(resolve_build_context_source)"
active_s3_context_bucket=""
active_train_s3_context_key=""
active_colmap_s3_context_key=""

case "${build_context_source}" in
	git)
		echo "Using git clone build context: ${GIT_CLONE_URL}" >&2
		;;
	s3)
		# Disable repo clone when the S3 fallback path is selected.
		GIT_CLONE_URL=""
		GIT_CLONE_REF=""
		# S3 trainer tarballs are scoped to the trainer files themselves, so the archive root
		# becomes the build context when Kaniko extracts it.
		TRAIN_CONTEXT_SUBPATH=""
		active_s3_context_bucket="${S3_CONTEXT_BUCKET}"
		active_train_s3_context_key="${S3_CONTEXT_KEY}"
		active_colmap_s3_context_key="${COLMAP_S3_CONTEXT_KEY:-${S3_CONTEXT_KEY}}"
		echo "Using S3 build context fallback: s3://${S3_CONTEXT_BUCKET}/${S3_CONTEXT_KEY}" >&2
		;;
esac

if [[ -n "${IMAGE_TAR_PVC_NAME}" ]]; then
	echo "Using PVC-backed image tar staging: ${IMAGE_TAR_PVC_NAME}" >&2
fi


git_ssh_env_block=""
git_ssh_volume_block=""
git_ssh_volume_mount_block=""
if [[ -n "${GIT_CLONE_SSH_SECRET_NAME}" ]]; then
	git_ssh_env_block=$'            - name: GIT_SSH_COMMAND\n              value: "ssh -p '"${GIT_CLONE_SSH_PORT}"$' -i /git-ssh/id_ed25519 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"\n'
	git_ssh_volume_block=$'        - name: git-ssh-key\n          secret:\n            secretName: '"${GIT_CLONE_SSH_SECRET_NAME}"$'\n            defaultMode: 0400\n            items:\n              - key: id_ed25519\n                path: id_ed25519\n'
	git_ssh_volume_mount_block=$'            - name: git-ssh-key\n              mountPath: /git-ssh\n'
fi

git_auth_env_block=""
if [[ -n "${GIT_CLONE_SECRET_NAME}" ]]; then
	git_auth_env_block=$'            - name: GIT_USERNAME\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: username\n                  optional: true\n            - name: GIT_PASSWORD\n              valueFrom:\n                secretKeyRef:\n                  name: '"${GIT_CLONE_SECRET_NAME}"$'\n                  key: password\n                  optional: true\n'
	if [[ "${GIT_CLONE_URL}" == git@*:* ]]; then
		gitlab_host="${GIT_CLONE_URL#git@}"
		gitlab_host="${gitlab_host%%:*}"
		gitlab_path="${GIT_CLONE_URL#*:}"
		GIT_CLONE_URL="https://${gitlab_host}/${gitlab_path}"
	fi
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
train_base_image="${REGISTRY_REPO}/splat-trainer-base:${TAG}"
train_image="${REGISTRY_REPO}/splat-trainer:${TAG}"

colmap_job="$(sanitize_k8s_name "build-colmap-${run_id}")"
train_base_job="$(sanitize_k8s_name "build-train-base-${run_id}")"
train_job="$(sanitize_k8s_name "build-train-${run_id}")"

train_base_build_args_block=""
if [[ -n "${NERFSTUDIO_GIT_REF:-}" ]]; then
	train_base_build_args_block+=$'            - --build-arg=NERFSTUDIO_GIT_REF='"${NERFSTUDIO_GIT_REF}"$'\n'
fi
if [[ -n "${TORCH_CUDA_INDEX_URL:-}" ]]; then
	train_base_build_args_block+=$'            - --build-arg=TORCH_CUDA_INDEX_URL='"${TORCH_CUDA_INDEX_URL}"$'\n'
fi

train_build_args_block=$'            - --build-arg=BASE_TRAIN_IMAGE='"${train_base_image}"$'\n'

# render writes a Kaniko Job manifest with the selected build context and destination image.
# The job template stays generic; this helper injects the repo/S3 source, registry target, and
# optional build args so the checked-in YAML does not need per-run edits.
# Args:
#   $1: template file path
#   $2: job name
#   $3: destination image (including tag)
#   $4: dockerfile path (relative to build context)
#   $5: build context subpath inside the extracted archive or cloned repo
#   $6: kaniko build args block
render() {
	local src="$1"
	local job_name="$2"
	local destination_image="$3"
	local dockerfile="$4"
	local context_subpath="$5"
	local build_args_block="$6"
	local s3_context_key="$7"
	local context_path="/workspace"
	local image_tar_path="/image-tar/${job_name}/image.tar"
	local image_tar_volume_block=$'        - name: image-tar\n          emptyDir: {}'
	if [[ -n "${IMAGE_TAR_PVC_NAME}" ]]; then
		image_tar_volume_block=$'        - name: image-tar\n          persistentVolumeClaim:\n            claimName: '"${IMAGE_TAR_PVC_NAME}"
	fi
	if [[ -n "${context_subpath}" ]]; then
		context_path="/workspace/${context_subpath}"
	fi
	# Use Python for templating because macOS/BSD sed can't safely replace
	# multi-line blocks (e.g. build args) in-place.
	KANIKO_CONTEXT="${context_path}" \
	IMAGE_TAR_PATH="${image_tar_path}" \
	IMAGE_TAR_VOLUME_BLOCK="${image_tar_volume_block}" \
	CONTEXT_SUBPATH="${context_subpath}" \
		REGISTRY_SECRET_NAME="${REGISTRY_SECRET_NAME}" \
		GIT_CLONE_URL="${GIT_CLONE_URL}" \
		GIT_CLONE_REF="${GIT_CLONE_REF}" \
		GIT_AUTH_ENV_BLOCK="${git_auth_env_block}" \
		S3_SECRET_NAME="${S3_SECRET_NAME}" \
		S3_CONTEXT_BUCKET="${active_s3_context_bucket}" \
		S3_CONTEXT_KEY="${s3_context_key}" \
		KANIKO_REGISTRY_MIRROR="${KANIKO_REGISTRY_MIRROR}" \
		KANIKO_IMAGE_DOWNLOAD_RETRY="${KANIKO_IMAGE_DOWNLOAD_RETRY}" \
		SKOPEO_IMAGE="${SKOPEO_IMAGE}" \
		GIT_SSH_ENV_BLOCK="${git_ssh_env_block}" \
		GIT_SSH_VOLUME_BLOCK="${git_ssh_volume_block}" \
		GIT_SSH_VOLUME_MOUNT_BLOCK="${git_ssh_volume_mount_block}" \
		KANIKO_BUILD_ARGS_BLOCK="${build_args_block}" \
		python3 - "${src}" "${job_name}" "${destination_image}" "${dockerfile}" <<'PY'
import os
import sys

path, job_name, destination_image, dockerfile = sys.argv[1:]
text = open(path, "r", encoding="utf-8").read()

repls = {
    "__JOB_NAME__": job_name,
    "__DESTINATION_IMAGE__": destination_image,
	"__CONTEXT__": os.environ.get("KANIKO_CONTEXT", ""),
    "__REGISTRY_SECRET_NAME__": os.environ.get("REGISTRY_SECRET_NAME", ""),
    "__GIT_CLONE_URL__": os.environ.get("GIT_CLONE_URL", ""),
    "__GIT_CLONE_REF__": os.environ.get("GIT_CLONE_REF", ""),
    "__S3_SECRET_NAME__": os.environ.get("S3_SECRET_NAME", ""),
    "__S3_CONTEXT_BUCKET__": os.environ.get("S3_CONTEXT_BUCKET", ""),
    "__S3_CONTEXT_KEY__": os.environ.get("S3_CONTEXT_KEY", ""),
	"__KANIKO_REGISTRY_MIRROR__": os.environ.get("KANIKO_REGISTRY_MIRROR", ""),
	"__KANIKO_IMAGE_DOWNLOAD_RETRY__": os.environ.get("KANIKO_IMAGE_DOWNLOAD_RETRY", ""),
	"__SKOPEO_IMAGE__": os.environ.get("SKOPEO_IMAGE", ""),
    "__DOCKERFILE__": dockerfile,
	"__IMAGE_TAR_PATH__": os.environ.get("IMAGE_TAR_PATH", ""),
}

for key, value in repls.items():
	text = text.replace(key, value)
git_ssh_block = os.environ.get("GIT_SSH_ENV_BLOCK", "")
git_ssh_volume_block = os.environ.get("GIT_SSH_VOLUME_BLOCK", "")
git_ssh_volume_mount_block = os.environ.get("GIT_SSH_VOLUME_MOUNT_BLOCK", "")
git_auth_block = os.environ.get("GIT_AUTH_ENV_BLOCK", "")
kaniko_block = os.environ.get("KANIKO_BUILD_ARGS_BLOCK", "")
image_tar_volume_block = os.environ.get("IMAGE_TAR_VOLUME_BLOCK", "")

# Replace full lines (including indentation) so inserted YAML doesn't accidentally become
# a continuation of the previous scalar (a common failure mode when injecting multi-line
# blocks into list contexts).
text = text.replace("            # __GIT_SSH_ENV_BLOCK__", git_ssh_block.rstrip("\n"))
text = text.replace("            # __GIT_AUTH_ENV_BLOCK__", git_auth_block.rstrip("\n"))
text = text.replace("            # __KANIKO_BUILD_ARGS_BLOCK__", kaniko_block.rstrip("\n"))
text = text.replace("        # __IMAGE_TAR_VOLUME_BLOCK__", image_tar_volume_block.rstrip("\n"))
text = text.replace("        # __GIT_SSH_VOLUME_BLOCK__", git_ssh_volume_block.rstrip("\n"))
text = text.replace("            # __GIT_SSH_VOLUME_MOUNT_BLOCK__", git_ssh_volume_mount_block.rstrip("\n"))

sys.stdout.write(text)
PY
}

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render "${root}/k8s/jobs/build-colmap-image.job.yaml" "$colmap_job" "$colmap_image" "Dockerfile" "colmap-buildctx" "" "${active_colmap_s3_context_key}" >"${tmpdir}/build-colmap.yaml"
render "${root}/k8s/jobs/build-train-image.job.yaml" "$train_base_job" "$train_base_image" "${TRAIN_BASE_DOCKERFILE}" "${TRAIN_CONTEXT_SUBPATH}" "${train_base_build_args_block}" "${active_train_s3_context_key}" >"${tmpdir}/build-train-base.yaml"
render "${root}/k8s/jobs/build-train-image.job.yaml" "$train_job" "$train_image" "${TRAIN_DOCKERFILE}" "${TRAIN_CONTEXT_SUBPATH}" "${train_build_args_block}" "${active_train_s3_context_key}" >"${tmpdir}/build-train.yaml"

kubectl_apply_validate_args=()
if [[ "${KUBECTL_VALIDATE}" == "false" ]]; then
	kubectl_apply_validate_args+=(--validate=false)
fi

if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
	if [[ ! -x "${wait_job_helper}" ]]; then
		echo "Missing wait helper: ${wait_job_helper}" >&2
		exit 2
	fi
fi

if [[ "${BUILD_COLMAP}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-colmap.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		"${wait_job_helper}" "${colmap_job}" "${K8S_NAMESPACE}"
	fi
else
	colmap_image=""
fi

if [[ "${BUILD_TRAIN}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-train-base.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		"${wait_job_helper}" "${train_base_job}" "${K8S_NAMESPACE}"
	fi
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-train.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		"${wait_job_helper}" "${train_job}" "${K8S_NAMESPACE}"
	fi
else
	train_base_image=""
	train_image=""
fi

if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
	echo "Built & pushed:" >&2
else
	echo "Submitted build jobs (running in-cluster):" >&2
fi
[[ -n "${colmap_image}" ]] && echo "  ${colmap_image}" >&2
[[ -n "${train_base_image}" ]] && echo "  ${train_base_image}" >&2
[[ -n "${train_image}" ]] && echo "  ${train_image}" >&2

if [[ "${WAIT_FOR_COMPLETION}" != "1" ]]; then
	[[ -n "${colmap_image}" ]] && echo "Track colmap build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${colmap_job} --all-containers --tail=200" >&2
	[[ -n "${train_base_image}" ]] && echo "Track train base build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${train_base_job} --all-containers --tail=200" >&2
	[[ -n "${train_image}" ]] && echo "Track train build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${train_job} --all-containers --tail=200" >&2
	[[ -n "${colmap_image}" ]] && echo "Check colmap status: ./splat/scripts/check_job.sh ${colmap_job} ${K8S_NAMESPACE}" >&2
	[[ -n "${train_base_image}" ]] && echo "Check train base status: ./splat/scripts/check_job.sh ${train_base_job} ${K8S_NAMESPACE}" >&2
	[[ -n "${train_image}" ]] && echo "Check train status: ./splat/scripts/check_job.sh ${train_job} ${K8S_NAMESPACE}" >&2
fi

# Print exports to make chaining easy.
[[ -n "${colmap_image}" ]] && echo "export COLMAP_IMAGE=${colmap_image}"
[[ -n "${train_base_image}" ]] && echo "export TRAIN_BASE_IMAGE=${train_base_image}"
[[ -n "${train_image}" ]] && echo "export TRAIN_IMAGE=${train_image}"

exit 0
