#!/usr/bin/env bash
set -euo pipefail

# Shared helpers for one-off in-cluster storage Jobs.
# These wrappers all follow the same pattern: load the shared storage defaults, allocate a
# bounded run token for the Job name, and then render one namespace-scoped Job manifest with the
# run token and S3 Secret wired in.

storage_scripts_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
storage_repo_root="$(cd "${storage_scripts_dir}/../.." && pwd)"

# shellcheck source=../../splat/scripts/scene_identity.sh
source "${storage_repo_root}/splat/scripts/scene_identity.sh"
# shellcheck source=../../splat/scripts/kubectl_runtime.sh
source "${storage_repo_root}/splat/scripts/kubectl_runtime.sh"
# shellcheck source=../../splat/scripts/kubernetes_secret_sync.sh
source "${storage_repo_root}/splat/scripts/kubernetes_secret_sync.sh"
# shellcheck source=../../splat/scripts/incluster_storage_job.sh
source "${storage_repo_root}/splat/scripts/incluster_storage_job.sh"
# shellcheck source=../../splat/scripts/manifest_rendering.sh
source "${storage_repo_root}/splat/scripts/manifest_rendering.sh"
# shellcheck source=../../splat/scripts/kubernetes_manifest_jobs.sh
source "${storage_repo_root}/splat/scripts/kubernetes_manifest_jobs.sh"
load_storage_config

# run_incluster_storage_job renders and submits one storage maintenance Job with the shared S3
# Secret and bounded run token already applied.
# Args:
#   $1: job name prefix
#   $2: manifest filename under splat/k8s/jobs
#   $3: wait mode (required|skip)
#   $4: comma-separated required env var names for prepare_incluster_storage_job
#   $@: additional placeholder name/value pairs after the first 4 args
run_incluster_storage_job() {
	local job_prefix="$1"
	local manifest_name="$2"
	local wait_mode="$3"
	local required_vars_csv="$4"
	shift 4

	local required_vars=()
	if [[ -n "${required_vars_csv}" ]]; then
		IFS=',' read -r -a required_vars <<<"${required_vars_csv}"
	fi

	local run_id
	local job_name
	run_id="$(prepare_incluster_storage_job "${required_vars[@]}")"
	job_name="${job_prefix}-${run_id}"

	run_rendered_k8s_job \
		"${storage_repo_root}/splat/k8s/jobs/${manifest_name}" \
		"${manifest_name}" \
		"${K8S_NAMESPACE}" \
		"${job_name}" \
		"${wait_mode}" \
		"RUN_ID" "${run_id}" \
		"S3_SECRET_NAME" "${S3_SECRET_NAME}" \
		"$@"
}

# run_single_bucket_storage_job submits one blocking storage maintenance Job that only needs the
# shared S3 bucket name beyond the default in-cluster credential wiring.
# Args:
#   $1: job name prefix
#   $2: manifest filename under splat/k8s/jobs
run_single_bucket_storage_job() {
	local job_prefix="$1"
	local manifest_name="$2"

	run_incluster_storage_job \
		"${job_prefix}" \
		"${manifest_name}" \
		"required" \
		"S3_BUCKET" \
		"S3_BUCKET" "${S3_BUCKET}"
}
