#!/usr/bin/env bash

# Purpose: Resolve COLMAP reconstruction policy and execute its ordered reconstruction phases.
# Usage: Source pipeline_common.sh and colmap_output_helpers.sh before this file, then call
#   run_colmap_reconstruction from the public COLMAP pipeline root.
# Environment: COLMAP_PRESET, COLMAP_CONFIG_PATH, COLMAP_MATCHING, COLMAP_SFM_MODE, COLMAP_IMAGE, COLMAP_CAMERA_PARAMS,
#   and RUN_UNDISTORT select preset, runtime strategy, provenance, and optional dense output.
#   COLMAP_MAPPER_FIX_INTRINSICS defaults to 1 for calibrated rigs and 0 otherwise.
#   An explicit 0 retains native camera-refinement defaults.
#   COLMAP_FEATURE_CHECKPOINT_PATH and COLMAP_EXPECTED_IMAGE_COUNT enable the durable feature handoff.
# Inputs/outputs: Reads one YAML preset, image tree, and database path; writes sparse and optional
#   dense COLMAP artifacts plus phase logs under /work/logs.
# Side effects: Detects the allocated NVIDIA device, invokes COLMAP reconstruction commands,
#   copies the global-mode database, records timings, and may checkpoint after each phase.
# Exit behavior: Exits through pipeline_common.sh's die helper for invalid settings or missing
#   models and propagates required COLMAP command failures through the caller's pipefail mode.

# configure_colmap_reconstruction decodes one preset and resolves runtime overrides in one pass.
# Results:
#   COLMAP_RECONSTRUCTION_MATCHING: sequential or exhaustive matching command family.
#   COLMAP_RECONSTRUCTION_SFM_MODE: incremental or global mapping command family.
#   COLMAP_RECONSTRUCTION_*: validated camera, SIFT, GPU, and thread settings for execution.
configure_colmap_reconstruction() {
	require COLMAP_PRESET
	if [[ -n "${COLMAP_FEATURE_CHECKPOINT_PATH:-}" || -n "${COLMAP_EXPECTED_IMAGE_COUNT:-}" ]]; then
		require COLMAP_FEATURE_CHECKPOINT_PATH
		[[ "${COLMAP_EXPECTED_IMAGE_COUNT:-}" =~ ^[1-9][0-9]*$ ]] ||
			die "COLMAP_EXPECTED_IMAGE_COUNT must be a positive integer"
	fi
	case "${COLMAP_MAPPER_FIX_INTRINSICS:-}" in
	"" | 0 | 1) ;;
	*) die "COLMAP_MAPPER_FIX_INTRINSICS must be 0 or 1" ;;
	esac

	local config="${COLMAP_CONFIG_PATH:-/opt/splat/configs/colmap.yaml}"
	[[ -f "$config" ]] || die "COLMAP config missing: ${config}"

	local preset_output
	preset_output="$(
		python3 - "$config" "$COLMAP_PRESET" <<'PY'
import sys
from pathlib import Path

import yaml


config_path = Path(sys.argv[1])
preset_name = sys.argv[2]
with config_path.open("r", encoding="utf-8") as file_handle:
    config = yaml.safe_load(file_handle)

presets = (config or {}).get("presets", {})
if preset_name not in presets:
    available = ", ".join(sorted(presets))
    raise SystemExit(f"Unknown COLMAP_PRESET '{preset_name}'. Available: {available}")

preset = presets[preset_name]
values = (
    preset["matching"],
    preset.get("sift_max_image_size", 3200),
    preset.get("sift_max_num_features", 8192),
    preset.get("sift_max_num_matches", 32768),
    str(bool(preset.get("single_camera", True))).lower(),
    preset.get("camera_model", "OPENCV"),
    1 if bool(preset.get("sift_use_gpu", False)) else 0,
    1 if bool(preset.get("match_use_gpu", False)) else 0,
    int(preset.get("sift_num_threads", 1)),
    int(preset.get("match_num_threads", 1)),
    str(bool(preset.get("single_camera_per_folder", False))).lower(),
    str(bool(preset.get("guided_matching", False))).lower(),
    int(preset.get("sequential_overlap", 10)),
)
for value in values:
    text = str(value)
    if "\n" in text or "\r" in text:
        raise SystemExit("COLMAP preset values must be single-line scalars")
    print(text)
