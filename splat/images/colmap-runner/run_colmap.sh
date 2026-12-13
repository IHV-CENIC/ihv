#!/usr/bin/env bash
set -euo pipefail

# Purpose: Compose the COLMAP pipeline's input, scratch, skip, reconstruction, and output owners.
# Usage: Run as the colmap-runner container entrypoint with COLMAP_PRESET and staged or S3 input.
# Environment: S3_*, IMAGES_DIR, LOCAL_SCRATCH, COLMAP_*, RUN_UNDISTORT, FORCE_SFM,
#   SKIP_SFM_IF_PRESENT, and checkpoint settings configure the public pipeline.
# Inputs/outputs: Reads images or videos plus one COLMAP preset, then writes reconstruction
#   artifacts, logs, optional persistent copies, and optional S3 uploads.
# Side effects: May download/transform/quarantine inputs, clear forced reconstruction output,
#   stage images on scratch, run COLMAP, start checkpoint uploads, and persist final artifacts.
# Exit behavior: Fails for missing/invalid inputs or settings and propagates required COLMAP and
#   transfer failures; configured skip and best-effort checkpoint paths remain successful.
# Notes: The source images remain isolated from generated artifacts, and unreadable images stay
#   under a sibling *_invalid tree for diagnosis.

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./pipeline_common.sh
source "${script_dir}/pipeline_common.sh"
# shellcheck source=./colmap_input_acquisition.sh
source "${script_dir}/colmap_input_acquisition.sh"
# shellcheck source=./colmap_image_preflight.sh
source "${script_dir}/colmap_image_preflight.sh"
# shellcheck source=./colmap_output_helpers.sh
source "${script_dir}/colmap_output_helpers.sh"
# shellcheck source=./colmap_reconstruction_helpers.sh
source "${script_dir}/colmap_reconstruction_helpers.sh"

# main composes input preparation, optional scratch staging, reconstruction, and persistence.
main() {
	trap stop_checkpoint_loop EXIT
	mkdir -p "${WORK_DIR:-/work}/logs"

	start_checkpoint_loop COLMAP_S3_CHECKPOINT_EVERY_SECONDS 30 COLMAP maybe_upload_s3

	# COLMAP binaries are linked against Qt; in headless K8s pods we must force an offscreen backend.
	export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"

	# Record environment + key versions into logs for reproducibility.
	write_versions_json "${WORK_DIR:-/work}/logs/versions.json"

	# Stage on scratch only after the download below fills the input folder. The shared
	# prepare_image_inputs copies at once, which fails in an empty isolated claim folder and
	# hands COLMAP an earlier run's images in a reused one.
	local staging_images_dir="${IMAGES_DIR:-${WORK_DIR:-/work}/input/images}"
	local images_dir="$staging_images_dir"
	local colmap_root="${COLMAP_OUTPUT_DIR:-${WORK_DIR:-/work}/colmap}"
	local colmap_persist_dir="${COLMAP_PERSIST_DIR:-}"
	local db="${colmap_root%/}/database.db"
	local sparse="${colmap_root%/}/sparse"
	local use_local_scratch="0"
	local scratch_root=""
	local scratch_images=""
	local scratch_colmap=""

	if [[ "${LOCAL_SCRATCH:-0}" == "1" && -d "${SCRATCH_DIR:-/scratch}" ]]; then
		use_local_scratch="1"
		scratch_root="${SCRATCH_DIR:-/scratch}/${RUN_ID:-colmap}"
		scratch_images="${scratch_root%/}/images"
		scratch_colmap="${scratch_root%/}/colmap"
		mkdir -p "$scratch_colmap"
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
			if [[ -n "$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) -print -quit)" ]]; then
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
		if [[ -z "${S3_PREFIX_IN:-}" && -z "${S3_PREFIX_IN_SOURCES:-}" ]]; then
			die "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)"
		fi
		s3_sync_down
	else
		log "Skipping S3 download (SKIP_S3_DOWNLOAD=1)"
	fi

	[[ -d "$staging_images_dir" ]] || mkdir -p "$staging_images_dir"
	if [[ "${EXTRACT_VIDEO_FRAMES:-0}" == "1" ]]; then
		extract_video_frames "$staging_images_dir"
	fi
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

	local image_count
	image_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" -o -iname "*.jpeg" \) | wc -l)
	if [[ "$image_count" -eq 0 ]]; then
		die "No images found in ${images_dir}. Ensure images are uploaded or video extraction is enabled."
	fi
	log "Processing ${image_count} images from ${images_dir}"

	run_colmap_reconstruction "$db" "$images_dir" "$colmap_root"

	log "COLMAP stage complete. Outputs under ${colmap_root}"
	copy_colmap_outputs "${colmap_root}" "${colmap_persist_dir}"
	maybe_upload_s3
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
	main "$@"
fi
