#!/usr/bin/env bash

# Shared shell runtime helpers for the splat container entrypoints.
#
# This file intentionally lives under `splat/images/splat-trainer/` because that path is part
# of the trainer image build context and is still reachable from the broader `splat/` build
# context used by the COLMAP image. Keeping one checked-in copy avoids reintroducing duplicated
# runtime scaffolding in both long entrypoint scripts. The helpers here cover timestamped
# logging, fail-fast env validation, AWS retry behavior, optional scratch staging, and COLMAP
# sparse-model selection shared by both image entrypoints.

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

prepare_image_inputs() {
	# prepare_image_inputs resolves the source image tree and optionally stages it on scratch.
	local source_images_dir="${IMAGES_DIR:-}"
	local scratch_root

	if [[ -z "${source_images_dir}" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			source_images_dir="/work/input/${RUN_ID}/images"
		else
			source_images_dir="/work/input/images"
		fi
	fi

	PIPELINE_INPUT_IMAGES_DIR="${source_images_dir}"
	PIPELINE_IMAGES_DIR="${source_images_dir}"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		# Some clusters expose node-local scratch with better throughput than the shared PVC, so this
		# optional staging path trades one upfront copy for faster downstream COLMAP/training reads.
		scratch_root="/scratch/${RUN_ID:-train}"
		PIPELINE_IMAGES_DIR="${scratch_root%/}/images"
		mkdir -p "${PIPELINE_IMAGES_DIR}"
		log "Copying images to local scratch: ${PIPELINE_INPUT_IMAGES_DIR} -> ${PIPELINE_IMAGES_DIR}"
		rsync -a --delete "${PIPELINE_INPUT_IMAGES_DIR%/}/" "${PIPELINE_IMAGES_DIR%/}/"
	fi
}

# find_first_colmap_model_dir returns the sparse model directory with the most registered images.
find_first_colmap_model_dir() {
	local sparse_root="$1"
	local best_dir=""
	local best_count=-1
	local model_dir registered_count

	# Prefer the sparse model with the highest registered-image count because COLMAP sometimes
	# emits multiple candidate reconstructions and the densest successful model is the safest
	# default for downstream training/export steps.
	while IFS= read -r model_dir; do
		registered_count="$({
			colmap model_analyzer --path "$model_dir" 2>/dev/null |
				sed -n 's/^Registered images: //p' |
				head -n 1
		} || true)"
		if [[ -z "$registered_count" ]]; then
			registered_count=0
		fi
		if (( registered_count > best_count )); then
			best_count=$registered_count
			best_dir="$model_dir"
		fi
	done < <(find "$sparse_root" -maxdepth 1 -mindepth 1 -type d | sort)

	if [[ -n "$best_dir" ]]; then
		echo "$best_dir"
		return 0
	fi

	return 1
}