PY
	)"

	local -a preset_values=()
	local preset_value
	while IFS= read -r preset_value; do
		preset_values+=("$preset_value")
	done <<<"$preset_output"
	if [[ "${#preset_values[@]}" -ne 13 ]]; then
		die "COLMAP preset decoder returned ${#preset_values[@]} values; expected 13"
	fi

	COLMAP_RECONSTRUCTION_MATCHING="${preset_values[0]}"
	COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE="${preset_values[1]}"
	COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_FEATURES="${preset_values[2]}"
	COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES="${preset_values[3]}"
	COLMAP_RECONSTRUCTION_SINGLE_CAMERA="${preset_values[4]}"
	COLMAP_RECONSTRUCTION_CAMERA_MODEL="${preset_values[5]}"
	COLMAP_RECONSTRUCTION_SIFT_USE_GPU="${preset_values[6]}"
	COLMAP_RECONSTRUCTION_MATCH_USE_GPU="${preset_values[7]}"
	COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS="${preset_values[8]}"
	COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS="${preset_values[9]}"
	COLMAP_RECONSTRUCTION_CAMERA_PER_FOLDER="${preset_values[10]}"
	COLMAP_RECONSTRUCTION_GUIDED_MATCHING="${preset_values[11]}"
	COLMAP_RECONSTRUCTION_SEQUENTIAL_OVERLAP="${preset_values[12]}"

	# COLMAP 4 moved common extraction and matching settings out of the SIFT groups.
	# Detect the actual native CLI so pinned COLMAP 3 images remain usable.
	local feature_help matching_help
	feature_help="$(colmap feature_extractor -h 2>&1)"
	matching_help="$(colmap sequential_matcher -h 2>&1)"
	COLMAP_RECONSTRUCTION_EXTRACTION_PREFIX="SiftExtraction"
	COLMAP_RECONSTRUCTION_MATCHING_PREFIX="SiftMatching"
	if [[ "$feature_help" == *"FeatureExtraction.use_gpu"* ]]; then
		COLMAP_RECONSTRUCTION_EXTRACTION_PREFIX="FeatureExtraction"
	fi
	if [[ "$matching_help" == *"FeatureMatching.use_gpu"* ]]; then
		COLMAP_RECONSTRUCTION_MATCHING_PREFIX="FeatureMatching"
	fi

	local matching_override="${COLMAP_MATCHING:-}"
	if [[ -n "$matching_override" ]]; then
		COLMAP_RECONSTRUCTION_MATCHING="$matching_override"
	fi
	case "$COLMAP_RECONSTRUCTION_MATCHING" in
	sequential | exhaustive) ;;
	*)
		die "Unknown COLMAP_MATCHING: ${COLMAP_RECONSTRUCTION_MATCHING} (expected 'sequential' or 'exhaustive')"
		;;
	esac

	COLMAP_RECONSTRUCTION_SFM_MODE="${COLMAP_SFM_MODE:-incremental}"
	case "$COLMAP_RECONSTRUCTION_SFM_MODE" in
	incremental | global) ;;
	*)
		die "Unknown COLMAP_SFM_MODE: ${COLMAP_RECONSTRUCTION_SFM_MODE} (expected 'incremental' or 'global')"
		;;
	esac

	if [[ "$COLMAP_RECONSTRUCTION_SIFT_USE_GPU" == "1" || "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" == "1" ]]; then
		# Kubernetes GPU allocation exposes one of these NVIDIA device markers. Presets default to
		# GPU acceleration, but a CPU-only pod must not pass unusable GPU flags to COLMAP.
		if [[ "${COLMAP_GPU_COUNT:-auto}" == "0" ]] || [[ ! -e /dev/nvidiactl && ! -e /dev/nvidia0 ]]; then
			log "No allocated NVIDIA GPU; forcing feature extraction and matching use_gpu=0"
			COLMAP_RECONSTRUCTION_SIFT_USE_GPU=0
			COLMAP_RECONSTRUCTION_MATCH_USE_GPU=0
		else
			log "NVIDIA device detected; keeping SiftExtraction/SiftMatching GPU flags"
		fi
	fi

	local colmap_version
	colmap_version="$(colmap --version 2>/dev/null | head -n 1 || true)"
	if [[ -z "$colmap_version" ]]; then
		colmap_version="unknown"
	fi
	log "COLMAP image: ${COLMAP_IMAGE:-unknown}"
	log "COLMAP config: ${config} preset: ${COLMAP_PRESET} matching: ${COLMAP_RECONSTRUCTION_MATCHING} sfm_mode: ${COLMAP_RECONSTRUCTION_SFM_MODE}"
	log "COLMAP version: ${colmap_version}"

	# These globals are the explicit sourced-library result contract consumed below.
	: "${COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE}"
}

