#!/usr/bin/env bash
set -euo pipefail

# Verify a splat run by checking the expected Kubernetes Jobs and, optionally, key log markers.
#
# This script understands the bounded job-name format used by the current submit flow and can
# verify partial runs, which is useful when validating COLMAP-only checkpoints such as the
# successful `20260318-ptest5` stage before replaying training separately.

# usage prints help text to stderr.
usage() {
	echo "Usage: $0 <scene-id> <run-id> [namespace]" >&2
	echo "" >&2
	echo "Verifies an end-to-end splat run by checking K8s Job success and log markers." >&2
	echo "" >&2
	echo "Environment (optional):" >&2
	echo "  K8S_NAMESPACE   default namespace if [namespace] omitted" >&2
	echo "  SCENE_CONFIG_PATH  load K8S_NAMESPACE from a scene YAML" >&2
	echo "  VERIFY_STAGES=all|colmap|train|upload|colmap,train  stages to require (default: all)" >&2
	echo "  VERIFY_LOGS=0   skip log marker checks (default: 1)" >&2
	echo "  VERIFY_COLMAP_MATCHING=sequential|exhaustive  check matching mode log" >&2
	echo "  VERIFY_COLMAP_GPU=1  require NVIDIA detection log in COLMAP" >&2
	echo "  VERIFY_COLMAP_IMAGE=<substring>  check COLMAP image marker log" >&2
	echo "  VERIFY_COLMAP_S3_DOWNLOAD=1  require COLMAP S3 download log marker" >&2
	echo "  VERIFY_COLMAP_LOCAL_SCRATCH=1  require COLMAP local scratch copy marker" >&2
	echo "  VERIFY_COLMAP_S3_UPLOAD=1  require COLMAP S3 upload marker" >&2
	echo "  VERIFY_TRAIN_LOCAL_SCRATCH=1  require trainer local scratch copy marker" >&2
	echo "  VERIFY_TRAIN_S3_UPLOAD=1  require trainer S3 upload marker" >&2
	echo "" >&2
	echo "Exit codes: 0=verified, 1=verification failed, 2=usage" >&2
}

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./common.sh
source "${here}/common.sh"
load_scene_config
ensure_kubectl_binary

scene_id="${1:-}"
run_id="${2:-}"
namespace="${3:-${K8S_NAMESPACE:-ihv-cenic}}"

if [[ -z "$scene_id" || -z "$run_id" ]]; then
	usage
	exit 2
fi

if ! command -v kubectl >/dev/null 2>&1; then
	echo "ERROR: kubectl not found in PATH" >&2
	exit 1
fi

# Snapshot the env-driven verification toggles once so every later branch uses the same
# requested policy, even if this script is sourced from a more dynamic shell wrapper.
verify_logs="${VERIFY_LOGS:-1}"
verify_stages_raw="${VERIFY_STAGES:-all}"
verify_colmap_matching="${VERIFY_COLMAP_MATCHING:-}"
verify_colmap_gpu="${VERIFY_COLMAP_GPU:-0}"
verify_colmap_image="${VERIFY_COLMAP_IMAGE:-}"
verify_colmap_s3_download="${VERIFY_COLMAP_S3_DOWNLOAD:-0}"
verify_colmap_local_scratch="${VERIFY_COLMAP_LOCAL_SCRATCH:-0}"
verify_colmap_s3_upload="${VERIFY_COLMAP_S3_UPLOAD:-0}"
verify_train_local_scratch="${VERIFY_TRAIN_LOCAL_SCRATCH:-0}"
verify_train_s3_upload="${VERIFY_TRAIN_S3_UPLOAD:-0}"

assign_k8s_scene_run_tokens "$scene_id" "$run_id"
scene_k8s="$K8S_SCENE_TOKEN"
run_k8s="$K8S_RUN_TOKEN"

# Resolve the bounded scene/run tokens once up front so every later fallback name lookup checks
# the same truncated identifiers the submit helpers used when rendering the Jobs.

# job_exists checks whether a Job exists in the target namespace.
# Args:
#   $1: job name
job_exists() {
	local job="$1"
	kubectl -n "$namespace" get "job/${job}" >/dev/null 2>&1
}

