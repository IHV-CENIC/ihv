#!/usr/bin/env bash
set -euo pipefail

# Purpose: Configure and sequence COLMAP plus trainer image builds inside Kubernetes with Kaniko.
#   crane builds the guarded runtime from Dockerfile.runtime, which only copies code.
# Usage: Set K8S_NAMESPACE and REGISTRY_REPO, configure one build-context credential, then run
#   ./splat/images/build_images_in_k8s.sh.
# Environment: Build selection, Git/S3 context, registry, Kaniko, and wait
#   settings are documented below.
# Inputs/outputs: Reads checked-in Job templates and prints reusable image export statements.
# Side effects: Applies up to three Kubernetes build Jobs and optionally waits for completion.
# Exit behavior: Exits 2 for missing/invalid configuration or helpers and propagates render,
#   kubectl apply, and Job-wait failures.
# Notes: This is the preferred Nautilus path because Docker stays off the operator laptop and
#   the build uses the cluster-side registry access pattern validated by prior COLMAP/trainer runs.
#
# Required env vars or explicit profile values:
#   K8S_NAMESPACE
#   REGISTRY_REPO              e.g. registry.example.com/myteam
#   REGISTRY_SECRET_NAME       registry secret with .dockerconfigjson for Kaniko pulls and pushes
#                              (GitLab registry auth exchanges these creds at /jwt/auth)
#                              (default: gitlab-registry-push)
# Optional env vars:
#   SPLAT_IMAGE_BUILD_CONFIG_PATH  partial YAML profile; exported environment values take precedence
#   TAG                        image tag (default: yyyymmdd-hhmmss)
#   COLMAP_IMAGE_NAME          image name under REGISTRY_REPO (default: colmap-runner)
#   COLMAP_BASE_IMAGE          optional solver base image passed to the COLMAP Dockerfile
#   COLMAP_GPU_ARTIFACT_DIR    optional mounted path for solver build recovery archives
#   TRAIN_BASE_IMAGE_NAME      image name under REGISTRY_REPO (default: splat-trainer-base)
#   TRAIN_IMAGE_NAME           image name under REGISTRY_REPO (default: splat-trainer)
#   BASE_TRAIN_IMAGE           optional existing base for the thin trainer build
#   TRAIN_RUNTIME_BASE_IMAGE   the only parent of Dockerfile.runtime (default from configs/image_build.yaml)
#   CRANE_IMAGE                crane image that appends the Dockerfile.runtime layer to that parent
#   COLMAP_JOB_PREFIX          prefix before the unique run ID (default: build-colmap)
#   TRAIN_BASE_JOB_PREFIX      prefix before the unique run ID (default: build-train-base)
#   TRAIN_JOB_PREFIX           prefix before the unique run ID (default: build-train)
#   BUILD_COLMAP               set to 0 to skip building colmap-runner (default: 1)
#   BUILD_TRAIN                set to 0 to skip building the trainer base + final images (default: 1)
#   BUILD_TRAIN_BASE           override the base-image stage independently (default: BUILD_TRAIN)
#   BUILD_TRAIN_FINAL          override the final-image stage independently (default: BUILD_TRAIN)
#   BUILD_CONTEXT_SOURCE       build context selector: auto (default), git, or s3
#                              auto prefers repo clone when clone auth is configured and only
#                              falls back to S3 when clone auth is unavailable
#   BUILD_CONTEXT_OUTPUT       export a COLMAP-only archive without cluster access
#   BUILD_CONTEXT_INPUT        upload and build the caller-owned COLMAP-only archive
#   TRAIN_CONTEXT_SUBPATH       trainer build context subdir (default: splat/images/splat-trainer)
#   TRAIN_BASE_DOCKERFILE       trainer base Dockerfile under TRAIN_CONTEXT_SUBPATH (default: Dockerfile)
#   TRAIN_DOCKERFILE            thin trainer Dockerfile under TRAIN_CONTEXT_SUBPATH (default: Dockerfile.patch)
#                               A bare Dockerfile.runtime builds from the repository root.
#   GIT_CLONE_URL              repo URL to clone inside the cluster (default from configs/image_build.yaml)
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
#   KANIKO_IMAGE               executor image from the shared Kubernetes runtime-image configuration
#   KANIKO_REGISTRY_MIRROR     registry mirror for Docker Hub pulls (default: mirror.gcr.io)
#   KANIKO_IMAGE_DOWNLOAD_RETRY retry count for base image pulls and layer extraction (default: 3)
#   KUBECTL_VALIDATE           set to false to skip kubectl OpenAPI validation on apply
#   NERFSTUDIO_GIT_REF         forwarded to trainer base image build
#   TORCH_CUDA_INDEX_URL       forwarded to trainer base image build
#   WAIT_FOR_COMPLETION        set to 0 to submit the trainer build and exit after the base image is ready (default: 1)
#   WAIT_TIMEOUT               timeout passed to each build Job wait (default: 2h)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"
wait_job_helper="${root}/../k8s/jobs/wait_job.sh"
manifest_rendering_sh="${root}/../k8s/jobs/manifest_rendering.sh"
image_build_common_sh="${root}/../k8s/images/k8s_image_build_common.sh"
k8s_runtime_images_sh="${root}/../k8s/images/k8s_runtime_images.sh"
build_context_sh="${here}/splat_image_build_context.sh"
build_manifest_sh="${here}/splat_image_build_manifest.sh"
config_loader_sh="${root}/scripts/load_yaml_env.sh"