# run_colmap_feature_extraction runs the calibrated extraction phase after preset resolution.
# Args: $1 database path, $2 image directory. Camera parameters use source image pixels.
run_colmap_feature_extraction() {
	local db="$1"
	local images_dir="$2"
	local checkpoint="${COLMAP_FEATURE_CHECKPOINT_PATH:-}"
	if [[ -n "$checkpoint" ]]; then
		local candidate
		for candidate in "$checkpoint" "$checkpoint.pending"; do
			[[ ! -e "$candidate" && ! -L "$candidate" ]] ||
				die "Feature checkpoint already exists: $candidate"
		done
	fi
	mkdir -p "$(dirname "$db")" "${WORK_DIR:-/work}/logs"
	log "Running COLMAP feature extraction"
	local t0=$SECONDS
	local camera_args=()
	if [[ -n "${COLMAP_CAMERA_PARAMS:-}" ]]; then
		camera_args=(--ImageReader.camera_params "$COLMAP_CAMERA_PARAMS")
	fi
	if [[ -n "${COLMAP_MASK_PATH:-}" ]]; then
		[[ -d "$COLMAP_MASK_PATH" ]] || die "COLMAP mask directory missing: $COLMAP_MASK_PATH"
		camera_args+=(--ImageReader.mask_path "$COLMAP_MASK_PATH")
	fi
	colmap feature_extractor \
		${camera_args[@]+"${camera_args[@]}"} \
		--database_path "$db" \
		--image_path "$images_dir" \
		--ImageReader.single_camera "$COLMAP_RECONSTRUCTION_SINGLE_CAMERA" \
		--ImageReader.camera_model "$COLMAP_RECONSTRUCTION_CAMERA_MODEL" \
		--ImageReader.single_camera_per_folder "$COLMAP_RECONSTRUCTION_CAMERA_PER_FOLDER" \
		"--${COLMAP_RECONSTRUCTION_EXTRACTION_PREFIX}.use_gpu" "$COLMAP_RECONSTRUCTION_SIFT_USE_GPU" \
		"--${COLMAP_RECONSTRUCTION_EXTRACTION_PREFIX}.num_threads" "$COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS" \
		"--${COLMAP_RECONSTRUCTION_EXTRACTION_PREFIX}.max_image_size" "$COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE" \
		--SiftExtraction.max_num_features "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_FEATURES" \
		2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_feature_extractor.log"
	timing_log "colmap_feature_extractor" "$((SECONDS - t0))"
	if [[ -n "$checkpoint" ]]; then
		python3 -m splat.scripts.colmap_feature_checkpoint \
			"$db" "$checkpoint" "$COLMAP_EXPECTED_IMAGE_COUNT" ||
			die "Cannot publish feature checkpoint: $checkpoint"
	fi
	maybe_checkpoint_after_phase "colmap_feature_extractor"
}

