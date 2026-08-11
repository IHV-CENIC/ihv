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

	local ns_method="${NS_METHOD:-splatfacto}"
	local output_root="${NS_OUTPUT_ROOT:-/work/out}"
	local output_dir="${NS_OUTPUT_DIR:-${output_root%/}/nerfstudio}"
	mkdir -p "$output_dir"

	export CHECKPOINT_UPLOAD_DIR="$output_dir"
	start_checkpoint_loop TRAIN_S3_CHECKPOINT_EVERY_SECONDS 60 training upload_training_checkpoint

	# Record environment + key versions into artifacts for reproducibility.
	write_versions_json "/work/logs/versions.json"
	write_versions_json "${output_dir%/}/metadata/versions.json"

	local experiment_name="${NS_EXPERIMENT_NAME:-${SCENE_ID:-scene}}"
	local timestamp="${NS_TIMESTAMP:-${RUN_ID:-run}}"

	# Checkpoint configuration
	local checkpoint_interval="${SAVE_CHECKPOINT_INTERVAL:-5000}"
	local max_checkpoints="${MAX_NUM_CHECKPOINTS:-3}"
	local checkpoint_args=()

	if [[ -n "$checkpoint_interval" && "$checkpoint_interval" != "0" ]]; then
		log "Enabling periodic checkpoints: interval=${checkpoint_interval}, max_num=${max_checkpoints}"
		# NERFSTUDIO_GIT_REF is intentionally overrideable at build time, and different refs expose
		# different checkpoint flag spellings. Probe help output once so the runtime selects the
		# flags supported by the current ns-train build.
		local help_out
		help_out="$(ns_train "$ns_method" --help 2>&1 || true)"

		mapfile -t checkpoint_args < <(
			resolve_nerfstudio_checkpoint_args "$help_out" "$checkpoint_interval" "$max_checkpoints"
		)
		if [[ ${#checkpoint_args[@]} -eq 0 ]]; then
			log "WARNING: could not detect a checkpoint flag in ns-train help; proceeding without periodic saves"
			checkpoint_args=()
		fi
	else
		log "Periodic checkpoints disabled (only final model will be saved)"
	fi

	# Torch 2.x may route some Nerfstudio ops through torch.compile/Inductor (Triton).
	# Triton requires GPUs with CUDA capability >= 7.0; older GPUs (e.g., GTX 1080 Ti sm_61)
	# will error at runtime. Detect this case and force eager mode.
	if [[ "${DISABLE_TORCH_COMPILE_ON_OLD_GPUS:-1}" == "1" ]]; then
		local disable_compile
		disable_compile="$(python3 -c 'import sys
try:
  import torch
  if not torch.cuda.is_available():
    print(0); sys.exit(0)
  major, minor = torch.cuda.get_device_capability(0)
  print(1 if major < 7 else 0)
except Exception:
  print(0)
')"
		if [[ "${disable_compile}" == "1" ]]; then
			log "Detected GPU compute capability < 7.0; disabling torch compile (TORCHDYNAMO_DISABLE=1)"
			export TORCHDYNAMO_DISABLE=1
			export TORCHINDUCTOR_DISABLE=1
		fi
	fi

	log "Training Nerfstudio method=${ns_method} output_dir=${output_dir}"
	local t0=$SECONDS
	local ns_train_args=()
	if [[ -n "${NS_TRAIN_ARGS:-}" ]]; then
		read -r -a ns_train_args <<<"${NS_TRAIN_ARGS}"
	fi
	if ns_train "$ns_method" \
		--data "$dataset_dir" \
		--output-dir "$output_dir" \
		--experiment-name "$experiment_name" \
		--timestamp "$timestamp" \
		--viewer.quit-on-train-completion True \
		"${checkpoint_args[@]}" \
		"${ns_train_args[@]}" 2>&1 | tee "${logs_dir%/}/train.log"; then
		:
	else
		local ns_train_status=${PIPESTATUS[0]}
		report_failure_context "ns-train" "$ns_train_status" "$logs_dir"
		return "$ns_train_status"
	fi
	timing_log "ns_train" "$((SECONDS - t0))"

	# Optional: export additional artifacts beyond default Nerfstudio outputs
	# Check if exports are requested via EXPORT_ARTIFACTS env var
	if [[ "${EXPORT_ARTIFACTS:-1}" == "1" ]]; then
		log "Exporting additional artifacts..."

		# Find the config file from the training run
		local config_path="${output_dir}/${experiment_name}/${ns_method}/${timestamp}/config.yml"

		if [[ -f "$config_path" ]]; then
			local export_dir="${output_root%/}/exports"
			mkdir -p "$export_dir"

			# Export point cloud (if supported by method)
			if [[ "${EXPORT_POINT_CLOUD:-1}" == "1" ]]; then
				log "Exporting point cloud..."
				local export_point_cloud_args=()
				if [[ -n "${EXPORT_POINT_CLOUD_ARGS:-}" ]]; then
					read -r -a export_point_cloud_args <<<"${EXPORT_POINT_CLOUD_ARGS}"
				fi
				ns_export pointcloud \
					--load-config "$config_path" \
					--output-dir "$export_dir" \
					"${export_point_cloud_args[@]}" 2>&1 | tee -a "/work/logs/export-pointcloud.log" || log "Point cloud export failed"
			fi

			# Export Gaussian splat PLY (for splatfacto)
			if [[ "${EXPORT_GAUSSIAN_SPLAT:-1}" == "1" && "$ns_method" == "splatfacto" ]]; then
				log "Exporting Gaussian splat..."
				local export_gaussian_splat_args=()
				if [[ -n "${EXPORT_GAUSSIAN_SPLAT_ARGS:-}" ]]; then
					read -r -a export_gaussian_splat_args <<<"${EXPORT_GAUSSIAN_SPLAT_ARGS}"
				fi
				ns_export gaussian-splat \
					--load-config "$config_path" \
					--output-dir "$export_dir" \
					"${export_gaussian_splat_args[@]}" 2>&1 | tee -a "/work/logs/export-gaussian-splat.log" || log "Gaussian splat export failed"
			fi

			# Export renders/video (if requested)
			if [[ "${EXPORT_VIDEO:-0}" == "1" ]]; then
				log "Exporting video renders..."
				# Note: ns-render requires camera path specification
				# Users should provide custom camera path via EXPORT_VIDEO_ARGS
				local export_video_args=()
				read -r -a export_video_args <<<"${EXPORT_VIDEO_ARGS:---camera-path-filename camera_path.json}"
				ns_render camera-path \
					--load-config "$config_path" \
					--output-path "${export_dir}/render.mp4" \
					"${export_video_args[@]}" 2>&1 | tee -a "/work/logs/export-video.log" || log "Video export failed (camera path may be missing)"
			fi
			# Exported artifacts live outside NS_OUTPUT_DIR by default, so upload them explicitly.
			maybe_upload_s3 "$export_dir" "exports" || log "Export upload failed (continuing)"
		else
			log "WARNING: config.yml not found at ${config_path}; skipping exports"
		fi
	fi

	maybe_upload_s3 "$output_dir"
	maybe_upload_logs_s3
	cleanup_inputs "$images_dir" "$colmap_root"
}

# run_custom executes an arbitrary training command (TRAIN_CMD) with periodic checkpoint
# uploads/log uploads, while still validating COLMAP outputs exist.
run_custom() {
	trap stop_checkpoint_loop EXIT
	local logs_dir="${WORK_DIR:-/work}/logs"
	mkdir -p "$logs_dir" /work/out

	export CHECKPOINT_UPLOAD_DIR="/work/out"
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

	write_versions_json "/work/logs/versions.json"
	write_versions_json "/work/out/metadata/versions.json"

	maybe_upload_s3 "/work/out"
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
