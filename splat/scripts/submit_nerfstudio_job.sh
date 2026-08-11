#!/usr/bin/env bash
set -euo pipefail

# Purpose: Submit a standalone Nerfstudio Job with S3 staging and output-upload sidecars.
# Usage: Set S3_BUCKET, S3_PREFIX_IN, and S3_PREFIX_OUT, then execute this operator wrapper.
# Environment: K8S_NAMESPACE, RUN_ID, S3_SECRET_NAME, SECRET_SOURCE_NAMESPACE, NERFSTUDIO_IMAGE,
#   AWS_CLI_IMAGE, NS_*, S3_SYNC_INCLUDE, NERFSTUDIO_*, and WAIT_MODE configure submission.
# Inputs/outputs: Reads the checked-in Job template and direct runtime assets, creates a ConfigMap
#   and Job, and prints the submitted names plus the kubectl log command.
# Side effects: May install kubectl, synchronize the S3 Secret, validate RBAC, replace a prior Job,
#   apply a run-scoped assets ConfigMap, and optionally wait for Job completion.
# Exit behavior: Fails on missing storage settings, bootstrap/RBAC/render/apply errors, or the
#   configured required wait; successful submission exits zero after printing tracking guidance.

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
# shellcheck source=./nerfstudio_submit_permissions.sh
source "${here}/nerfstudio_submit_permissions.sh"
# shellcheck source=./manifest_rendering.sh
source "${here}/manifest_rendering.sh"
# shellcheck source=./kubernetes_manifest_jobs.sh
source "${here}/kubernetes_manifest_jobs.sh"
ensure_kubectl_binary

: "${K8S_NAMESPACE:=ihv-cenic}"
: "${S3_SECRET_NAME:=s3-credentials}"
: "${SECRET_SOURCE_NAMESPACE:=}"
: "${NERFSTUDIO_IMAGE:=ghcr.io/nerfstudio-project/nerfstudio:latest}"
: "${AWS_CLI_IMAGE:=public.ecr.aws/aws-cli/aws-cli:2.15.57}"
: "${NS_INPUT_KIND:=images}"
: "${NS_METHOD:=nerfacto}"
: "${S3_SYNC_INCLUDE:=*.JPG,*.jpg,*.JPEG,*.jpeg}"
: "${NS_PROCESS_ARGS:=--num-downscales 2}"
: "${NS_TRAIN_ARGS:=}"
: "${NERFSTUDIO_GPU_COUNT:=1}"
: "${NERFSTUDIO_CPU_REQUEST:=8}"
: "${NERFSTUDIO_CPU_LIMIT:=9.6}"
: "${NERFSTUDIO_MEMORY_REQUEST:=48Gi}"
: "${NERFSTUDIO_MEMORY_LIMIT:=58982Mi}"
: "${NERFSTUDIO_EPHEMERAL_STORAGE:=300Gi}"
: "${NERFSTUDIO_SHM_SIZE:=12Gi}"
: "${WAIT_MODE:=required}"

# Normalize both prefixes once up front so every later render path, echoed instruction, and S3
# sync helper works against the same canonical bucket-relative layout.
S3_PREFIX_IN="$(normalize_s3_prefix "${S3_PREFIX_IN}")"
S3_PREFIX_OUT="$(normalize_s3_prefix "${S3_PREFIX_OUT}")"

# This shared bootstrap ensures the destination namespace is ready, the S3 Secret is present,
# and every subsequent manifest render gets the same concrete run ID.
run_id="$(prepare_incluster_storage_job S3_BUCKET S3_PREFIX_IN S3_PREFIX_OUT)"
# RBAC validation happens after the bootstrap chooses the effective source namespace so the
# permission check matches the actual cross-namespace secret-sync path the script will use.
ensure_nerfstudio_submit_permissions "${K8S_NAMESPACE}" "${SECRET_SOURCE_NAMESPACE}"
# Allow callers to leave `${RUN_ID}` placeholders in the output prefix template while still giving
# the Job a concrete per-run destination before any manifests are rendered.
s3_prefix_out_rendered="${S3_PREFIX_OUT//\$\{RUN_ID\}/${run_id}}"
run_token="$(compact_k8s_token "${run_id}" 28)"
job_name="nerfstudio-standalone-${run_token}"
assets_configmap="nerfstudio-standalone-assets-${run_token}"
template_path="${root}/k8s/jobs/nerfstudio-standalone.job.yaml"
runner_script="${root}/scripts/run_nerfstudio_standalone.sh"
pipeline_common_script="${root}/images/splat-trainer/pipeline_common.sh"
nerfstudio_command_helpers_script="${root}/images/splat-trainer/nerfstudio_command_helpers.sh"
nerfstudio_output_helpers_script="${root}/images/splat-trainer/nerfstudio_output_helpers.sh"