# pick_job_name tries candidate job names and prints the first that exists.
# Args:
#   $@: candidate job names
pick_job_name() {
	# Try candidate names in order; print the first that exists.
	local candidates=("$@")
	local job
	for job in "${candidates[@]}"; do
		if job_exists "$job"; then
			echo "$job"
			return 0
		fi
	done
	return 1
}

# stage_enabled reports whether a given stage should be required by this verification run.
# Args:
#   $1: stage name (colmap|train|upload)
stage_enabled() {
	local stage="$1"
	local normalized="${verify_stages_raw,,}"

	normalized=",${normalized// /},"
	if [[ "$normalized" == ",all," ]]; then
		return 0
	fi
	[[ "$normalized" == *",${stage},"* ]]
}

# require_job_succeeded returns success only if the given Job has succeeded.
# It prints a summary line to stderr to aid debugging.
# Args:
#   $1: job name
require_job_succeeded() {
	local job="$1"
	local succeeded failed active

	succeeded="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)"
	failed="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.failed}' 2>/dev/null || true)"
	active="$(kubectl -n "$namespace" get "job/${job}" -o jsonpath='{.status.active}' 2>/dev/null || true)"

	succeeded="${succeeded:-0}"
	failed="${failed:-0}"
	active="${active:-0}"

	echo "job/${job} ns=${namespace} succeeded=${succeeded} failed=${failed} active=${active}" >&2

	if [[ "$failed" -ge 1 ]]; then
		return 1
	fi
	if [[ "$succeeded" -ge 1 ]]; then
		return 0
	fi

	return 1
}

# logs_contain checks whether the recent logs of a Job contain a given string.
# Args:
#   $1: job name
#   $2: needle (grep pattern)
logs_contain() {
	local job="$1"
	local needle="$2"

	kubectl -n "$namespace" logs -l "job-name=${job}" --all-containers --tail=2000 2>/dev/null | grep -F -q "$needle"
}

# logs_contain_any checks whether the recent logs of a Job contain any of the provided strings.
# Args:
#   $1: job name
#   $@: candidate needles (grep patterns)
logs_contain_any() {
	local job="$1"
	shift
	local needle

	for needle in "$@"; do
		if logs_contain "$job" "$needle"; then
			return 0
		fi
	done

	return 1
}

failures=0

# The scene-runner wrapper job exists only for one submit path; direct stage submissions should
# still verify cleanly without it, so absence is informational rather than a failure.
runner_job=""
if runner_job="$(pick_job_name "scene-runner-${scene_k8s}-${run_k8s}" "scene-runner-${scene_k8s}-${run_id}")"; then
	if ! require_job_succeeded "$runner_job"; then
		echo "FAIL: scene runner job did not succeed: ${runner_job}" >&2
		failures=$((failures + 1))
	fi
else
	echo "INFO: no scene runner job found (ok if you ran submit_scene.sh)" >&2
fi

