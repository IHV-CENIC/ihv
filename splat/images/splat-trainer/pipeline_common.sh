#!/usr/bin/env bash

# Purpose: Provide shared runtime policy for the COLMAP and Nerfstudio container entrypoints.
# Usage: Source this file before the stage-specific helper library and runner functions.
# Environment: WORK_DIR, AWS_RETRY_*, UPLOAD_S3, S3_BUCKET, S3_PREFIX_OUT, and
#   S3_ENDPOINT_URL configure logging, retries, and output uploads.
# Notes: This path is copied into both runtime images; stage-specific artifact selection remains
#   in colmap_output_helpers.sh and nerfstudio_output_helpers.sh.

log() {
	# log prints a timestamped message to stderr.
	echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

timing_log() {
	# timing_log appends a single timing record to the shared logs directory.
	local name="$1"
	local seconds="$2"
	local work_dir="${WORK_DIR:-/work}"
	local logs_dir="${work_dir%/}/logs"
	mkdir -p "$logs_dir"
	printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$name" "$seconds" >>"${logs_dir%/}/timing.log"
}

die() {
	# die logs an error message and exits non-zero.
	log "ERROR: $*"
	exit 1
}

checkpoint_loop_pid=""

# start_checkpoint_loop runs one stage-specific checkpoint action at a validated interval.
# Args:
#   $1: environment variable that supplies the interval in seconds
#   $2: minimum allowed interval in seconds
#   $3: human-readable stage name for log messages
#   $4: zero-argument action function to run after each interval
# Returns:
#   0: scheduling is disabled or the background loop was started.
# Exits:
#   1: the interval is non-numeric or below the stage's safe minimum.
start_checkpoint_loop() {
	local interval_setting="$1"
	local minimum_interval="$2"
	local stage_name="$3"
	local upload_action="$4"
	local interval="${!interval_setting:-0}"

	if [[ -z "$interval" || "$interval" == "0" ]]; then
		return 0
	fi
	if ! [[ "$interval" =~ ^[0-9]+$ ]]; then
		die "${interval_setting} must be an integer (got: ${interval})"
	fi
	if [[ "$interval" -lt "$minimum_interval" ]]; then
		die "${interval_setting} too small (${interval}); expected >= ${minimum_interval}"
	fi

	log "Starting periodic ${stage_name} checkpoint uploads every ${interval}s"
	(
		while true; do
			# Sleep in <=60s chunks so shutdowns do not wait for the full checkpoint interval.
			local remaining="$interval"
			while [[ "$remaining" -gt 0 ]]; do
				local step=60
				if [[ "$remaining" -lt 60 ]]; then
					step="$remaining"
				fi
				sleep "$step"
				remaining=$((remaining - step))
			done
			log "Periodic ${stage_name} checkpoint upload"
			"${upload_action}" || log "Checkpoint upload failed (continuing)"
		done
	) &
	checkpoint_loop_pid="$!"
}

# stop_checkpoint_loop terminates the shared background checkpoint scheduler when it is active.
# Returns:
#   0: the loop was absent or has been asked to stop and reaped.
stop_checkpoint_loop() {
	if [[ -n "${checkpoint_loop_pid}" ]]; then
		kill "${checkpoint_loop_pid}" >/dev/null 2>&1 || true
		wait "${checkpoint_loop_pid}" >/dev/null 2>&1 || true
		checkpoint_loop_pid=""
	fi
}

require() {
	# require fails fast when the requested environment variable is unset or empty.
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		die "Missing required env var: ${name}"
	fi
}

aws_retry() {
	# aws_retry retries the AWS CLI with exponential backoff for transient failures.
	local max_attempts="${AWS_RETRY_MAX_ATTEMPTS:-5}"
	local delay_seconds="${AWS_RETRY_INITIAL_DELAY_SECONDS:-5}"
	local attempt=1

	if ! [[ "$max_attempts" =~ ^[0-9]+$ ]] || [[ "$max_attempts" -lt 1 ]]; then
		die "AWS_RETRY_MAX_ATTEMPTS must be a positive integer (got: ${max_attempts})"
	fi
	if ! [[ "$delay_seconds" =~ ^[0-9]+$ ]] || [[ "$delay_seconds" -lt 1 ]]; then
		die "AWS_RETRY_INITIAL_DELAY_SECONDS must be a positive integer (got: ${delay_seconds})"
	fi

	while true; do
		if aws "$@"; then
			return 0
		fi
		if [[ "$attempt" -ge "$max_attempts" ]]; then
			return 1
		fi
		# Cap the backoff so long uploads still retry promptly enough for bounded batch jobs.
		log "aws failed (attempt ${attempt}/${max_attempts}); retrying in ${delay_seconds}s"
		sleep "$delay_seconds"
		attempt=$((attempt + 1))
		delay_seconds=$((delay_seconds * 2))
		if [[ "$delay_seconds" -gt 60 ]]; then
			delay_seconds=60
		fi
	done
}

# resolve_s3_output_base validates shared upload policy and prints the configured destination.
# Returns:
#   0: uploads are enabled and the S3 output base was printed.
#   1: uploads are disabled or the required destination settings are absent.
resolve_s3_output_base() {
	if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
		log "UPLOAD_S3!=1; skipping S3 upload"
		return 1
	fi

	if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
		log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
		return 1
	fi

	printf 's3://%s/%s\n' "${S3_BUCKET%/}" "${S3_PREFIX_OUT#/}"
}

# sync_s3_output_tree synchronizes one stage-owned artifact tree with shared transport policy.
# Args:
#   $1: local source directory.
#   $2: complete S3 destination URI.
#   $3: human-readable upload message.
#   $4: optional timing event name.
# Returns:
#   The AWS retry result; successful timed transfers also append one timing record.
sync_s3_output_tree() {
	local src_dir="$1"
	local dst_uri="$2"
	local upload_message="$3"
	local timing_name="${4:-}"
	local args=(s3 sync --only-show-errors "$src_dir" "$dst_uri")

	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		args+=(--endpoint-url "$S3_ENDPOINT_URL")
	fi

	log "${upload_message}"
	local t0=$SECONDS
	aws_retry "${args[@]}" || return $?
	if [[ -n "$timing_name" ]]; then
		timing_log "$timing_name" "$((SECONDS - t0))"
	fi
}

prepare_image_inputs() {
	# prepare_image_inputs resolves the source image tree and optionally stages it on scratch.
	local source_images_dir="${IMAGES_DIR:-}"
	local scratch_root

	if [[ -z "${source_images_dir}" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			source_images_dir="${WORK_DIR:-/work}/input/${RUN_ID}/images"
		else
			source_images_dir="${WORK_DIR:-/work}/input/images"
		fi
	fi

	PIPELINE_INPUT_IMAGES_DIR="${source_images_dir}"
	PIPELINE_IMAGES_DIR="${source_images_dir}"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d "${SCRATCH_DIR:-/scratch}" ]]; then
		# Some clusters expose node-local scratch with better throughput than the shared PVC, so this
		# optional staging path trades one upfront copy for faster downstream COLMAP/training reads.
		scratch_root="${SCRATCH_DIR:-/scratch}/${RUN_ID:-train}"
		PIPELINE_IMAGES_DIR="${scratch_root%/}/images"
		mkdir -p "${PIPELINE_IMAGES_DIR}"
		log "Copying images to local scratch: ${PIPELINE_INPUT_IMAGES_DIR} -> ${PIPELINE_IMAGES_DIR}"
		rsync -a --delete "${PIPELINE_INPUT_IMAGES_DIR%/}/" "${PIPELINE_IMAGES_DIR%/}/"
	fi
}

# find_first_colmap_model_dir returns the sparse model directory with the most registered images.
find_first_colmap_model_dir() {
	local sparse_root="$1"
	[[ -d "$sparse_root" ]] || return 1
	local best_dir=""
	local best_count=-1
	local model_dir registered_count analysis

	# Prefer the sparse model with the highest registered-image count because COLMAP sometimes
	# emits multiple candidate reconstructions and the densest successful model is the safest
	# default for downstream training/export steps.
	while IFS= read -r model_dir; do
		if ! analysis="$(colmap model_analyzer --path "$model_dir" 2>&1)"; then
			continue
		fi
		registered_count="$(printf '%s\n' "$analysis" |
			sed -nE 's/^.*Registered images:[[:space:]]*([0-9]+)[[:space:]]*$/\1/p' |
			head -n 1)"
		[[ "$registered_count" =~ ^[0-9]+$ ]] || continue
		((registered_count > 0)) || continue
		if ((registered_count > best_count)); then
			best_count=$registered_count
			best_dir="$model_dir"
		fi
	done < <(
		# Resumed COLMAP 4 runs write directly to output_path; fresh runs use numbered children.
		printf '%s\n' "$sparse_root"
		find "$sparse_root" -maxdepth 1 -mindepth 1 -type d | sort
	)

	if [[ -n "$best_dir" ]]; then
		echo "$best_dir"
		return 0
	fi

	return 1
}
