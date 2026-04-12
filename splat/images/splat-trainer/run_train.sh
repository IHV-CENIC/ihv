#!/usr/bin/env bash
set -euo pipefail

# Run the Nerfstudio training/export stage for a splat pipeline job.
#
# High-level flow:
# 1. Reuse COLMAP outputs already staged on the shared PVC.
# 2. Pick the sparse model with the highest registered-image count.
# 3. Materialize a run-scoped Nerfstudio dataset without mutating the original image inputs.
# 4. Train, checkpoint, export extra artifacts, and upload outputs/logs back to S3.
#
# The current behavior captures the trainer-side fixes discovered while replaying the
# successful `20260318-ptest5` COLMAP artifacts:
# - avoid symlinking `${NS_DATASET_DIR}/images` back into the source image directory
# - prefer the fullest sparse model instead of assuming `sparse/0` is the right one

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./pipeline_common.sh
source "${script_dir}/pipeline_common.sh"
# shellcheck source=./nerfstudio_helpers.sh
source "${script_dir}/nerfstudio_helpers.sh"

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

	local images_dir="${IMAGES_DIR:-}"
	if [[ -z "$images_dir" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			images_dir="/work/input/${RUN_ID}/images"
		else
			images_dir="/work/input/images"
		fi
	fi
	local images_dir_persist="$images_dir"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		local scratch_root="/scratch/${RUN_ID:-train}"
		local scratch_images="${scratch_root%/}/images"
		mkdir -p "$scratch_images"
		log "Copying images to local scratch: ${images_dir_persist} -> ${scratch_images}"
		rsync -a --delete "${images_dir_persist%/}/" "${scratch_images%/}/"
		images_dir="$scratch_images"
	fi
	local colmap_root="${COLMAP_OUTPUT_DIR:-}"
	if [[ -z "$colmap_root" ]]; then
		local parent
		parent="$(dirname "${images_dir%/}")"
		colmap_root="${parent%/}/colmap"
	fi

	local db_path="${COLMAP_DB_PATH:-${colmap_root%/}/database.db}"
	local sparse_root="${COLMAP_SPARSE_ROOT:-${colmap_root%/}/sparse}"
	if [[ -z "${COLMAP_DB_PATH:-}" && ! -f "$db_path" && -f "/work/colmap/database.db" ]]; then
		db_path="/work/colmap/database.db"
	fi
	if [[ -z "${COLMAP_SPARSE_ROOT:-}" && ! -d "$sparse_root" && -d "/work/colmap/sparse" ]]; then
		sparse_root="/work/colmap/sparse"
	fi

	[[ -d "$images_dir" ]] || die "Images dir not found: ${images_dir}"
	[[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
	[[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

	local model_dir
	model_dir="$(find_first_colmap_model_dir "$sparse_root")"
	[[ -n "$model_dir" && -d "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

	log "Found COLMAP model: ${model_dir}"

	# Nerfstudio dataset layout we create on the shared PVC.
	local dataset_dir="${NS_DATASET_DIR:-/work/train/nerfstudio}"
	local dataset_images_dir="${dataset_dir}/images"
	local dataset_colmap_model_dir_rel="colmap/sparse/0"
	local dataset_colmap_model_dir_abs="${dataset_dir}/${dataset_colmap_model_dir_rel}"
	local process_data_marker="${dataset_dir}/.ns_process_data_complete"
	mkdir -p "$dataset_dir"

	mkdir -p "$dataset_colmap_model_dir_abs"
	rsync -a --delete "${model_dir%/}/" "${dataset_colmap_model_dir_abs%/}/"

	local transforms_path="${dataset_dir%/}/transforms.json"
	local dataset_ready=1
	for required_path in "$dataset_images_dir" "${dataset_dir}/images_2" "${dataset_dir}/images_4" "${dataset_dir}/images_8"; do
		if [[ ! -e "$required_path" ]]; then
			dataset_ready=0
			break
		fi
	done

	if [[ "${SKIP_PROCESS_DATA:-0}" == "1" && -f "$transforms_path" && -f "$process_data_marker" && "$dataset_ready" == "1" ]]; then
		log "SKIP_PROCESS_DATA=1 and completed dataset marker exists; skipping ns-process-data"
	else
		rm -rf "$dataset_images_dir" "${dataset_dir}/images_2" "${dataset_dir}/images_4" "${dataset_dir}/images_8"
		log "Creating Nerfstudio dataset (skip COLMAP; reuse existing model)"
		# Note: `ns-process-data images` supports `--skip-colmap` and `--colmap-model-path`.
		local t0=$SECONDS
		local ns_process_args=()
		if [[ -n "${NS_PROCESS_ARGS:-}" ]]; then
			read -r -a ns_process_args <<<"${NS_PROCESS_ARGS}"
		fi
		if ns_process_data images \
			--data "$images_dir" \
			--output-dir "$dataset_dir" \
			--skip-colmap \
			--colmap-model-path "$dataset_colmap_model_dir_rel" \
				"${ns_process_args[@]}" 2>&1 | tee "${logs_dir%/}/ns-process-data.log"; then
			:
		else
			local ns_process_status=${PIPESTATUS[0]}
			report_failure_context "ns-process-data" "$ns_process_status" "$logs_dir"
			return "$ns_process_status"
		fi
		timing_log "ns_process_data" "$((SECONDS - t0))"
	fi

	if [[ "${REPAIR_NERFSTUDIO_CACHE:-0}" == "1" ]]; then
		log "Repairing Nerfstudio cache from processed base images"
		repair_nerfstudio_cache "$dataset_dir"
	fi

	local validation_output
	local validation_attempt=1
	local validation_max_attempts=10
	local validation_delay_seconds=2
	local xtrace_enabled=0
	case $- in
		*x*) xtrace_enabled=1 ;;
	esac
	while true; do
		if [[ "$xtrace_enabled" == "1" ]]; then
			set +x
		fi
		if validation_output="$(validate_nerfstudio_dataset "$dataset_dir" 2>&1)"; then
			if [[ "$xtrace_enabled" == "1" ]]; then
				set -x
			fi
			break
		fi
		if [[ "$xtrace_enabled" == "1" ]]; then
			set -x
		fi
		if [[ "$validation_attempt" -ge "$validation_max_attempts" ]]; then
			break
		fi
		log "Nerfstudio dataset validation failed on attempt ${validation_attempt}/${validation_max_attempts}; retrying in ${validation_delay_seconds}s"
		sleep "$validation_delay_seconds"
		validation_attempt=$((validation_attempt + 1))
	done
	if [[ -n "$validation_output" ]]; then
		report_failure_context "Nerfstudio dataset validation" 1 "$logs_dir" "$validation_output"
		log "Nerfstudio dataset validation failed; preserving incomplete cache for diagnosis"
		die "Nerfstudio dataset incomplete after preprocessing; rerun required"
	fi
	touch "$process_data_marker"

	local ns_method="${NS_METHOD:-splatfacto}"
	local output_root="${NS_OUTPUT_ROOT:-/work/out}"
	local output_dir="${NS_OUTPUT_DIR:-${output_root%/}/nerfstudio}"
	mkdir -p "$output_dir"

	export CHECKPOINT_UPLOAD_DIR="$output_dir"
	start_checkpoint_loop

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
		# Nerfstudio CLI flag names have changed across versions. Detect supported options.
		# We intentionally probe help output once to keep the runtime behavior compatible.
		local help_out
		help_out="$(ns_train "$ns_method" --help 2>&1 || true)"

		if echo "$help_out" | grep -q -- "--steps-per-save"; then
			checkpoint_args+=("--steps-per-save" "$checkpoint_interval")
			if echo "$help_out" | grep -q -- "--max-num-checkpoints"; then
				checkpoint_args+=("--max-num-checkpoints" "$max_checkpoints")
			elif echo "$help_out" | grep -q -- "--logging.max-num-checkpoints"; then
				checkpoint_args+=("--logging.max-num-checkpoints" "$max_checkpoints")
			fi
		elif echo "$help_out" | grep -q -- "--logging.steps-per-save"; then
			checkpoint_args+=("--logging.steps-per-save" "$checkpoint_interval")
			if echo "$help_out" | grep -q -- "--logging.max-num-checkpoints"; then
				checkpoint_args+=("--logging.max-num-checkpoints" "$max_checkpoints")
			fi
		else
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
	t0=$SECONDS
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
	start_checkpoint_loop

	local images_dir="${IMAGES_DIR:-}"
	if [[ -z "$images_dir" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			images_dir="/work/input/${RUN_ID}/images"
		else
			images_dir="/work/input/images"
		fi
	fi
	local images_dir_persist="$images_dir"
	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		local scratch_root="/scratch/${RUN_ID:-train}"
		local scratch_images="${scratch_root%/}/images"
		mkdir -p "$scratch_images"
		log "Copying images to local scratch: ${images_dir_persist} -> ${scratch_images}"
		rsync -a --delete "${images_dir_persist%/}/" "${scratch_images%/}/"
		images_dir="$scratch_images"
	fi
	local colmap_root="${COLMAP_OUTPUT_DIR:-}"
	if [[ -z "$colmap_root" ]]; then
		local parent
		parent="$(dirname "${images_dir%/}")"
		colmap_root="${parent%/}/colmap"
	fi

	local db_path="${COLMAP_DB_PATH:-${colmap_root%/}/database.db}"
	local sparse_root="${COLMAP_SPARSE_ROOT:-${colmap_root%/}/sparse}"
	if [[ -z "${COLMAP_DB_PATH:-}" && ! -f "$db_path" && -f "/work/colmap/database.db" ]]; then
		db_path="/work/colmap/database.db"
	fi
	if [[ -z "${COLMAP_SPARSE_ROOT:-}" && ! -d "$sparse_root" && -d "/work/colmap/sparse" ]]; then
		sparse_root="/work/colmap/sparse"
	fi

	[[ -f "$db_path" ]] || die "COLMAP database not found: ${db_path}"
	[[ -d "$sparse_root" ]] || die "COLMAP sparse root not found: ${sparse_root}"

	local model_dir
	model_dir="$(find_first_colmap_model_dir "$sparse_root")"
	[[ -n "$model_dir" ]] || die "No COLMAP model directory found under ${sparse_root}"

	log "Found COLMAP model: ${model_dir}"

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