# run_colmap_reconstruction executes feature extraction, matching, mapping, and optional
# undistortion against one prepared image tree.
# Args:
#   $1: COLMAP database path.
#   $2: prepared image directory.
#   $3: COLMAP output root.
run_colmap_reconstruction() {
	local db="$1"
	local images_dir="$2"
	local colmap_root="$3"

	configure_colmap_reconstruction
	mkdir -p "$colmap_root"

	run_colmap_feature_extraction "$db" "$images_dir"
	run_colmap_matching "$db"
	run_colmap_mapping "$db" "$images_dir" "$colmap_root"
}

# Run matching and optional pair import after preset resolution.
run_colmap_matching() {
	local db="$1"
	mkdir -p "${WORK_DIR:-/work}/logs"
	local t0
	if [[ -n "${COLMAP_RIG_CONFIG:-}" ]]; then
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "Calibrated panorama rigs require incremental mapping"
		[[ -s "$COLMAP_RIG_CONFIG" ]] || die "COLMAP rig configuration missing: $COLMAP_RIG_CONFIG"
		colmap rig_configurator --database_path "$db" --rig_config_path "$COLMAP_RIG_CONFIG" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_rig_configurator.log" || return
	fi
	case "$COLMAP_RECONSTRUCTION_MATCHING" in
	sequential)
		log "Running COLMAP sequential matching"
		t0=$SECONDS
		colmap sequential_matcher \
			--SequentialMatching.overlap "$COLMAP_RECONSTRUCTION_SEQUENTIAL_OVERLAP" \
			--database_path "$db" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.use_gpu" "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.num_threads" "$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.max_num_matches" "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.guided_matching" "$COLMAP_RECONSTRUCTION_GUIDED_MATCHING" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_sequential_matcher.log" || return
		_check_colmap_matching_log "${WORK_DIR:-/work}/logs/colmap_sequential_matcher.log"
		timing_log "colmap_sequential_matcher" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_sequential_matcher"
		;;
	exhaustive)
		log "Running COLMAP exhaustive matching"
		t0=$SECONDS
		colmap exhaustive_matcher \
			--database_path "$db" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.use_gpu" "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.num_threads" "$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.max_num_matches" "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" \
			"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.guided_matching" "$COLMAP_RECONSTRUCTION_GUIDED_MATCHING" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_exhaustive_matcher.log" || return
		_check_colmap_matching_log "${WORK_DIR:-/work}/logs/colmap_exhaustive_matcher.log"
		timing_log "colmap_exhaustive_matcher" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_exhaustive_matcher"
		;;
	esac
	if [[ -n "${COLMAP_EXTRA_PAIRS:-}" ]]; then
		_run_colmap_pair_matching "$db" "$COLMAP_EXTRA_PAIRS"
	fi

}

# run_colmap_pair_matching adds supplied links using existing cached features.
# The full reconstruction path already has resolved policy and calls the private owner.
run_colmap_pair_matching() {
	configure_colmap_reconstruction
	_run_colmap_pair_matching "$1" "$2"
}

# Native matching can report initialization failure while returning a zero exit status.
_check_colmap_matching_log() {
	# Split workers check the preserved database and these logs together.
	if [[ "${COLMAP_DEFER_MATCH_VALIDATION:-0}" == "1" ]]; then
		return 0
	fi
	if grep -Eq 'Failed to create feature matcher|Not enough GPU memory to match' "$1"; then
		die "COLMAP feature matcher failed; retain cached features and adjust matching limits"
	fi
}

