#!/usr/bin/env bash

# Purpose: Resolve COLMAP reconstruction policy and execute its ordered reconstruction phases.
# Usage: Source pipeline_common.sh and colmap_output_helpers.sh before this file, then call
#   run_colmap_reconstruction from the public COLMAP pipeline root.
# Environment: COLMAP_PRESET, COLMAP_CONFIG_PATH, COLMAP_MATCHING, COLMAP_SFM_MODE, COLMAP_IMAGE,
#   and RUN_UNDISTORT select preset, runtime strategy, provenance, and optional dense output.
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

	local config="${COLMAP_CONFIG_PATH:-/opt/splat/configs/colmap.yaml}"
	[[ -f "$config" ]] || die "COLMAP config missing: ${config}"

	local preset_output
	preset_output="$(python3 - "$config" "$COLMAP_PRESET" <<'PY'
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
	if [[ "${#preset_values[@]}" -ne 10 ]]; then
		die "COLMAP preset decoder returned ${#preset_values[@]} values; expected 10"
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
		if [[ ! -e /dev/nvidiactl && ! -e /dev/nvidia0 && ! -e /proc/driver/nvidia/version ]]; then
			log "No NVIDIA device detected; forcing SiftExtraction/SiftMatching use_gpu=0"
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
	local sparse="${colmap_root%/}/sparse"

	configure_colmap_reconstruction
	mkdir -p "$colmap_root"

	log "Running COLMAP feature extraction"
	local t0=$SECONDS
	colmap feature_extractor \
		--database_path "$db" \
		--image_path "$images_dir" \
		--ImageReader.single_camera "$COLMAP_RECONSTRUCTION_SINGLE_CAMERA" \
		--ImageReader.camera_model "$COLMAP_RECONSTRUCTION_CAMERA_MODEL" \
		--SiftExtraction.use_gpu "$COLMAP_RECONSTRUCTION_SIFT_USE_GPU" \
		--SiftExtraction.num_threads "$COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS" \
		--SiftExtraction.max_image_size "$COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE" \
		--SiftExtraction.max_num_features "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_FEATURES" \
		2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_feature_extractor.log"
	timing_log "colmap_feature_extractor" "$((SECONDS - t0))"
	maybe_checkpoint_after_phase "colmap_feature_extractor"

	case "$COLMAP_RECONSTRUCTION_MATCHING" in
		sequential)
			log "Running COLMAP sequential matching"
			t0=$SECONDS
			colmap sequential_matcher \
				--database_path "$db" \
				--SiftMatching.use_gpu "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" \
				--SiftMatching.num_threads "$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS" \
				--SiftMatching.max_num_matches "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" \
				2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_sequential_matcher.log"
			timing_log "colmap_sequential_matcher" "$((SECONDS - t0))"
			maybe_checkpoint_after_phase "colmap_sequential_matcher"
			;;
		exhaustive)
			log "Running COLMAP exhaustive matching"
			t0=$SECONDS
			colmap exhaustive_matcher \
				--database_path "$db" \
				--SiftMatching.use_gpu "$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" \
				--SiftMatching.num_threads "$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS" \
				--SiftMatching.max_num_matches "$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" \
				2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_exhaustive_matcher.log"
			timing_log "colmap_exhaustive_matcher" "$((SECONDS - t0))"
			maybe_checkpoint_after_phase "colmap_exhaustive_matcher"
			;;
	esac

	mkdir -p "$sparse"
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
		colmap mapper \
			--database_path "$db" \
			--image_path "$images_dir" \
			--output_path "$sparse" \
			2>&1 | tee "${WORK_DIR:-/work}/logs/colmap_mapper.log"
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
