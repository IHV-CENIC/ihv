#!/usr/bin/env bash
set -euo pipefail

# Run the COLMAP stage for a splat pipeline job inside Kubernetes.
#
# High-level flow:
# 1. Optionally pull images or videos from S3 onto the shared PVC.
# 2. Optionally extract frames from videos, then optionally downscale images.
# 3. Preflight-decode every candidate image with ffmpeg and quarantine unreadable files.
# 4. Optionally copy the clean dataset onto node-local scratch for the heavy COLMAP work.
# 5. Run feature extraction, matching, mapping, and optional undistortion.
# 6. Upload artifacts and logs back to S3.
#
# The current checked-in behavior reflects the fixes that made `20260318-ptest5` succeed:
# - stage data on the PVC before local-scratch rsync
# - keep `ffmpeg` out of the `find -print0` stdin stream via `-nostdin`
# - retain unreadable images under a sibling `*_invalid/` tree for postmortem inspection
#
# GPU behavior:
# - The tuning presets (splat/configs/colmap.yaml) can request GPU SIFT extraction/matching.
# - The Job must also request a GPU so Kubernetes lands the pod on a GPU-capable node.
# - As a safety net, if the preset requests GPU but the pod has no NVIDIA devices, the script
#   forces COLMAP's `use_gpu` switches back to `0`.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../splat-trainer/pipeline_common.sh
source "${script_dir}/../splat-trainer/pipeline_common.sh"
# shellcheck source=./colmap_helpers.sh
source "${script_dir}/colmap_helpers.sh"

# main orchestrates the full COLMAP pipeline:
# - optional S3 download
# - optional video frame extraction
# - optional downscale
# - SfM/matching/undistort
# - optional S3 upload/checkpointing

main() {
	trap stop_checkpoint_loop EXIT
	mkdir -p /work/logs

	start_checkpoint_loop

	# COLMAP binaries are linked against Qt; in headless K8s pods we must force an offscreen backend.
	export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"

	# Record environment + key versions into logs for reproducibility.
	write_versions_json "/work/logs/versions.json"

	local images_dir="${IMAGES_DIR:-}"
	if [[ -z "$images_dir" ]]; then
		if [[ -n "${RUN_ID:-}" ]]; then
			images_dir="/work/input/${RUN_ID}/images"
		else
			images_dir="/work/input/images"
		fi
	fi
	local staging_images_dir="$images_dir"
	local colmap_root="${COLMAP_OUTPUT_DIR:-/work/colmap}"
	local colmap_persist_dir="${COLMAP_PERSIST_DIR:-}"
	local db="${colmap_root%/}/database.db"
	local sparse="${colmap_root%/}/sparse"
	local use_local_scratch="0"
	local scratch_root=""
	local scratch_images=""
	local scratch_colmap=""

	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d /scratch ]]; then
		use_local_scratch="1"
		scratch_root="/scratch/${RUN_ID:-colmap}"
		scratch_images="${scratch_root%/}/images"
		scratch_colmap="${scratch_root%/}/colmap"
		mkdir -p "$scratch_images" "$scratch_colmap"
		colmap_root="$scratch_colmap"
		db="${colmap_root%/}/database.db"
		sparse="${colmap_root%/}/sparse"
	fi
	export COLMAP_ROOT="$colmap_root"

	local skip_if_present="${SKIP_SFM_IF_PRESENT:-0}"
	local force_sfm="${FORCE_SFM:-0}"
	if [[ "$force_sfm" == "1" ]]; then
		log "FORCE_SFM=1; clearing existing COLMAP outputs under ${colmap_root}"
		rm -rf "${colmap_root}"
	elif [[ "$skip_if_present" == "1" ]]; then
		local have_model_dir=""
		if [[ -d "$sparse" ]]; then
			have_model_dir="$(find "$sparse" -maxdepth 1 -mindepth 1 -type d | head -n 1 || true)"
		fi

		local have_any_images="0"
		if [[ -d "$images_dir" ]]; then
			if find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) -print -quit | grep -q .; then
				have_any_images="1"
			fi
		fi

		if [[ -f "$db" && -n "$have_model_dir" && "$have_any_images" == "1" ]]; then
			log "SKIP_SFM_IF_PRESENT=1 and COLMAP outputs exist; skipping SfM"
			maybe_upload_s3
			return 0
		fi
	fi

	if [[ "${SKIP_S3_DOWNLOAD:-0}" != "1" ]]; then
		require S3_BUCKET
		# Either S3_PREFIX_IN or S3_PREFIX_IN_SOURCES must be set
		if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
			die "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)"
		fi
		s3_sync_down
	else
		log "Skipping S3 download (SKIP_S3_DOWNLOAD=1)"
	fi

	[[ -d "$staging_images_dir" ]] || mkdir -p "$staging_images_dir"

	# Extract frames from videos if any exist
	if [[ "${EXTRACT_VIDEO_FRAMES:-0}" == "1" ]]; then
		extract_video_frames "$staging_images_dir"
	fi

	# Optional: downscale images in-place (keeps originals under /work/input/images_original
	# if COLMAP_DOWNSCALE_KEEP_ORIGINALS=1).
	if [[ -n "${COLMAP_DOWNSCALE_MAX_DIM:-}" && "${COLMAP_DOWNSCALE_MAX_DIM}" != "0" ]]; then
		downscale_images "$staging_images_dir" "${COLMAP_DOWNSCALE_MAX_DIM}"
	fi

	validate_images "$staging_images_dir"

	if [[ "$use_local_scratch" == "1" ]]; then
		log "Copying images to local scratch: ${staging_images_dir} -> ${scratch_images}"
		rsync -a --delete "${staging_images_dir%/}/" "${scratch_images%/}/"
		images_dir="$scratch_images"
	else
		images_dir="$staging_images_dir"
	fi

	# Verify we have images to process
	local image_count
	image_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" -o -iname "*.jpeg" \) | wc -l)
	if [[ "$image_count" -eq 0 ]]; then
		die "No images found in ${images_dir}. Ensure images are uploaded or video extraction is enabled."
	fi
	log "Processing ${image_count} images from ${images_dir}"

	require COLMAP_PRESET

	local config="${COLMAP_CONFIG_PATH:-/opt/splat/configs/colmap.yaml}"
	[[ -f "$config" ]] || die "COLMAP config missing: ${config}"

	# Parse preset values via Python + PyYAML.
	local preset_json
	preset_json="$(
		python3 - <<'PY'