if [[ ! -f "${manifest_rendering_sh}" ]]; then
	echo "Missing manifest-rendering helper: ${manifest_rendering_sh}" >&2
	exit 2
fi
if [[ ! -f "${image_build_common_sh}" ]]; then
	echo "Missing image-build helper: ${image_build_common_sh}" >&2
	exit 2
fi
if [[ ! -f "${k8s_runtime_images_sh}" ]]; then
	echo "Missing Kubernetes runtime-image owner: ${k8s_runtime_images_sh}" >&2
	exit 2
fi
if [[ ! -f "${build_context_sh}" ]]; then
	echo "Missing Splat build-context helper: ${build_context_sh}" >&2
	exit 2
fi
if [[ ! -f "${build_manifest_sh}" ]]; then
	echo "Missing Splat build-manifest helper: ${build_manifest_sh}" >&2
	exit 2
fi

if [[ ! -f "${config_loader_sh}" ]]; then
	echo "Missing configuration loader: ${config_loader_sh}" >&2
	exit 2
fi

# shellcheck source=../../k8s/jobs/manifest_rendering.sh
source "${manifest_rendering_sh}"
# shellcheck source=../../k8s/images/k8s_image_build_common.sh
source "${image_build_common_sh}"
# shellcheck source=./splat_image_build_context.sh
source "${build_context_sh}"
# shellcheck source=./splat_image_build_manifest.sh
source "${build_manifest_sh}"

# shellcheck source=../scripts/load_yaml_env.sh
source "${config_loader_sh}"
load_yaml_env "${SPLAT_IMAGE_BUILD_CONFIG_PATH:-}"

load_yaml_env "${root}/configs/image_build.yaml"
# Load shared image defaults after the explicit profile so profile image choices stay authoritative.
# shellcheck source=../../k8s/images/k8s_runtime_images.sh
source "${k8s_runtime_images_sh}"

GIT_CLONE_SECRET_NAME="${GIT_CLONE_SECRET_NAME:-}"
GIT_CLONE_SSH_SECRET_NAME="${GIT_CLONE_SSH_SECRET_NAME:-}"
S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET:-}"
S3_CONTEXT_KEY="${S3_CONTEXT_KEY:-}"
COLMAP_S3_CONTEXT_KEY="${COLMAP_S3_CONTEXT_KEY:-}"
TAG="${TAG:-$(date +%Y%m%d-%H%M%S)}"
BUILD_TRAIN_BASE="${BUILD_TRAIN_BASE:-${BUILD_TRAIN}}"
BUILD_TRAIN_FINAL="${BUILD_TRAIN_FINAL:-${BUILD_TRAIN}}"

