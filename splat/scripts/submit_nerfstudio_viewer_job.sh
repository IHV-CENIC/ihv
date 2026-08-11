#!/usr/bin/env bash
set -euo pipefail

# Submit a standalone Nerfstudio viewer Job that stages a saved Nerfstudio run tree from S3 and
# starts `ns-viewer` against the staged config.
#
# This is the operator-facing path for inspecting a finished Nerfstudio config tree without
# reusing the original training pod. The helper derives a stable run token from the staged S3
# path, submits the viewer Job, and prints the follow-up command needed to expose it.
#
# Required env vars:
#   K8S_NAMESPACE, S3_BUCKET, S3_PREFIX_IN
# Optional:
#   RUN_ID, S3_SECRET_NAME, SECRET_SOURCE_NAMESPACE, S3_PREFIX_DATASET_IN
#   NERFSTUDIO_IMAGE (default: ghcr.io/nerfstudio-project/nerfstudio:latest)
#   AWS_CLI_IMAGE (default: public.ecr.aws/aws-cli/aws-cli:2.15.57)
#   VIEWER_PORT (default: 7007)
#   NERFSTUDIO_GPU_COUNT, NERFSTUDIO_CPU_REQUEST, NERFSTUDIO_CPU_LIMIT
#   NERFSTUDIO_MEMORY_REQUEST, NERFSTUDIO_MEMORY_LIMIT
#   NERFSTUDIO_EPHEMERAL_STORAGE, NERFSTUDIO_SHM_SIZE, WAIT_MODE

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "${here}/.." && pwd)"

# shellcheck source=./scene_identity.sh
source "${here}/scene_identity.sh"
# shellcheck source=./kubectl_runtime.sh
source "${here}/kubectl_runtime.sh"
# shellcheck source=./kubernetes_secret_sync.sh
source "${here}/kubernetes_secret_sync.sh"
# shellcheck source=./incluster_storage_job.sh
source "${here}/incluster_storage_job.sh"
# shellcheck source=./manifest_rendering.sh
source "${here}/manifest_rendering.sh"
# shellcheck source=./kubernetes_manifest_jobs.sh
source "${here}/kubernetes_manifest_jobs.sh"
ensure_kubectl_binary

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${NERFSTUDIO_IMAGE:=ghcr.io/nerfstudio-project/nerfstudio:latest}"
: "${AWS_CLI_IMAGE:=public.ecr.aws/aws-cli/aws-cli:2.15.57}"
: "${VIEWER_PORT:=7007}"
: "${NERFSTUDIO_GPU_COUNT:=1}"
: "${NERFSTUDIO_CPU_REQUEST:=5}"
: "${NERFSTUDIO_CPU_LIMIT:=6}"
: "${NERFSTUDIO_MEMORY_REQUEST:=27Gi}"
: "${NERFSTUDIO_MEMORY_LIMIT:=32Gi}"
: "${NERFSTUDIO_EPHEMERAL_STORAGE:=50Gi}"
: "${NERFSTUDIO_SHM_SIZE:=8Gi}"
: "${WAIT_MODE:=skip}"

# Reuse the shared bootstrap so the viewer namespace, Secret sync, and in-cluster kubeconfig
# setup all match the standalone trainer path before any viewer-specific naming is derived.
prepare_incluster_storage_job S3_BUCKET S3_PREFIX_IN >/dev/null

# Base the viewer run token on the staged input path so reruns against the same saved output tree
# converge on the same Job name unless the caller explicitly overrides RUN_ID.
run_id_source="${S3_PREFIX_IN%/}"
case "${run_id_source}" in
  *.yml|*.yaml)
	# If the caller points at a config file instead of a run directory, derive the viewer run ID
	# from the containing path so the Job name still tracks the saved run tree.
    run_id_source="${run_id_source%/*}"
    ;;
esac
if [[ -n "${RUN_ID:-}" ]]; then
    run_id="${RUN_ID}"
else
    run_id="$(basename "${run_id_source}")"
fi

if [[ -z "${S3_PREFIX_DATASET_IN:-}" ]]; then
	# Default the dataset prefix relative to the saved config tree so a viewer job can stage the
	# original dataset automatically when the caller only provides the run output prefix.
	viewer_dataset_root="$(dirname "$(dirname "$(dirname "${run_id_source}")")")"
	S3_PREFIX_DATASET_IN="${viewer_dataset_root%/}/dataset/"
fi

run_token="$(compact_k8s_token "${run_id}" 28)"
job_name="nerfstudio-config-viewer-${run_token}"
template_path="${root}/k8s/jobs/nerfstudio-config-viewer.job.yaml"

# Replace any earlier viewer Job with the same derived name before apply so reruns refresh the
# pod spec instead of failing on immutable Job fields.
delete_k8s_job_if_present "${K8S_NAMESPACE}" "${job_name}"

run_rendered_k8s_job \
	"${template_path}" \
	"nerfstudio-config-viewer.job.yaml" \
	"${K8S_NAMESPACE}" \
	"${job_name}" \
	"${WAIT_MODE}" \
	JOB_NAME "${job_name}" \
	NERFSTUDIO_IMAGE "${NERFSTUDIO_IMAGE}" \
	AWS_CLI_IMAGE "${AWS_CLI_IMAGE}" \
	S3_SECRET_NAME "${S3_SECRET_NAME}" \
	S3_BUCKET "${S3_BUCKET}" \
	S3_PREFIX_IN "${S3_PREFIX_IN}" \
	S3_PREFIX_DATASET_IN "${S3_PREFIX_DATASET_IN}" \
	VIEWER_PORT "${VIEWER_PORT}" \
	NERFSTUDIO_GPU_COUNT "${NERFSTUDIO_GPU_COUNT}" \
	NERFSTUDIO_CPU_REQUEST "${NERFSTUDIO_CPU_REQUEST}" \
	NERFSTUDIO_CPU_LIMIT "${NERFSTUDIO_CPU_LIMIT}" \
	NERFSTUDIO_MEMORY_REQUEST "${NERFSTUDIO_MEMORY_REQUEST}" \
	NERFSTUDIO_MEMORY_LIMIT "${NERFSTUDIO_MEMORY_LIMIT}" \
	NERFSTUDIO_EPHEMERAL_STORAGE "${NERFSTUDIO_EPHEMERAL_STORAGE}" \
	NERFSTUDIO_SHM_SIZE "${NERFSTUDIO_SHM_SIZE}"

echo "Submitted: ${job_name}" >&2
echo "Expose: ./splat/scripts/expose_nerfstudio_viewer.sh ${job_name}" >&2
echo "Logs: kubectl -n ${K8S_NAMESPACE} logs -f job/${job_name} --all-containers" >&2
