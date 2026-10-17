#!/usr/bin/env bash

# Purpose: Validate and submit the optional scene build-context upload Job.
# Usage: Source after kubernetes_manifest_jobs.sh; the parent submitter owns tmpdir and initializes
#   SUBMIT_BUILDCTX_UPLOAD_JOB and loads shared build-context settings before calling these functions.
# Environment: SUBMIT_BUILDCTX_UPLOAD_JOB enables the optional job; S3_CONTEXT_BUCKET and
#   S3_CONTEXT_KEY identify its destination.
# Inputs/outputs: Consumes the staged upload-buildctx Job manifest under tmpdir and prints no
#   report beyond the shared Kubernetes job helpers' normal output.
# Side effects: Applies or runs one Kubernetes Job in the requested namespace when enabled.
# Exit behavior: Returns 2 for missing S3 context configuration or an unsupported submission
#   mode and propagates manifest apply, job wait, and log failures.

# Resolve the configured default without exporting settings into a standalone caller's shell.
_buildctx_upload_job_name() (
	if [[ -z "${BUILD_CONTEXT_JOB_NAME:-}" ]]; then
		local scripts_dir
		scripts_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
		# shellcheck source=./load_yaml_env.sh
		source "${scripts_dir}/load_yaml_env.sh" || return $?
		load_yaml_env "${BUILD_CONTEXT_CONFIG_PATH:-}" || return $?
		load_yaml_env "${scripts_dir}/../configs/build_context.yaml" || return $?
	fi
	printf '%s\n' "${BUILD_CONTEXT_JOB_NAME:?set BUILD_CONTEXT_JOB_NAME}"
)

# require_buildctx_upload_inputs validates the S3 destination needed by the upload Job.
#
# Returns:
#   0: Both destination settings are present.
# Exits:
#   2: Either destination setting is absent.
require_buildctx_upload_inputs() {
	if [[ -z "${S3_CONTEXT_BUCKET:-}" || -z "${S3_CONTEXT_KEY:-}" ]]; then
		echo "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload." >&2
		exit 2
	fi
}

# submit_staged_buildctx_upload_job applies or runs one already-rendered upload Job.
#
# Args:
#   $1: Submission mode (`local` or `server`).
#   $2: Staged manifest path.
#   $3: Kubernetes namespace.
#   $4: Optional Job name (default: configured BUILD_CONTEXT_JOB_NAME).
#   $5: Optional wait mode (default: required).
#
# Returns:
#   0: Job submission completed for the selected mode.
#   2: Submission mode is unsupported.
submit_staged_buildctx_upload_job() {
	local mode="$1"
	local manifest_path="$2"
	local namespace="$3"
	local job_name
	job_name="${4:-$(_buildctx_upload_job_name)}" || return $?
	local wait_mode="${5:-required}"

	require_buildctx_upload_inputs

	case "$mode" in
		local)
			# Local mode submits and optionally waits on the upload Job directly from the operator
			# shell because there is no delegated scene-runner wrapper to take over afterwards.
			run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"
			;;
		server)
			# Server mode only applies the upload Job manifest here; the in-cluster scene-runner owns
			# the downstream wait/logging behavior once it starts submitting child jobs.
			apply_staged_k8s_manifest "$manifest_path" "$namespace"
			;;
		*)
			echo "submit_staged_buildctx_upload_job: unsupported mode '${mode}'" >&2
			return 2
			;;
	esac
}

# submit_optional_buildctx_upload_job submits the staged upload Job when explicitly enabled.
#
# Args:
#   $1: Submission mode (`local` or `server`).
#   $2: Kubernetes namespace.
#   $3: Optional Job name (default: configured BUILD_CONTEXT_JOB_NAME).
#   $4: Optional wait mode (default: required).
#
# Returns:
#   0: Upload is disabled or submission completed.
#   2: Configuration or submission mode is invalid.
# The parent submitter owns tmpdir and the enable toggle.
# shellcheck disable=SC2154
submit_optional_buildctx_upload_job() {
	local mode="$1"
	local namespace="$2"
	local wait_mode="${4:-required}"

	if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" != "1" ]]; then
		return 0
	fi
	local job_name
	job_name="${3:-$(_buildctx_upload_job_name)}" || return $?

	# Keep the build-context upload opt-in because most scene submissions reuse an existing context
	# bundle and do not need the extra staging job on every run.
	submit_staged_buildctx_upload_job \
		"$mode" \
		"${tmpdir}/upload-buildctx.job.yaml" \
		"$namespace" \
		"$job_name" \
		"$wait_mode"
}