_run_colmap_pair_matching() {
	local db="$1"
	local pairs="$2"
	mkdir -p "${WORK_DIR:-/work}/logs"
	[[ -s "$pairs" ]] || die "COLMAP extra pair list missing: $pairs"
	log "Matching additional proposed loop and cross-source pairs"
	local t0=$SECONDS
	colmap matches_importer \
		--database_path "$db" --match_list_path "$pairs" --match_type pairs \
		"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.use_gpu" "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" \
		"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.num_threads" "$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS" \
		"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.max_num_matches" "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" \
		"--${COLMAP_RECONSTRUCTION_MATCHING_PREFIX}.guided_matching" "$COLMAP_RECONSTRUCTION_GUIDED_MATCHING" \
		2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_extra_pairs.log" || return
	_check_colmap_matching_log "${WORK_DIR:-/work}/logs/colmap_extra_pairs.log"
	timing_log "colmap_extra_pairs" "$((SECONDS - t0))"
	maybe_checkpoint_after_phase "colmap_extra_pairs"
}

# _run_colmap_gpu_mapper stops immediately if Ceres reports a CPU fallback.
# Periodic snapshots remain available for a later CPU allocation.
_run_colmap_gpu_mapper() {
	local logfile="$1"
	shift
	local fallback=0
	local line
	local mapper_fd
	local status_file
	status_file="$(mktemp "${logfile}.status.XXXXXX")"
	: >"$logfile"
	# Read the mapper output through a pipe, not a named FIFO. On macOS a FIFO open can wait
	# forever when the writer opens, writes, and stops before the reader wakes.
	# Under load bash 5.2 can reap the process substitution before `wait` asks for it, and
	# `wait` then returns 255. So the substitution runs the mapper as its own job, passes TERM
	# on to it, and writes its status to a file. The pipe reaches end of file only after the
	# substitution exits, so the file is complete when the loop ends.
	exec {mapper_fd}< <(
		trap 'kill -TERM "${mapper:-}" 2>/dev/null; exit 143' TERM
		colmap mapper "$@" 2>&1 &
		mapper=$!
		mapper_status=0
		wait "$mapper" || mapper_status=$?
		printf '%s\n' "$mapper_status" >"$status_file"
	)
	local substitution_pid=$!
	while IFS= read -r line <&"$mapper_fd"; do
		printf '%s\n' "$line"
		printf '%s\n' "$line" >>"$logfile"
		case "$line" in
		*"Falling back to CPU"* | *"falling back to CPU"* | *"retrying with CPU"* | *"GPU bundle adjustment failed"*)
			fallback=1
			kill -TERM "$substitution_pid" 2>/dev/null || true
			break
			;;
		esac
	done
	exec {mapper_fd}<&-
	if [[ "$fallback" == "1" ]]; then
		rm -f "$status_file"
		die "GPU mapping used a CPU fallback; retain snapshots and resume with a CPU allocation"
	fi
	local status
	status="$(<"$status_file")"
	rm -f "$status_file"
	[[ "$status" =~ ^[0-9]+$ ]] || die "The GPU mapper stopped without an exit status"
	return "$status"
}

# _run_colmap_timed_mapper stops the CPU mapper at COLMAP_MAPPER_TIMEOUT_SECONDS, counted from
# the start of this shell, so staging uses the same budget. After a stop the handoff module
# copies the best snapshot to COLMAP_MAPPING_HANDOFF and returns 4.
_run_colmap_timed_mapper() {
	local logfile="$1"
	local snapshots="$2"
	shift 2
	[[ "$COLMAP_MAPPER_TIMEOUT_SECONDS" =~ ^[1-9][0-9]*$ ]] || die "COLMAP_MAPPER_TIMEOUT_SECONDS must be a positive integer"
	[[ -n "${COLMAP_MAPPING_HANDOFF:-}" ]] || die "A timed mapper requires COLMAP_MAPPING_HANDOFF"
	[[ "${COLMAP_SNAPSHOT_FRAMES_FREQ:-0}" != "0" ]] || die "A timed mapper requires COLMAP_SNAPSHOT_FRAMES_FREQ"
	local remaining=$((COLMAP_MAPPER_TIMEOUT_SECONDS - SECONDS))
	((remaining > 0)) || die "Staging used the whole mapper budget of ${COLMAP_MAPPER_TIMEOUT_SECONDS} s"
	local handoff=(run --timeout "$remaining" --snapshots "$snapshots" --handoff "$COLMAP_MAPPING_HANDOFF")
	if [[ -n "${COLMAP_MAPPER_INPUT_PATH:-}" ]]; then handoff+=(--input "$COLMAP_MAPPER_INPUT_PATH"); fi
	log "Running COLMAP mapper for at most ${remaining} s"
	python3 -m splat.scripts.colmap_mapping_handoff "${handoff[@]}" -- colmap mapper "$@" 2>&1 | tee "$logfile"
}

