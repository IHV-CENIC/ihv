#!/usr/bin/env bash

# Purpose: Apply Splat runner, COLMAP, training, and upload verification policy to Kubernetes
#   Job state and immutable log snapshots.
# Usage: Source after scene_identity.sh, call configure_run_verification once, then invoke the
#   selected verify_*_job functions with explicit namespaces and bounded Job names.
# Environment: VERIFY_STAGES, VERIFY_LOGS, and VERIFY_COLMAP_*/VERIFY_TRAIN_* select required
#   stages and optional marker checks.
# Inputs/outputs: Consumes direct Job identifiers, emits diagnostics to stderr, and prints each
#   verification function's failure count to stdout.
# Side effects: Performs read-only Kubernetes queries through verify_run_kubernetes.sh.
# Exit behavior: Policy functions return 0 after printing their failure count; configuration and
#   transport failures surface as missing status or markers in that count.

VERIFY_RUN_STAGES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./verify_run_kubernetes.sh
source "${VERIFY_RUN_STAGES_DIR}/verify_run_kubernetes.sh"

# configure_run_verification snapshots operator policy once for a deterministic verification.
#
# Side effects:
#   Populates verify_run_* policy globals consumed by the stage functions below.
#
# Returns:
#   0: Verification policy globals were populated from the current environment.
configure_run_verification() {
	verify_run_logs="${VERIFY_LOGS:-1}"
	verify_run_stages_raw="${VERIFY_STAGES:-all}"
	verify_run_stages_normalized="$(
		printf '%s' "$verify_run_stages_raw" | tr '[:upper:]' '[:lower:]' | tr -d ' '
	)"
	verify_run_stages_normalized=",${verify_run_stages_normalized},"
	verify_run_colmap_matching="${VERIFY_COLMAP_MATCHING:-}"
	verify_run_colmap_gpu="${VERIFY_COLMAP_GPU:-0}"
	verify_run_colmap_image="${VERIFY_COLMAP_IMAGE:-}"
	verify_run_colmap_s3_download="${VERIFY_COLMAP_S3_DOWNLOAD:-0}"
	verify_run_colmap_local_scratch="${VERIFY_COLMAP_LOCAL_SCRATCH:-0}"
	verify_run_colmap_s3_upload="${VERIFY_COLMAP_S3_UPLOAD:-0}"
	verify_run_train_local_scratch="${VERIFY_TRAIN_LOCAL_SCRATCH:-0}"
	verify_run_train_s3_upload="${VERIFY_TRAIN_S3_UPLOAD:-0}"
}

# verification_stage_enabled reports whether one stage is required by the configured policy.
#
# Args:
#   $1: Stage name (colmap, train, or upload).
#
# Returns:
#   0: VERIFY_STAGES selects the stage or equals `all`.
#   1: The stage is not selected.
verification_stage_enabled() {
	local stage="$1"

	if [[ "$verify_run_stages_normalized" == ",all," ]]; then
		return 0
	fi
	[[ "$verify_run_stages_normalized" == *",${stage},"* ]]
}

# verification_logs_contain reports whether one immutable log snapshot contains a marker.
#
# Args:
#   $1: Complete bounded log snapshot.
#   $2: Literal marker.
#
# Returns:
#   0: The marker is present.
#   1: The marker is absent.
verification_logs_contain() {
	local logs="$1"
	local marker="$2"

	grep -F -q -- "$marker" <<<"$logs"
}

# verification_logs_contain_any reports whether a log snapshot contains any candidate marker.
#
# Args:
#   $1: Complete bounded log snapshot.
#   $2...: Literal candidate markers.
#
# Returns:
#   0: At least one marker is present.
#   1: Every marker is absent.
verification_logs_contain_any() {
	local logs="$1"
	shift
	local marker

	for marker in "$@"; do
		if verification_logs_contain "$logs" "$marker"; then
			return 0
		fi
	done

	return 1
}

# verify_optional_scene_runner_job checks a runner Job when the delegated submit path created it.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Bounded scene-runner Job name.
#
# Outputs:
#   Failure count (`0` or `1`) on stdout.
#
# Returns:
#   0: The failure count was emitted.
verify_optional_scene_runner_job() {
	local namespace="$1"
	local job="$2"
	local failures=0

	if verification_job_exists "$namespace" "$job"; then
		if ! verification_job_succeeded "$namespace" "$job"; then
			echo "FAIL: scene runner job did not succeed: ${job}" >&2
			failures=1
		fi
	else
		echo "INFO: no scene runner job found (ok if you ran submit_scene.sh)" >&2
	fi

	printf '%d\n' "$failures"
}

