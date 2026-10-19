#!/usr/bin/env bash
set -euo pipefail

# Purpose: Dispatch standard Nerfstudio or custom training against precomputed COLMAP outputs.
# Usage: Run as the splat-trainer container entrypoint with METHOD=nerfstudio or METHOD=custom.
# Environment: METHOD, TRAIN_CMD, NS_*, EXPORT_*, TRAIN_S3_*, and the shared pipeline settings
#   configure training, checkpointing, exports, uploads, and guarded cleanup.
# Inputs/outputs: Reads staged images and COLMAP outputs, then writes training artifacts, exports,
#   provenance, and logs under the configured /work trees and optional S3 destination.
# Side effects: Starts a bounded checkpoint uploader, invokes training/export commands, uploads
#   artifacts, and may remove only explicitly enabled run-scoped scratch inputs.
# Exit behavior: Fails for unknown modes, missing inputs, or failed required training commands;
#   optional export and upload failures retain their documented best-effort behavior.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./pipeline_common.sh
source "${script_dir}/pipeline_common.sh"
# shellcheck source=./nerfstudio_command_helpers.sh
source "${script_dir}/nerfstudio_command_helpers.sh"
# shellcheck source=./nerfstudio_dataset_helpers.sh
source "${script_dir}/nerfstudio_dataset_helpers.sh"
# shellcheck source=./nerfstudio_output_helpers.sh
source "${script_dir}/nerfstudio_output_helpers.sh"
# shellcheck source=./nerfstudio_training_helpers.sh
source "${script_dir}/nerfstudio_training_helpers.sh"
# shellcheck source=./nerfstudio_export_helpers.sh
source "${script_dir}/nerfstudio_export_helpers.sh"

# run_nerfstudio trains and exports a Nerfstudio scene using precomputed COLMAP outputs.
#
# The dataset generation intentionally points `ns-process-data` at the real source image
# directory instead of a symlink inside `${NS_DATASET_DIR}`. That change came directly from the
# `20260318-ptest5` follow-up investigation: older retries polluted the shared source inputs
# with generated `frame_*.JPG` files.
run_nerfstudio() {
	trap stop_checkpoint_loop EXIT
	local logs_dir="${WORK_DIR:-/work}/logs"
	mkdir -p "$logs_dir"

	prepare_nerfstudio_training_inputs
	local images_dir="${TRAINING_IMAGES_DIR}"
	local colmap_root="${TRAINING_COLMAP_ROOT}"
	prepare_nerfstudio_dataset "$images_dir" "${TRAINING_COLMAP_MODEL_DIR}" "$logs_dir"
	local dataset_dir="${NERFSTUDIO_DATASET_DIR}"

	local output_root="${NS_OUTPUT_ROOT:-${WORK_DIR:-/work}/out}"
	local output_dir="${NS_OUTPUT_DIR:-${output_root%/}/nerfstudio}"
	mkdir -p "$output_dir"

	export CHECKPOINT_UPLOAD_DIR="$output_dir"
	start_checkpoint_loop TRAIN_S3_CHECKPOINT_EVERY_SECONDS 60 training upload_training_checkpoint

	# Record environment + key versions into artifacts for reproducibility.
	write_versions_json "${WORK_DIR:-/work}/logs/versions.json"
	write_versions_json "${output_dir%/}/metadata/versions.json"

	run_nerfstudio_training "$dataset_dir" "$output_dir" "$logs_dir"
	export_nerfstudio_artifacts "$output_dir" "$output_root"

	maybe_upload_s3 "$output_dir"
	maybe_upload_logs_s3
	cleanup_inputs "$images_dir" "$colmap_root"
}

# run_custom executes an arbitrary training command (TRAIN_CMD) with periodic checkpoint
# uploads/log uploads, while still validating COLMAP outputs exist.
run_custom() {
	trap stop_checkpoint_loop EXIT
	local logs_dir="${WORK_DIR:-/work}/logs"
	mkdir -p "$logs_dir" "${WORK_DIR:-/work}/out"

	export CHECKPOINT_UPLOAD_DIR="${WORK_DIR:-/work}/out"
	start_checkpoint_loop TRAIN_S3_CHECKPOINT_EVERY_SECONDS 60 training upload_training_checkpoint

	prepare_nerfstudio_training_inputs
	local images_dir="${TRAINING_IMAGES_DIR}"
	local colmap_root="${TRAINING_COLMAP_ROOT}"

	if [[ -z "${TRAIN_CMD:-}" ]]; then
		die "TRAIN_CMD is not set. Provide a trainer command, e.g. TRAIN_CMD='python train.py --help'"
	fi

	log "Running TRAIN_CMD"
	if bash -lc "$TRAIN_CMD" 2>&1 | tee "${logs_dir%/}/train.log"; then
		:
	else
		local train_cmd_status=${PIPESTATUS[0]}
		report_failure_context "TRAIN_CMD" "$train_cmd_status" "$logs_dir"
		return "$train_cmd_status"
	fi

	write_versions_json "${WORK_DIR:-/work}/logs/versions.json"
	write_versions_json "${WORK_DIR:-/work}/out/metadata/versions.json"

	maybe_upload_s3 "${WORK_DIR:-/work}/out"
	maybe_upload_logs_s3
	cleanup_inputs "$images_dir" "$colmap_root"
}

# main dispatches to either the Nerfstudio pipeline or a custom TRAIN_CMD runner.
main() {
	local method="${METHOD:-nerfstudio}"
	case "$method" in
	nerfstudio)
		run_nerfstudio
		;;
	custom)
		run_custom
		;;
	*)
		die "Unknown METHOD: ${method} (expected 'nerfstudio' or 'custom')"
		;;
	esac

	log "Training stage complete"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