if [[ -n "${BUILD_CONTEXT_INPUT:-}${BUILD_CONTEXT_OUTPUT:-}" ]]; then
	if [[ "${BUILD_COLMAP}" != 1 || "${BUILD_TRAIN_BASE}" != 0 || "${BUILD_TRAIN_FINAL}" != 0 ]]; then
		echo "Prepared Splat build contexts require a COLMAP-only build." >&2
		exit 2
	fi
	if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
		k8s_image_require_build_context_input
	else
		context_dir="$(mktemp -d)"
		trap 'k8s_image_cleanup_context "${context_dir}"' EXIT
		ARCHIVE_PATH="${context_dir}/context.tgz" CTX_ROOT="${context_dir}" \
			BUILD_CONTEXT_CONFIG_PATH="" BUILD_CONTEXT_SOURCE_ROOT="${root}/.." \
			bash "${root}/scripts/prepare_colmap_buildctx.sh"
		k8s_image_export_build_context "${context_dir}/context.tgz" "${BUILD_CONTEXT_OUTPUT}"
		exit 0
	fi
fi

k8s_image_require_env K8S_NAMESPACE
k8s_image_require_env REGISTRY_REPO

case "/${COLMAP_CONTEXT_SUBPATH}/" in
    *"/../"*|*"/./"*|"//"|//*|*[!a-zA-Z0-9_./-]* )
        echo "COLMAP_CONTEXT_SUBPATH must be a non-empty relative directory." >&2
        exit 2
        ;;
esac
TAG="$(k8s_image_sanitize_tag "$TAG")"
if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
	BUILD_CONTEXT_SOURCE=s3
	S3_CONTEXT_BUCKET="${S3_CONTEXT_BUCKET:-ihv-cenic}"
	context_key_prefix="${S3_CONTEXT_KEY_PREFIX:-buildctx}"
	S3_CONTEXT_KEY="${context_key_prefix%/}/${COLMAP_IMAGE_NAME}-${TAG}.tgz"
	COLMAP_S3_CONTEXT_KEY=""
	GIT_CLONE_SECRET_NAME=""
	GIT_CLONE_SSH_SECRET_NAME=""
fi
configure_splat_image_build_context

run_id="$(date +%Y%m%d-%H%M%S)"

colmap_image="${REGISTRY_REPO}/${COLMAP_IMAGE_NAME}:${TAG}"
train_base_image="${REGISTRY_REPO}/${TRAIN_BASE_IMAGE_NAME}:${TAG}"
train_image="${REGISTRY_REPO}/${TRAIN_IMAGE_NAME}:${TAG}"

colmap_job="$(k8s_image_sanitize_k8s_name "${COLMAP_JOB_PREFIX}-${run_id}")"
if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
	colmap_job="$(k8s_image_build_job_name "${colmap_job}")"
fi
train_base_job="$(k8s_image_sanitize_k8s_name "${TRAIN_BASE_JOB_PREFIX}-${run_id}")"
train_job="$(k8s_image_sanitize_k8s_name "${TRAIN_JOB_PREFIX}-${run_id}")"

if [[ "${BUILD_COLMAP}" == "1" && "${BUILD_TRAIN_BASE}" == "1" && "${colmap_job}" == "${train_base_job}" ]] ||
	[[ "${BUILD_COLMAP}" == "1" && "${BUILD_TRAIN_FINAL}" == "1" && "${colmap_job}" == "${train_job}" ]] ||
	[[ "${BUILD_TRAIN_BASE}" == "1" && "${BUILD_TRAIN_FINAL}" == "1" && "${train_base_job}" == "${train_job}" ]]; then
	echo "Enabled image build Job names must be distinct." >&2
	exit 2
fi

colmap_build_args_block=""
if [[ -n "${COLMAP_BASE_IMAGE:-}" ]]; then
	colmap_build_args_block=$'            - --build-arg=COLMAP_BASE_IMAGE='"${COLMAP_BASE_IMAGE}"$'\n'
fi