# Each stage follows the same pattern: find the best matching historical/current Job name,
# require terminal success, then optionally assert the stage-specific log markers requested by
# the VERIFY_* flags above.
if stage_enabled "colmap"; then
	colmap_job=""
	# Accept both the current make_k8s_job_name output and older explicit prefixes so verification
	# still works against runs created before the bounded-name helpers were consolidated.
	if colmap_job="$(pick_job_name "$(make_k8s_job_name "colmap-sfm" "$scene_id" "$run_id")" "colmap-sfm-${scene_k8s}-${run_k8s}" "colmap-sfm-${scene_k8s}-${run_id}")"; then
		if ! require_job_succeeded "$colmap_job"; then
			echo "FAIL: COLMAP job did not succeed: ${colmap_job}" >&2
			failures=$((failures + 1))
		elif [[ "$verify_logs" == "1" ]]; then
			if ! logs_contain "$colmap_job" "COLMAP stage complete"; then
				echo "FAIL: COLMAP logs missing marker: 'COLMAP stage complete'" >&2
				failures=$((failures + 1))
			fi
			if [[ -n "$verify_colmap_matching" ]]; then
				if ! logs_contain "$colmap_job" "Running COLMAP ${verify_colmap_matching} matching"; then
					echo "FAIL: COLMAP logs missing matching marker: ${verify_colmap_matching}" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ "$verify_colmap_gpu" == "1" ]]; then
				if ! logs_contain "$colmap_job" "NVIDIA device detected"; then
					echo "FAIL: COLMAP logs missing GPU detection marker" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ -n "$verify_colmap_image" ]]; then
				if ! logs_contain "$colmap_job" "COLMAP image: ${verify_colmap_image}"; then
					echo "FAIL: COLMAP logs missing image marker: ${verify_colmap_image}" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ "$verify_colmap_s3_download" == "1" ]]; then
				# Older runs logged the source download with a different phrase, so accept both markers
				# when verifying historical jobs against the current helper.
				if ! logs_contain_any "$colmap_job" "Downloading images:" "Downloading from source:"; then
					echo "FAIL: COLMAP logs missing S3 download marker" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ "$verify_colmap_local_scratch" == "1" ]]; then
				if ! logs_contain "$colmap_job" "Copying images to local scratch:"; then
					echo "FAIL: COLMAP logs missing local scratch marker" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ "$verify_colmap_s3_upload" == "1" ]]; then
				if ! logs_contain "$colmap_job" "Uploading COLMAP artifacts to"; then
					echo "FAIL: COLMAP logs missing S3 upload marker" >&2
					failures=$((failures + 1))
				fi
			fi
		fi
	else
		echo "FAIL: could not find COLMAP job for scene=${scene_id} run=${run_id}" >&2
		failures=$((failures + 1))
	fi
else
	echo "INFO: skipping COLMAP verification (VERIFY_STAGES=${verify_stages_raw})" >&2
fi

if stage_enabled "train"; then
	train_job=""
	# Mirror the same compatibility lookup for training jobs because older manual submissions did
	# not always use the same compacted run token as the current submit flow.
	if train_job="$(pick_job_name "$(make_k8s_job_name "train-3dgs" "$scene_id" "$run_id")" "train-3dgs-${scene_k8s}-${run_k8s}" "train-3dgs-${scene_k8s}-${run_id}")"; then
		if ! require_job_succeeded "$train_job"; then
			echo "FAIL: training job did not succeed: ${train_job}" >&2
			failures=$((failures + 1))
		elif [[ "$verify_logs" == "1" ]]; then
			if ! logs_contain "$train_job" "Training stage complete"; then
				echo "FAIL: training logs missing marker: 'Training stage complete'" >&2
				failures=$((failures + 1))
			fi
			if [[ "$verify_train_local_scratch" == "1" ]]; then
				if ! logs_contain "$train_job" "Copying images to local scratch:"; then
					echo "FAIL: training logs missing local scratch marker" >&2
					failures=$((failures + 1))
				fi
			fi
			if [[ "$verify_train_s3_upload" == "1" ]]; then
				if ! logs_contain "$train_job" "Uploading outputs to"; then
					echo "FAIL: training logs missing S3 upload marker" >&2
					failures=$((failures + 1))
				fi
			fi
		fi
	else
		echo "FAIL: could not find training job for scene=${scene_id} run=${run_id}" >&2
		failures=$((failures + 1))
	fi
else
	echo "INFO: skipping training verification (VERIFY_STAGES=${verify_stages_raw})" >&2
fi

if stage_enabled "upload"; then
	upload_job=""
	# The upload stage is currently status-only: a successful Job is the whole contract until the
	# upload helper grows stable log markers worth asserting here.
	if upload_job="$(pick_job_name "$(make_k8s_job_name "upload" "$scene_id" "$run_id")" "upload-${scene_k8s}-${run_k8s}" "upload-${scene_k8s}-${run_id}")"; then
		if ! require_job_succeeded "$upload_job"; then
			echo "FAIL: upload job did not succeed: ${upload_job}" >&2
			failures=$((failures + 1))
		fi
	else
		echo "FAIL: could not find upload job for scene=${scene_id} run=${run_id}" >&2
		failures=$((failures + 1))
	fi
fi

if [[ "$failures" -eq 0 ]]; then
	echo "OK: verified splat e2e run scene=${scene_id} run=${run_id} (ns=${namespace})" >&2
	exit 0
fi

echo "NOT OK: ${failures} verification failure(s)" >&2
exit 1