import json
import os
import sys
import yaml

cfg_path = os.environ.get("COLMAP_CONFIG_PATH", "/opt/splat/configs/colmap.yaml")
preset = os.environ.get("COLMAP_PRESET")

with open(cfg_path, "r", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

presets = (cfg or {}).get("presets", {})
if preset not in presets:
    raise SystemExit(f"Unknown COLMAP_PRESET '{preset}'. Available: {', '.join(sorted(presets.keys()))}")

print(json.dumps(presets[preset]))
PY
	)"

	local matching
	matching="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"])["matching"])')"

	# Optional override to decouple matching strategy from the preset tuning.
	# Allowed: sequential | exhaustive
	local matching_override
	matching_override="${COLMAP_MATCHING:-}"
	if [[ -n "$matching_override" ]]; then
		if [[ "$matching_override" != "sequential" && "$matching_override" != "exhaustive" ]]; then
			die "Unknown COLMAP_MATCHING: ${matching_override} (expected 'sequential' or 'exhaustive')"
		fi
		matching="$matching_override"
	fi

	local sfm_mode="${COLMAP_SFM_MODE:-incremental}"
	case "$sfm_mode" in
		incremental | global)
			;;
		*)
			die "Unknown COLMAP_SFM_MODE: ${sfm_mode} (expected 'incremental' or 'global')"
			;;
	esac

	local colmap_version
	colmap_version="$(colmap --version 2>/dev/null | head -n 1 || true)"
	if [[ -z "$colmap_version" ]]; then
		colmap_version="unknown"
	fi

	log "COLMAP image: ${COLMAP_IMAGE:-unknown}"
	log "COLMAP config: ${config} preset: ${COLMAP_PRESET} matching: ${matching} sfm_mode: ${sfm_mode}"
	log "COLMAP version: ${colmap_version}"

	local sift_max_image_size
	sift_max_image_size="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_image_size", 3200))')"

	local sift_max_num_features
	sift_max_num_features="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_num_features", 8192))')"

	local sift_max_num_matches
	sift_max_num_matches="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("sift_max_num_matches", 32768))')"

	local single_camera
	single_camera="$(P="$preset_json" python3 -c 'import json, os; print(str(json.loads(os.environ["P"]).get("single_camera", True)).lower())')"

	local camera_model
	camera_model="$(P="$preset_json" python3 -c 'import json, os; print(json.loads(os.environ["P"]).get("camera_model", "OPENCV"))')"

	# GPU SIFT extraction/matching.
	#
	# COLMAP expects integer flags for `--SiftExtraction.use_gpu` and `--SiftMatching.use_gpu`
	# (0/1). Our presets expose them as booleans; we translate to 0/1 here.
	#
	# We default presets to GPU-on for speed, but we defensively disable if the pod doesn't
	# actually have an NVIDIA device. This avoids hard failures when a Job lands on a CPU-only
	# node (misconfigured COLMAP_GPU_COUNT / node selector / cluster capacity).
	local sift_use_gpu
	sift_use_gpu="$(P="$preset_json" python3 -c 'import json, os; print(1 if bool(json.loads(os.environ["P"]).get("sift_use_gpu", False)) else 0)')"

	local match_use_gpu
	match_use_gpu="$(P="$preset_json" python3 -c 'import json, os; print(1 if bool(json.loads(os.environ["P"]).get("match_use_gpu", False)) else 0)')"

	if [[ "$sift_use_gpu" == "1" || "$match_use_gpu" == "1" ]]; then
		# Best-effort NVIDIA device detection. When Kubernetes allocates a GPU, the device plugin
		# should mount `/dev/nvidia*` (and usually `/proc/driver/nvidia/version`).
		if [[ ! -e /dev/nvidiactl && ! -e /dev/nvidia0 && ! -e /proc/driver/nvidia/version ]]; then
			log "No NVIDIA device detected; forcing SiftExtraction/SiftMatching use_gpu=0"
			sift_use_gpu=0
			match_use_gpu=0
		else
			log "NVIDIA device detected; keeping SiftExtraction/SiftMatching GPU flags"
		fi
	fi

	# CPU SIFT can consume a lot of RAM per thread; keep defaults conservative.
	local sift_num_threads
	sift_num_threads="$(P="$preset_json" python3 -c 'import json, os; print(int(json.loads(os.environ["P"]).get("sift_num_threads", 1)))')"

	local match_num_threads
	match_num_threads="$(P="$preset_json" python3 -c 'import json, os; print(int(json.loads(os.environ["P"]).get("match_num_threads", 1)))')"

	mkdir -p "${colmap_root}"

	log "Running COLMAP feature extraction"
	local t0=$SECONDS
	colmap feature_extractor \
		--database_path "$db" \
		--image_path "$images_dir" \
		--ImageReader.single_camera "$single_camera" \
		--ImageReader.camera_model "$camera_model" \
		--SiftExtraction.use_gpu "$sift_use_gpu" \
		--SiftExtraction.num_threads "$sift_num_threads" \
		--SiftExtraction.max_image_size "$sift_max_image_size" \
		--SiftExtraction.max_num_features "$sift_max_num_features" \
		2>&1 | tee "/work/logs/colmap_feature_extractor.log"
	timing_log "colmap_feature_extractor" "$((SECONDS - t0))"
	maybe_checkpoint_after_phase "colmap_feature_extractor"

	if [[ "$matching" == "sequential" ]]; then
		log "Running COLMAP sequential matching"
		t0=$SECONDS
		colmap sequential_matcher \
			--database_path "$db" \
			--SiftMatching.use_gpu "$match_use_gpu" \
			--SiftMatching.num_threads "$match_num_threads" \
			--SiftMatching.max_num_matches "$sift_max_num_matches" \
			2>&1 | tee "/work/logs/colmap_sequential_matcher.log"
		timing_log "colmap_sequential_matcher" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_sequential_matcher"
	elif [[ "$matching" == "exhaustive" ]]; then
		log "Running COLMAP exhaustive matching"
		t0=$SECONDS
		colmap exhaustive_matcher \
			--database_path "$db" \
			--SiftMatching.use_gpu "$match_use_gpu" \
			--SiftMatching.num_threads "$match_num_threads" \
			--SiftMatching.max_num_matches "$sift_max_num_matches" \
			2>&1 | tee "/work/logs/colmap_exhaustive_matcher.log"
		timing_log "colmap_exhaustive_matcher" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_exhaustive_matcher"
	else
		die "Unknown matching mode in preset: ${matching}"
	fi

	mkdir -p "$sparse"
	if [[ "$sfm_mode" == "global" ]]; then
		local global_db="${colmap_root%/}/database_global.db"
		cp "$db" "$global_db"

		log "Running COLMAP view graph calibration"
		t0=$SECONDS
		colmap view_graph_calibrator \
			--database_path "$global_db" \
			2>&1 | tee "/work/logs/colmap_view_graph_calibrator.log"
		timing_log "colmap_view_graph_calibrator" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_view_graph_calibrator"

		log "Running COLMAP global mapper"
		t0=$SECONDS
		colmap global_mapper \
			--database_path "$global_db" \
			--image_path "$images_dir" \
			--output_path "$sparse" \
			2>&1 | tee "/work/logs/colmap_global_mapper.log"
		timing_log "colmap_global_mapper" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_global_mapper"
	else
		log "Running COLMAP mapper"
		t0=$SECONDS
		colmap mapper \
			--database_path "$db" \
			--image_path "$images_dir" \
			--output_path "$sparse" \
			2>&1 | tee "/work/logs/colmap_mapper.log"
		timing_log "colmap_mapper" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_mapper"
	fi

	if [[ "${RUN_UNDISTORT:-0}" == "1" ]]; then
		local dense="${colmap_root%/}/dense"
		mkdir -p "$dense"

		# Use the first model directory produced by mapper.
		local model_dir
		model_dir="$(find "$sparse" -maxdepth 1 -mindepth 1 -type d | sort | head -n 1)"
		[[ -n "$model_dir" ]] || die "No sparse model output found under ${sparse}"

		log "Running COLMAP image undistorter"
		t0=$SECONDS
		colmap image_undistorter \
			--image_path "$images_dir" \
			--input_path "$model_dir" \
			--output_path "$dense" \
			--output_type COLMAP \
			2>&1 | tee "/work/logs/colmap_undistorter.log"
		timing_log "colmap_undistorter" "$((SECONDS - t0))"
		maybe_checkpoint_after_phase "colmap_undistorter"
	fi

	log "COLMAP stage complete. Outputs under ${colmap_root}"
	copy_colmap_outputs "${colmap_root}" "${colmap_persist_dir}"

	maybe_upload_s3
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