if [[ -n "${COLMAP_GPU_ARTIFACT_DIR:-}" ]]; then
	colmap_build_args_block+=$'            - --build-arg=GPU_SOLVER_ARTIFACT_DIR='"${COLMAP_GPU_ARTIFACT_DIR}"$'\n'
fi

train_base_build_args_block=""
if [[ -n "${NERFSTUDIO_GIT_REF:-}" ]]; then
	train_base_build_args_block+=$'            - --build-arg=NERFSTUDIO_GIT_REF='"${NERFSTUDIO_GIT_REF}"$'\n'
fi
if [[ -n "${TORCH_CUDA_INDEX_URL:-}" ]]; then
	train_base_build_args_block+=$'            - --build-arg=TORCH_CUDA_INDEX_URL='"${TORCH_CUDA_INDEX_URL}"$'\n'
fi

train_parent_image="${BASE_TRAIN_IMAGE:-${train_base_image}}"
train_template="${root}/k8s/jobs/build-train-image.job.yaml"
# Dockerfile.runtime only copies code. Another parent would lack the gsplat wheel and patches.
if [[ "${BUILD_TRAIN_FINAL}" == "1" && "${TRAIN_DOCKERFILE##*/}" == "Dockerfile.runtime" ]]; then
	if [[ "${BUILD_TRAIN_BASE}" == "1" ]]; then
		echo "Dockerfile.runtime builds on TRAIN_RUNTIME_BASE_IMAGE. Set BUILD_TRAIN_BASE=0." >&2
		exit 2
	fi
	if [[ -n "${BASE_TRAIN_IMAGE:-}" && "${BASE_TRAIN_IMAGE}" != "${TRAIN_RUNTIME_BASE_IMAGE}" ]]; then
		echo "Dockerfile.runtime only copies code. Build it on TRAIN_RUNTIME_BASE_IMAGE" \
			"(${TRAIN_RUNTIME_BASE_IMAGE}), not ${BASE_TRAIN_IMAGE}." >&2
		exit 2
	fi
	train_parent_image="${TRAIN_RUNTIME_BASE_IMAGE}"
	# Its COPY lines name repository paths, so it builds from the repository root. A bare name
	# means the file in the trainer folder.
	if [[ "${TRAIN_DOCKERFILE}" != */* && -n "${TRAIN_CONTEXT_SUBPATH}" && "${TRAIN_CONTEXT_SUBPATH}" != "." ]]; then
		TRAIN_DOCKERFILE="${TRAIN_CONTEXT_SUBPATH}/${TRAIN_DOCKERFILE}"
		TRAIN_CONTEXT_SUBPATH="."
	fi
	# Kaniko unpacks the 10 GB base for a COPY. crane appends the COPY files as one layer.
	train_template="${root}/k8s/jobs/build-runtime-image.job.yaml"
fi
train_build_args_block=$'            - --build-arg=BASE_TRAIN_IMAGE='"${train_parent_image}"$'\n'

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

render_splat_image_build_job "${root}/k8s/jobs/build-colmap-image.job.yaml" "$colmap_job" "$colmap_image" "${COLMAP_DOCKERFILE}" "${COLMAP_CONTEXT_SUBPATH}" "${colmap_build_args_block}" "${active_colmap_s3_context_key}" >"${tmpdir}/build-colmap.yaml"
render_splat_image_build_job "${root}/k8s/jobs/build-train-image.job.yaml" "$train_base_job" "$train_base_image" "${TRAIN_BASE_DOCKERFILE}" "${TRAIN_CONTEXT_SUBPATH}" "${train_base_build_args_block}" "${active_train_s3_context_key}" >"${tmpdir}/build-train-base.yaml"
BUILD_PARENT_IMAGE="${train_parent_image}" \
	render_splat_image_build_job "${train_template}" "$train_job" "$train_image" "${TRAIN_DOCKERFILE}" "${TRAIN_CONTEXT_SUBPATH}" "${train_build_args_block}" "${active_train_s3_context_key}" >"${tmpdir}/build-train.yaml"

kubectl_apply_validate_args=()
if [[ "${KUBECTL_VALIDATE}" == "false" ]]; then
	kubectl_apply_validate_args+=(--validate=false)
fi

if [[ "${WAIT_FOR_COMPLETION}" == "1" || ( "${BUILD_TRAIN_BASE}" == "1" && "${BUILD_TRAIN_FINAL}" == "1" ) ]]; then
	if [[ ! -x "${wait_job_helper}" ]]; then
		echo "Missing wait helper: ${wait_job_helper}" >&2
		exit 2
	fi
fi

if [[ "${BUILD_COLMAP}" == "1" ]]; then
	if [[ -n "${BUILD_CONTEXT_INPUT:-}" ]]; then
		ARCHIVE_PATH="${BUILD_CONTEXT_INPUT}" K8S_NAMESPACE="${K8S_NAMESPACE}" \
			S3_SECRET_NAME="${S3_SECRET_NAME}" S3_CONTEXT_BUCKET="${active_s3_context_bucket}" \
			S3_CONTEXT_KEY="${active_colmap_s3_context_key}" \
			bash "${root}/../k8s/images/upload_buildctx_from_archive.sh"
	fi
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-colmap.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		WAIT_TIMEOUT="${WAIT_TIMEOUT}" "${wait_job_helper}" "${colmap_job}" "${K8S_NAMESPACE}"
	fi
else
	colmap_image=""
fi

if [[ "${BUILD_TRAIN_BASE}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-train-base.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" || "${BUILD_TRAIN_FINAL}" == "1" ]]; then
		WAIT_TIMEOUT="${WAIT_TIMEOUT}" "${wait_job_helper}" "${train_base_job}" "${K8S_NAMESPACE}"
	fi

fi

if [[ "${BUILD_TRAIN_FINAL}" == "1" ]]; then
	kubectl -n "${K8S_NAMESPACE}" apply "${kubectl_apply_validate_args[@]}" -f "${tmpdir}/build-train.yaml"
	if [[ "${WAIT_FOR_COMPLETION}" == "1" ]]; then
		WAIT_TIMEOUT="${WAIT_TIMEOUT}" "${wait_job_helper}" "${train_job}" "${K8S_NAMESPACE}"
	fi

fi

if [[ "${BUILD_TRAIN_BASE}" != "1" ]]; then
	train_base_image=""
fi
if [[ "${BUILD_TRAIN_FINAL}" != "1" ]]; then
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
[[ -n "${train_image}" ]] && echo "Trainer base input: ${train_parent_image}" >&2

if [[ "${WAIT_FOR_COMPLETION}" != "1" ]]; then
	[[ -n "${colmap_image}" ]] && echo "Track colmap build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${colmap_job} --all-containers --tail=200" >&2
	[[ -n "${train_base_image}" ]] && echo "Track train base build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${train_base_job} --all-containers --tail=200" >&2
	[[ -n "${train_image}" ]] && echo "Track train build: kubectl -n ${K8S_NAMESPACE} logs -l job-name=${train_job} --all-containers --tail=200" >&2
	[[ -n "${colmap_image}" ]] && echo "Check colmap status: ./k8s/jobs/check_job.sh ${colmap_job} ${K8S_NAMESPACE}" >&2
	[[ -n "${train_base_image}" ]] && echo "Check train base status: ./k8s/jobs/check_job.sh ${train_base_job} ${K8S_NAMESPACE}" >&2
	[[ -n "${train_image}" ]] && echo "Check train status: ./k8s/jobs/check_job.sh ${train_job} ${K8S_NAMESPACE}" >&2
fi

# Print exports to make chaining easy.
[[ -n "${colmap_image}" ]] && echo "export COLMAP_IMAGE=${colmap_image}"
if [[ -n "${train_image}" ]]; then
	echo "export TRAIN_BASE_IMAGE=${train_parent_image}"
elif [[ -n "${train_base_image}" ]]; then
	echo "export TRAIN_BASE_IMAGE=${train_base_image}"
fi
[[ -n "${train_image}" ]] && echo "export TRAIN_IMAGE=${train_image}"

exit 0