# Package the exact runner/helper scripts into a ConfigMap so the in-cluster Job executes the same
# checked-in shell logic the operator reviewed locally, not whatever might already be baked into an image.
apply_file_configmap \
	"${K8S_NAMESPACE}" \
	"${assets_configmap}" \
	--from-file=run_nerfstudio_standalone.sh="${runner_script}" \
	--from-file=pipeline_common.sh="${pipeline_common_script}" \
	--from-file=nerfstudio_command_helpers.sh="${nerfstudio_command_helpers_script}" \
	--from-file=nerfstudio_output_helpers.sh="${nerfstudio_output_helpers_script}"

# Delete any prior Job with the same deterministic name before apply so a rerun refreshes the
# pod spec and reuses the same correlated Job/ConfigMap naming without an immutable-field error.
delete_k8s_job_if_present "${K8S_NAMESPACE}" "${job_name}"

# The rendered Job consumes the run token both for the object-storage prefixes and the Kubernetes
# object names, keeping bucket outputs, ConfigMaps, and Job logs correlated.
run_rendered_k8s_job \
	"${template_path}" \
	"nerfstudio-standalone.job.yaml" \
	"${K8S_NAMESPACE}" \
	"${job_name}" \
	"${WAIT_MODE}" \
	JOB_NAME "${job_name}" \
	ASSET_CONFIGMAP "${assets_configmap}" \
	NERFSTUDIO_IMAGE "${NERFSTUDIO_IMAGE}" \
	AWS_CLI_IMAGE "${AWS_CLI_IMAGE}" \
	RUN_ID "${run_id}" \
	RUN_ID_K8S "${run_token}" \
	S3_SECRET_NAME "${S3_SECRET_NAME}" \
	S3_BUCKET "${S3_BUCKET}" \
	S3_PREFIX_IN "${S3_PREFIX_IN}" \
	S3_PREFIX_OUT "${s3_prefix_out_rendered}" \
	NS_INPUT_KIND "${NS_INPUT_KIND}" \
	NS_METHOD "${NS_METHOD}" \
	S3_SYNC_INCLUDE "${S3_SYNC_INCLUDE}" \
	NS_PROCESS_ARGS "${NS_PROCESS_ARGS}" \
	NS_TRAIN_ARGS "${NS_TRAIN_ARGS}" \
	NERFSTUDIO_GPU_COUNT "${NERFSTUDIO_GPU_COUNT}" \
	NERFSTUDIO_CPU_REQUEST "${NERFSTUDIO_CPU_REQUEST}" \
	NERFSTUDIO_CPU_LIMIT "${NERFSTUDIO_CPU_LIMIT}" \
	NERFSTUDIO_MEMORY_REQUEST "${NERFSTUDIO_MEMORY_REQUEST}" \
	NERFSTUDIO_MEMORY_LIMIT "${NERFSTUDIO_MEMORY_LIMIT}" \
	NERFSTUDIO_EPHEMERAL_STORAGE "${NERFSTUDIO_EPHEMERAL_STORAGE}" \
	NERFSTUDIO_SHM_SIZE "${NERFSTUDIO_SHM_SIZE}"

echo "Submitted: ${job_name}" >&2
echo "Assets ConfigMap: ${assets_configmap}" >&2
echo "Logs: kubectl -n ${K8S_NAMESPACE} logs -f job/${job_name} --all-containers" >&2