# verify_colmap_job checks terminal success and every requested COLMAP marker against one log
# snapshot.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Bounded COLMAP Job name.
#   $3: Scene ID used in missing-Job diagnostics.
#   $4: Run ID used in missing-Job diagnostics.
#
# Outputs:
#   Number of failed status and marker checks on stdout.
#
# Returns:
#   0: The failure count was emitted.
verify_colmap_job() {
	local namespace="$1"
	local job="$2"
	local scene_id="$3"
	local run_id="$4"
	local logs=""
	local failures=0

	if ! verification_job_exists "$namespace" "$job"; then
		echo "FAIL: could not find COLMAP job for scene=${scene_id} run=${run_id}" >&2
		printf '1\n'
		return 0
	fi
	if ! verification_job_succeeded "$namespace" "$job"; then
		echo "FAIL: COLMAP job did not succeed: ${job}" >&2
		printf '1\n'
		return 0
	fi
	if [[ "$verify_run_logs" != "1" ]]; then
		printf '0\n'
		return 0
	fi

	if ! logs="$(verification_job_logs "$namespace" "$job")"; then
		logs=""
	fi
	if ! verification_logs_contain "$logs" "COLMAP stage complete"; then
		echo "FAIL: COLMAP logs missing marker: 'COLMAP stage complete'" >&2
		failures=$((failures + 1))
	fi
	if [[ -n "$verify_run_colmap_matching" ]] &&
		! verification_logs_contain "$logs" "Running COLMAP ${verify_run_colmap_matching} matching"; then
		echo "FAIL: COLMAP logs missing matching marker: ${verify_run_colmap_matching}" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_colmap_gpu" == "1" ]] &&
		! verification_logs_contain "$logs" "NVIDIA device detected"; then
		echo "FAIL: COLMAP logs missing GPU detection marker" >&2
		failures=$((failures + 1))
	fi
	if [[ -n "$verify_run_colmap_image" ]] &&
		! verification_logs_contain "$logs" "COLMAP image: ${verify_run_colmap_image}"; then
		echo "FAIL: COLMAP logs missing image marker: ${verify_run_colmap_image}" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_colmap_s3_download" == "1" ]] &&
		! verification_logs_contain_any "$logs" "Downloading images:" "Downloading from source:"; then
		echo "FAIL: COLMAP logs missing S3 download marker" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_colmap_local_scratch" == "1" ]] &&
		! verification_logs_contain "$logs" "Copying images to local scratch:"; then
		echo "FAIL: COLMAP logs missing local scratch marker" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_colmap_s3_upload" == "1" ]] &&
		! verification_logs_contain "$logs" "Uploading COLMAP artifacts to"; then
		echo "FAIL: COLMAP logs missing S3 upload marker" >&2
		failures=$((failures + 1))
	fi

	printf '%d\n' "$failures"
}

# verify_training_job checks terminal success and requested training markers against one log
# snapshot.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Bounded training Job name.
#   $3: Scene ID used in missing-Job diagnostics.
#   $4: Run ID used in missing-Job diagnostics.
#
# Outputs:
#   Number of failed status and marker checks on stdout.
#
# Returns:
#   0: The failure count was emitted.
verify_training_job() {
	local namespace="$1"
	local job="$2"
	local scene_id="$3"
	local run_id="$4"
	local logs=""
	local failures=0

	if ! verification_job_exists "$namespace" "$job"; then
		echo "FAIL: could not find training job for scene=${scene_id} run=${run_id}" >&2
		printf '1\n'
		return 0
	fi
	if ! verification_job_succeeded "$namespace" "$job"; then
		echo "FAIL: training job did not succeed: ${job}" >&2
		printf '1\n'
		return 0
	fi
	if [[ "$verify_run_logs" != "1" ]]; then
		printf '0\n'
		return 0
	fi

	if ! logs="$(verification_job_logs "$namespace" "$job")"; then
		logs=""
	fi
	if ! verification_logs_contain "$logs" "Training stage complete"; then
		echo "FAIL: training logs missing marker: 'Training stage complete'" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_train_local_scratch" == "1" ]] &&
		! verification_logs_contain "$logs" "Copying images to local scratch:"; then
		echo "FAIL: training logs missing local scratch marker" >&2
		failures=$((failures + 1))
	fi
	if [[ "$verify_run_train_s3_upload" == "1" ]] &&
		! verification_logs_contain "$logs" "Uploading outputs to"; then
		echo "FAIL: training logs missing S3 upload marker" >&2
		failures=$((failures + 1))
	fi

	printf '%d\n' "$failures"
}

# verify_upload_job checks the status-only upload stage contract.
#
# Args:
#   $1: Kubernetes namespace.
#   $2: Bounded upload Job name.
#   $3: Scene ID used in missing-Job diagnostics.
#   $4: Run ID used in missing-Job diagnostics.
#
# Outputs:
#   Failure count (`0` or `1`) on stdout.
#
# Returns:
#   0: The failure count was emitted.
verify_upload_job() {
	local namespace="$1"
	local job="$2"
	local scene_id="$3"
	local run_id="$4"
	local failures=0

	if ! verification_job_exists "$namespace" "$job"; then
		echo "FAIL: could not find upload job for scene=${scene_id} run=${run_id}" >&2
		failures=1
	elif ! verification_job_succeeded "$namespace" "$job"; then
		echo "FAIL: upload job did not succeed: ${job}" >&2
		failures=1
	fi

	printf '%d\n' "$failures"
}
