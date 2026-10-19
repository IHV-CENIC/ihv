#!/usr/bin/env bash

# Purpose: Resolve precomputed COLMAP training inputs and materialize validated Nerfstudio data.
# Usage: Source pipeline_common.sh, nerfstudio_command_helpers.sh, and
#   nerfstudio_output_helpers.sh before invoking these helpers from the trainer entrypoint.
# Environment: IMAGES_DIR, RUN_ID, LOCAL_SCRATCH, COLMAP_*, NS_DATASET_DIR, NS_PROCESS_ARGS,
#   SKIP_PROCESS_DATA, and REPAIR_NERFSTUDIO_CACHE configure input selection and preparation.
# Inputs/outputs: Reads staged images plus a COLMAP database/sparse model, writes a run-scoped
#   processed dataset, and exposes TRAINING_* and NERFSTUDIO_DATASET_DIR result variables.
# Side effects: May stage inputs on scratch, replace the processed image caches, invoke
#   ns-process-data, repair hard-link caches, and write the completion marker.
# Exit behavior: Exits through pipeline_common.sh's die helper for missing inputs or an incomplete
#   dataset and propagates ns-process-data failures after recording focused failure context.

# prepare_nerfstudio_training_inputs resolves and validates the shared image/COLMAP inputs used by
# the standard and custom trainer modes.
# Results:
#   TRAINING_IMAGES_DIR: effective image directory, including optional local scratch staging.
#   TRAINING_INPUT_IMAGES_DIR: original image directory before optional scratch staging.
#   TRAINING_COLMAP_ROOT: effective COLMAP output root.
#   TRAINING_COLMAP_DB_PATH: validated COLMAP database path.
#   TRAINING_COLMAP_SPARSE_ROOT: validated sparse-model root.
#   TRAINING_COLMAP_MODEL_DIR: sparse model with the highest registered-image count.
prepare_nerfstudio_training_inputs() {
	prepare_image_inputs
	TRAINING_IMAGES_DIR="${PIPELINE_IMAGES_DIR}"
	TRAINING_INPUT_IMAGES_DIR="${PIPELINE_INPUT_IMAGES_DIR}"
	TRAINING_COLMAP_ROOT="${COLMAP_OUTPUT_DIR:-}"
	if [[ -z "$TRAINING_COLMAP_ROOT" ]]; then
		local input_parent
		input_parent="$(dirname "${TRAINING_INPUT_IMAGES_DIR%/}")"
		TRAINING_COLMAP_ROOT="${input_parent%/}/colmap"
	fi

	TRAINING_COLMAP_DB_PATH="${COLMAP_DB_PATH:-${TRAINING_COLMAP_ROOT%/}/database.db}"
	TRAINING_COLMAP_SPARSE_ROOT="${COLMAP_SPARSE_ROOT:-${TRAINING_COLMAP_ROOT%/}/sparse}"
	if [[ -z "${COLMAP_DB_PATH:-}" && ! -f "$TRAINING_COLMAP_DB_PATH" && -f "${WORK_DIR:-/work}/colmap/database.db" ]]; then
		TRAINING_COLMAP_DB_PATH="${WORK_DIR:-/work}/colmap/database.db"
	fi
	if [[ -z "${COLMAP_SPARSE_ROOT:-}" && ! -d "$TRAINING_COLMAP_SPARSE_ROOT" && -d "${WORK_DIR:-/work}/colmap/sparse" ]]; then
		TRAINING_COLMAP_SPARSE_ROOT="${WORK_DIR:-/work}/colmap/sparse"
	fi

	[[ -f "$TRAINING_COLMAP_DB_PATH" ]] || die "COLMAP database not found: ${TRAINING_COLMAP_DB_PATH}"
	[[ -d "$TRAINING_COLMAP_SPARSE_ROOT" ]] || die "COLMAP sparse root not found: ${TRAINING_COLMAP_SPARSE_ROOT}"

	TRAINING_COLMAP_MODEL_DIR="$(find_first_colmap_model_dir "$TRAINING_COLMAP_SPARSE_ROOT")"
	[[ -n "$TRAINING_COLMAP_MODEL_DIR" && -d "$TRAINING_COLMAP_MODEL_DIR" ]] ||
		die "No COLMAP model directory found under ${TRAINING_COLMAP_SPARSE_ROOT}"
	log "Found COLMAP model: ${TRAINING_COLMAP_MODEL_DIR}"
	: "${TRAINING_IMAGES_DIR}"
}