# number_resumed_colmap_model moves the one model that a resumed COLMAP 4 mapper writes into its
# output root to the folder 0, where a new mapper writes its first model.
number_resumed_colmap_model() {
	local sparse="$1"
	[[ -e "$sparse/images.bin" ]] || return 0
	mkdir "$sparse/0"
	local file
	for file in "$sparse"/*; do
		[[ ! -f "$file" ]] || mv -- "$file" "$sparse/0/"
	done
}

# run_colmap_mapping resumes mapping from a matched database without repeating earlier phases.
# GPU mapping requires an explicit allocation and the compiled CUDA/cuDSS capability probe.
# Optional input models and periodic snapshots preserve work across stage allocations.
run_colmap_mapping() {
	local db="$1"
	local images_dir="$2"
	local colmap_root="$3"
	local sparse="${colmap_root%/}/sparse"
	configure_colmap_reconstruction
	local mapper_args=()
	local use_gpu="${COLMAP_MAPPER_USE_GPU:-0}"
	case "$use_gpu" in
	0 | 1) ;;
	*) die "COLMAP_MAPPER_USE_GPU must be 0 or 1" ;;
	esac
	if [[ "$use_gpu" == "1" ]]; then
		[[ "${COLMAP_GPU_COUNT:-0}" =~ ^[1-9][0-9]*$ ]] || die "GPU mapping requires COLMAP_GPU_COUNT greater than zero"
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "GPU mapping is qualified only for incremental mode"
		command -v gpu_solver_capabilities >/dev/null || die "GPU solver capability probe is missing from this image"
		gpu_solver_capabilities || die "Ceres CUDA and cuDSS support is required for GPU mapping"
	fi
	if [[ -n "${COLMAP_RIG_CONFIG:-}" ]]; then
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "Calibrated panorama rigs require incremental mapping"
		mapper_args+=(--Mapper.ba_refine_sensor_from_rig 0)
	fi
	local fixed_intrinsics_default=0
	if [[ -n "${COLMAP_RIG_CONFIG:-}" ]]; then fixed_intrinsics_default=1; fi
	if [[ "${COLMAP_MAPPER_FIX_INTRINSICS:-$fixed_intrinsics_default}" == "1" ]]; then
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "Fixed camera intrinsics require incremental mapping"
		mapper_args+=(--Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_principal_point 0 --Mapper.ba_refine_extra_params 0)
	fi
	if [[ -n "${COLMAP_MAPPER_INPUT_PATH:-}" ]]; then
		[[ -d "$COLMAP_MAPPER_INPUT_PATH" ]] || die "COLMAP input model directory is missing: $COLMAP_MAPPER_INPUT_PATH"
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "Input model resume requires incremental mode"
		mapper_args+=(--input_path "$COLMAP_MAPPER_INPUT_PATH")
	fi
	if [[ -n "${COLMAP_MAPPER_IMAGE_LIST:-}" ]]; then
		[[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "incremental" ]] || die "Image selection requires incremental mapping"
		[[ -f "$COLMAP_MAPPER_IMAGE_LIST" && -s "$COLMAP_MAPPER_IMAGE_LIST" ]] &&
			grep -q '[^[:space:]]' "$COLMAP_MAPPER_IMAGE_LIST" || die "COLMAP image list is missing or empty: $COLMAP_MAPPER_IMAGE_LIST"
		mapper_args+=(--Mapper.image_list_path "$COLMAP_MAPPER_IMAGE_LIST")
	fi
	if [[ -n "${COLMAP_MAPPER_NUM_THREADS:-}" ]]; then
		[[ "$COLMAP_MAPPER_NUM_THREADS" =~ ^[1-9][0-9]*$ ]] || die "COLMAP_MAPPER_NUM_THREADS must be a positive integer"
		mapper_args+=(--Mapper.num_threads "$COLMAP_MAPPER_NUM_THREADS")
	fi
	local snapshots="${COLMAP_SNAPSHOT_PATH:-${colmap_root%/}/snapshots}"
	if [[ "${COLMAP_SNAPSHOT_FRAMES_FREQ:-0}" != "0" ]]; then
		[[ "$COLMAP_SNAPSHOT_FRAMES_FREQ" =~ ^[1-9][0-9]*$ ]] || die "COLMAP_SNAPSHOT_FRAMES_FREQ must be a nonnegative integer"
		mkdir -p "$snapshots"
		mapper_args+=(--Mapper.snapshot_path "$snapshots" --Mapper.snapshot_frames_freq "$COLMAP_SNAPSHOT_FRAMES_FREQ")
	fi
	local t0
	mkdir -p "${WORK_DIR:-/work}/logs" "$sparse"
	if [[ "$COLMAP_RECONSTRUCTION_SFM_MODE" == "global" ]]; then
		local global_db="${colmap_root%/}/database_global.db"
		cp "$db" "$global_db"

		log "Running COLMAP view graph calibration"
		t0=$SECONDS
		colmap view_graph_calibrator \
			--database_path "$global_db" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_view_graph_calibrator.log"
		timing_log "colmap_view_graph_calibrator" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_view_graph_calibrator"

		log "Running COLMAP global mapper"
		t0=$SECONDS
		colmap global_mapper \
			--database_path "$global_db" \
			--image_path "$images_dir" \
			--output_path "$sparse" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_global_mapper.log"
		timing_log "colmap_global_mapper" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_global_mapper"
	else
		log "Running COLMAP mapper"
		t0=$SECONDS
		local mapper_help
		mapper_help="$(colmap mapper -h 2>&1)"
		if [[ "$mapper_help" == *"Mapper.ba_use_gpu"* ]]; then
			mapper_args+=(--Mapper.ba_use_gpu "$use_gpu")
		elif [[ "$use_gpu" == "1" ]]; then
			die "This COLMAP mapper does not support GPU bundle adjustment"
		fi
		mapper_args+=(--database_path "$db" --image_path "$images_dir" --output_path "$sparse")
		if [[ "$use_gpu" == "1" ]]; then
			_run_colmap_gpu_mapper "${WORK_DIR:-/work}/logs/colmap_mapper.log" "${mapper_args[@]}"
		elif [[ -n "${COLMAP_MAPPER_TIMEOUT_SECONDS:-}" ]]; then
			_run_colmap_timed_mapper "${WORK_DIR:-/work}/logs/colmap_mapper.log" "$snapshots" "${mapper_args[@]}"
		else
			colmap mapper "${mapper_args[@]}" \
				2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_mapper.log"
		fi
		timing_log "colmap_mapper" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_mapper"
	fi

	if [[ "${RUN_UNDISTORT:-0}" == "1" ]]; then
		local dense="${colmap_root%/}/dense"
		mkdir -p "$dense"

		local model_dir
		model_dir="$(find_first_colmap_model_dir "$sparse")"
		[[ -n "$model_dir" ]] || die "No sparse model output found under ${sparse}"

		log "Running COLMAP image undistorter"
		t0=$SECONDS
		colmap image_undistorter \
			--image_path "$images_dir" \
			--input_path "$model_dir" \
			--output_path "$dense" \
			--output_type COLMAP \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_undistorter.log"
		timing_log "colmap_undistorter" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_undistorter"
	fi
}