# prepare_nerfstudio_dataset materializes and validates one processed dataset from precomputed
# COLMAP outputs.
# Args:
#   $1: effective source image directory
#   $2: selected COLMAP sparse-model directory
#   $3: training log directory
# Results:
#   NERFSTUDIO_DATASET_DIR: processed dataset directory ready for ns-train.
prepare_nerfstudio_dataset() {
	local images_dir="$1"
	local model_dir="$2"
	local logs_dir="$3"
	local dataset_dir="${NS_DATASET_DIR:-${WORK_DIR:-/work}/train/nerfstudio}"
	local dataset_images_dir="${dataset_dir}/images"
	local dataset_colmap_model_dir_rel="colmap/sparse/0"
	local dataset_colmap_model_dir_abs="${dataset_dir}/${dataset_colmap_model_dir_rel}"
	local process_data_marker="${dataset_dir}/.ns_process_data_complete"
	local transforms_path="${dataset_dir%/}/transforms.json"
	local dataset_ready=1
	local required_path

	[[ -d "$images_dir" ]] || die "Images dir not found: ${images_dir}"
	mkdir -p "$dataset_dir" "$dataset_colmap_model_dir_abs"
	rsync -a --delete "${model_dir%/}/" "${dataset_colmap_model_dir_abs%/}/"

	for required_path in \
		"$dataset_images_dir" \
		"${dataset_dir}/images_2" \
		"${dataset_dir}/images_4" \
		"${dataset_dir}/images_8"; do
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
	NERFSTUDIO_DATASET_DIR="$dataset_dir"
	: "${NERFSTUDIO_DATASET_DIR}"
}

# validate_nerfstudio_dataset checks the generated dataset and cache layout before training.
validate_nerfstudio_dataset() {
	local dataset_dir="$1"
	local transforms_path="${dataset_dir%/}/transforms.json"
	[[ -f "$transforms_path" ]] || die "Nerfstudio transforms not found: ${transforms_path}"

	python3 - "$transforms_path" "$dataset_dir" <<'PY'
import json
import sys
from pathlib import Path


transforms_path = Path(sys.argv[1])
dataset_dir = Path(sys.argv[2])
data = json.loads(transforms_path.read_text())
frame_names = [Path(frame["file_path"]).name for frame in data.get("frames", []) if frame.get("file_path")]

if not frame_names:
	raise SystemExit(f"No frame paths found in {transforms_path}")

for subdir_name in ("images", "images_4"):
	subdir = dataset_dir / subdir_name
	if not subdir.is_dir():
		raise SystemExit(f"Missing Nerfstudio cache directory: {subdir}")

	actual_names = {child.name for child in subdir.iterdir() if child.is_file()}
	missing = sorted(set(frame_names) - actual_names)
	if missing:
		raise SystemExit(
			f"{subdir} is missing {len(missing)} frame(s): {', '.join(missing[:5])}"
		)
PY
}

# repair_nerfstudio_cache rebuilds the numbered image cache directories from the primary image set.
repair_nerfstudio_cache() {
	local dataset_dir="$1"

	python3 - "$dataset_dir" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path


dataset_dir = Path(sys.argv[1])
transforms_path = dataset_dir / "transforms.json"
data = json.loads(transforms_path.read_text())
frame_names = [Path(frame["file_path"]).name for frame in data.get("frames", []) if frame.get("file_path")]
source_dir = dataset_dir / "images"

for subdir_name in ("images_2", "images_4", "images_8"):
	subdir = dataset_dir / subdir_name
	if subdir.exists():
		shutil.rmtree(subdir)
	subdir.mkdir(parents=True, exist_ok=True)
	for frame_name in frame_names:
		source_file = source_dir / frame_name
		if not source_file.is_file():
			raise SystemExit(f"Missing source image for cache repair: {source_file}")
		os.link(source_file, subdir / frame_name)
PY
}
