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

# log prints a timestamped message to stderr.
# Args:
#   $*: message parts

log() {
	echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*" >&2
}

# timing_log appends a single timing sample to /work/logs/timing.log.
# Format: ISO8601Z<TAB>name<TAB>seconds
# Args:
#   $1: name (string)
#   $2: seconds (integer)
timing_log() {
	# Append to a shared log for quick profiling.
	# Format: ISO8601Z\tname\tseconds
	local name="$1"
	local seconds="$2"
	mkdir -p /work/logs
	printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$name" "$seconds" >>/work/logs/timing.log
}

die() {
	log "ERROR: $*"
	exit 1
}

# require validates that an environment variable is set and non-empty.
# Args:
#   $1: env var name
require() {
	local name="$1"
	if [[ -z "${!name:-}" ]]; then
		die "Missing required env var: ${name}"
	fi
}

# aws_retry runs an AWS CLI command with exponential backoff.
# This protects the pipeline from transient S3/network errors.
# Env:
#   AWS_RETRY_MAX_ATTEMPTS (default 5)
#   AWS_RETRY_INITIAL_DELAY_SECONDS (default 5)
# Args:
#   $@: aws CLI args (everything after the implicit `aws`)
aws_retry() {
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
		log "aws failed (attempt ${attempt}/${max_attempts}); retrying in ${delay_seconds}s"
		sleep "$delay_seconds"
		attempt=$((attempt + 1))
		delay_seconds=$((delay_seconds * 2))
		if [[ "$delay_seconds" -gt 60 ]]; then
			delay_seconds=60
		fi
	done
}

# write_versions_json records versions and key runtime environment into a JSON file.
# This is used for debugging reproducibility (COLMAP version, container image, key env vars).
# Args:
#   $1: destination path (e.g. /work/logs/versions.json)
write_versions_json() {
	local dst="$1"
	mkdir -p "$(dirname "$dst")"

	python3 - <<'PY' >"$dst"
import json
import os
import platform
import subprocess
import sys


def _cmd(args):
    try:
        return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True).strip()
    except Exception as exc:
        return f"ERROR: {exc}"


data = {
    "colmap": {
        "version": _cmd(["colmap", "--version"]),
    },
    "ffmpeg": {
        "version": _cmd(["ffmpeg", "-version"]).splitlines()[0],
    },
    "python": {
        "version": sys.version,
        "platform": platform.platform(),
    },
    "container": {
        "image": os.environ.get("COLMAP_IMAGE"),
    },
    "env": {
        "COLMAP_PRESET": os.environ.get("COLMAP_PRESET"),
        "COLMAP_MATCHING": os.environ.get("COLMAP_MATCHING"),
		"COLMAP_SFM_MODE": os.environ.get("COLMAP_SFM_MODE"),
        "SKIP_SFM_IF_PRESENT": os.environ.get("SKIP_SFM_IF_PRESENT"),
        "FORCE_SFM": os.environ.get("FORCE_SFM"),
        "COLMAP_S3_CHECKPOINT_AFTER_PHASES": os.environ.get("COLMAP_S3_CHECKPOINT_AFTER_PHASES"),
        "COLMAP_S3_CHECKPOINT_EVERY_SECONDS": os.environ.get("COLMAP_S3_CHECKPOINT_EVERY_SECONDS"),
        "COLMAP_DOWNSCALE_MAX_DIM": os.environ.get("COLMAP_DOWNSCALE_MAX_DIM"),
        "COLMAP_DOWNSCALE_KEEP_ORIGINALS": os.environ.get("COLMAP_DOWNSCALE_KEEP_ORIGINALS"),
        "COLMAP_DOWNSCALE_JPEG_QUALITY": os.environ.get("COLMAP_DOWNSCALE_JPEG_QUALITY"),
        "IMAGES_DIR": os.environ.get("IMAGES_DIR"),
        "COLMAP_IMAGE": os.environ.get("COLMAP_IMAGE"),
        "K8S_POD_NAME": os.environ.get("K8S_POD_NAME"),
        "K8S_NAMESPACE": os.environ.get("K8S_NAMESPACE"),
        "S3_BUCKET": os.environ.get("S3_BUCKET"),
        "S3_PREFIX_IN": os.environ.get("S3_PREFIX_IN"),
        "S3_PREFIX_IN_SOURCES": os.environ.get("S3_PREFIX_IN_SOURCES"),
        "S3_PREFIX_OUT": os.environ.get("S3_PREFIX_OUT"),
        "S3_ENDPOINT_URL": os.environ.get("S3_ENDPOINT_URL"),
        "RUN_UNDISTORT": os.environ.get("RUN_UNDISTORT"),
        "VIDEO_FPS": os.environ.get("VIDEO_FPS"),
        "VIDEO_FRAME_INTERVAL": os.environ.get("VIDEO_FRAME_INTERVAL"),
        "VIDEO_FRAME_QUALITY": os.environ.get("VIDEO_FRAME_QUALITY"),
    },
}

print(json.dumps(data, indent=2, sort_keys=True))
PY
}

checkpoint_pid=""

# start_checkpoint_loop starts a background loop that periodically uploads checkpoints to S3.
# Controlled by COLMAP_S3_CHECKPOINT_EVERY_SECONDS.
start_checkpoint_loop() {
	local interval="${COLMAP_S3_CHECKPOINT_EVERY_SECONDS:-0}"
	if [[ -z "$interval" || "$interval" == "0" ]]; then
		return 0
	fi
	if ! [[ "$interval" =~ ^[0-9]+$ ]]; then
		die "COLMAP_S3_CHECKPOINT_EVERY_SECONDS must be an integer (got: ${interval})"
	fi
	if [[ "$interval" -lt 30 ]]; then
		die "COLMAP_S3_CHECKPOINT_EVERY_SECONDS too small (${interval}); expected >= 30"
	fi

	log "Starting periodic COLMAP checkpoint uploads every ${interval}s"
	(
		while true; do
			# Avoid long sleeps so the loop responds quickly to termination signals.
			local remaining="$interval"
			while [[ "$remaining" -gt 0 ]]; do
				local step=60
				if [[ "$remaining" -lt 60 ]]; then
					step="$remaining"
				fi
				sleep "$step"
				remaining=$((remaining - step))
			done
			log "Periodic COLMAP checkpoint upload"
			maybe_upload_s3 || log "Checkpoint upload failed (continuing)"
		done
	) &
	checkpoint_pid="$!"
}

# stop_checkpoint_loop stops the background checkpoint uploader, if started.
stop_checkpoint_loop() {
	if [[ -n "${checkpoint_pid}" ]]; then
		kill "${checkpoint_pid}" >/dev/null 2>&1 || true
		wait "${checkpoint_pid}" >/dev/null 2>&1 || true
		checkpoint_pid=""
	fi
}

# maybe_checkpoint_after_phase uploads a checkpoint after a named pipeline phase.
# This is only active when COLMAP_S3_CHECKPOINT_AFTER_PHASES=1.
# Args:
#   $1: phase name
maybe_checkpoint_after_phase() {
	local phase="$1"
	if [[ "${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}" != "1" ]]; then
		return 0
	fi
	log "Checkpointing after phase: ${phase}"
	maybe_upload_s3 || log "Checkpoint upload failed (continuing)"
}

# maybe_upload_s3 uploads COLMAP outputs and logs to S3 (best-effort).
# This is controlled by UPLOAD_S3 and requires S3_BUCKET + S3_PREFIX_OUT.
maybe_upload_s3() {
	if [[ "${UPLOAD_S3:-1}" != "1" ]]; then
		log "UPLOAD_S3!=1; skipping S3 upload"
		return 0
	fi

	if [[ -z "${S3_BUCKET:-}" || -z "${S3_PREFIX_OUT:-}" ]]; then
		log "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload"
		return 0
	fi

	local dst_base="s3://${S3_BUCKET%/}/${S3_PREFIX_OUT#/}"
	local args=(s3 sync --only-show-errors)
	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		args+=(--endpoint-url "$S3_ENDPOINT_URL")
	fi

	log "Uploading COLMAP artifacts to ${dst_base}"
	local t0=$SECONDS
	local colmap_root="${COLMAP_ROOT:-/work/colmap}"
	aws_retry "${args[@]}" "${colmap_root}" "${dst_base%/}/colmap"
	timing_log "s3_upload_colmap" "$((SECONDS - t0))"

	t0=$SECONDS
	aws_retry "${args[@]}" "/work/logs" "${dst_base%/}/logs/colmap"
	timing_log "s3_upload_colmap_logs" "$((SECONDS - t0))"
}

# s3_sync_down downloads images from S3 into IMAGES_DIR.
# Supports either S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (comma-separated multi-source).
s3_sync_down() {
	local dst="${IMAGES_DIR:-/work/input/images}"
	if [[ -d "$dst" ]]; then
		log "Clearing staged images directory: ${dst}"
		rm -rf "$dst"
	fi
	mkdir -p "$dst"

	local endpoint_args=()
	local sync_filter_args=()
	local include_csv="${S3_SYNC_INCLUDE:-}"
	local exclude_csv="${S3_SYNC_EXCLUDE:-}"
	local pattern
	local -a include_patterns=()
	local -a exclude_patterns=()
	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		endpoint_args=(--endpoint-url "$S3_ENDPOINT_URL")
	fi
	if [[ -n "$include_csv" ]]; then
		IFS=',' read -r -a include_patterns <<<"$include_csv"
		sync_filter_args+=(--exclude '*')
		for pattern in "${include_patterns[@]}"; do
			pattern="$(echo "$pattern" | xargs)"
			if [[ -n "$pattern" ]]; then
				sync_filter_args+=(--include "$pattern")
			fi
		done
	fi
	if [[ -n "$exclude_csv" ]]; then
		IFS=',' read -r -a exclude_patterns <<<"$exclude_csv"
		for pattern in "${exclude_patterns[@]}"; do
			pattern="$(echo "$pattern" | xargs)"
			if [[ -n "$pattern" ]]; then
				sync_filter_args+=(--exclude "$pattern")
			fi
		done
	fi

	# Multi-source support: check for S3_PREFIX_IN_SOURCES (comma-separated list)
	if [[ -n "${S3_PREFIX_IN_SOURCES:-}" ]]; then
		log "Multi-source mode detected: S3_PREFIX_IN_SOURCES=${S3_PREFIX_IN_SOURCES}"
		IFS=',' read -ra SOURCES <<<"$S3_PREFIX_IN_SOURCES"

		for prefix in "${SOURCES[@]}"; do
			# Trim whitespace
			prefix="$(echo "$prefix" | xargs)"
			if [[ -z "$prefix" ]]; then
				continue
			fi

			local src="s3://${S3_BUCKET}/${prefix}"
			log "Downloading from source: ${src} -> ${dst}"
			local t0=$SECONDS
			aws_retry s3 sync "$src" "$dst" "${endpoint_args[@]}" "${sync_filter_args[@]}"
			timing_log "s3_download_images" "$((SECONDS - t0))"
		done
	elif [[ -n "${S3_PREFIX_IN:-}" ]]; then
		# Single source mode
		local src="s3://${S3_BUCKET}/${S3_PREFIX_IN}"
		log "Downloading images: ${src} -> ${dst}"
		local t0=$SECONDS
		local -a aws_args=(s3 sync "$src" "$dst")
		if [[ "${#endpoint_args[@]}" -gt 0 ]]; then
			aws_args+=("${endpoint_args[@]}")
		fi
		if [[ "${#sync_filter_args[@]}" -gt 0 ]]; then
			aws_args+=("${sync_filter_args[@]}")
		fi
		aws_retry "${aws_args[@]}"
		timing_log "s3_download_images" "$((SECONDS - t0))"
	else
		die "Neither S3_PREFIX_IN nor S3_PREFIX_IN_SOURCES is set"
	fi
}

# downscale_images optionally downsamples images in-place to speed up SfM.
# Args:
#   $1: images directory
#   $2: max dimension (integer). 0/empty disables.
downscale_images() {
	local images_dir="$1"
	local max_dim="$2"

	if [[ -z "$max_dim" || "$max_dim" == "0" ]]; then
		return 0
	fi
	if ! [[ "$max_dim" =~ ^[0-9]+$ ]]; then
		die "COLMAP_DOWNSCALE_MAX_DIM must be an integer (got: ${max_dim})"
	fi
	if [[ "$max_dim" -lt 64 ]]; then
		die "COLMAP_DOWNSCALE_MAX_DIM too small (${max_dim}); expected >= 64"
	fi

	local keep_originals="${COLMAP_DOWNSCALE_KEEP_ORIGINALS:-0}"
	local jpeg_q="${COLMAP_DOWNSCALE_JPEG_QUALITY:-2}"
	if ! [[ "$jpeg_q" =~ ^[0-9]+$ ]]; then
		die "COLMAP_DOWNSCALE_JPEG_QUALITY must be an integer (got: ${jpeg_q})"
	fi

	local tmp_dir="/work/input/images_downscaled_tmp"
	rm -rf "$tmp_dir"
	mkdir -p "$tmp_dir"

	log "Downscaling images for SfM: max_dim=${max_dim} keep_originals=${keep_originals}"

	local count=0
	while IFS= read -r -d '' src; do
		local rel="${src#"${images_dir%/}"/}"
		local dst="${tmp_dir%/}/${rel}"
		mkdir -p "$(dirname "$dst")"

		local lower="${src,,}"
		if [[ "$lower" == *.jpg || "$lower" == *.jpeg ]]; then
			ffmpeg -nostdin -hide_banner -loglevel error -y \
				-i "$src" \
				-vf "scale='min(${max_dim},iw)':'min(${max_dim},ih)':force_original_aspect_ratio=decrease" \
				-q:v "$jpeg_q" \
				"$dst"
		elif [[ "$lower" == *.png ]]; then
			ffmpeg -nostdin -hide_banner -loglevel error -y \
				-i "$src" \
				-vf "scale='min(${max_dim},iw)':'min(${max_dim},ih)':force_original_aspect_ratio=decrease" \
				"$dst"
		else
			cp -p "$src" "$dst"
		fi

		count=$((count + 1))
		if [[ $((count % 250)) -eq 0 ]]; then
			log "Downscaled ${count} images..."
		fi
	done < <(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) -print0)

	if [[ "$count" -eq 0 ]]; then
		die "No images found to downscale under ${images_dir}"
	fi

	local originals_dir="/work/input/images_original"
	if [[ "$keep_originals" == "1" ]]; then
		if [[ -e "$originals_dir" ]]; then
			die "Refusing to overwrite existing originals dir: ${originals_dir}"
		fi
		mv "$images_dir" "$originals_dir"
		log "Kept originals at ${originals_dir}"
	else
		rm -rf "$images_dir"
	fi

	mv "$tmp_dir" "$images_dir"
	log "Downscale complete: ${count} images now under ${images_dir}"
}

# extract_video_frames extracts frames from videos under /work/input/videos into the images dir.
# Uses /opt/splat/scripts/extract_video_frames.py.
# Args:
#   $1: images directory
extract_video_frames() {
	local images_dir="$1"
	local video_dir="/work/input/videos"

	# Check if we have videos to process
	if [[ ! -d "$video_dir" ]]; then
		log "No video directory found at ${video_dir}"
		return 0
	fi

	local video_count
	video_count=$(find "$video_dir" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.avi" -o -iname "*.mkv" \) | wc -l)
	if [[ "$video_count" -eq 0 ]]; then
		log "No video files found in ${video_dir}"
		return 0
	fi

	log "Found ${video_count} video file(s) in ${video_dir}"
	log "Extracting frames to ${images_dir}"

	# Build extraction command
	local extract_args=(--output "$images_dir")

	# Add all video files as input
	local videos=()
	while IFS= read -r -d '' video; do
		videos+=("$video")
	done < <(find "$video_dir" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.avi" -o -iname "*.mkv" \) -print0)

	extract_args+=(--input "${videos[@]}")

	# Frame extraction rate (default: 1 fps if not specified)
	if [[ -n "${VIDEO_FPS:-}" ]]; then
		extract_args+=(--fps "$VIDEO_FPS")
	elif [[ -n "${VIDEO_FRAME_INTERVAL:-}" ]]; then
		extract_args+=(--interval "$VIDEO_FRAME_INTERVAL")
	else
		# Default: extract at 1 fps
		extract_args+=(--fps 1)
	fi

	# Quality setting
	if [[ -n "${VIDEO_FRAME_QUALITY:-}" ]]; then
		extract_args+=(--quality "$VIDEO_FRAME_QUALITY")
	fi

	log "Running frame extraction with: python3 /opt/splat/scripts/extract_video_frames.py ${extract_args[*]}"

	python3 /opt/splat/scripts/extract_video_frames.py "${extract_args[@]}"

	local frame_count
	frame_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" \) | wc -l)
	log "Extracted ${frame_count} frames from ${video_count} video(s)"
}

# validate_images preflights candidate images before COLMAP starts.
# Any unreadable file is moved into a sibling quarantine tree so the remaining run can proceed
# deterministically and operators can inspect the failures afterward.
# Args:
#   $1: images directory
validate_images() {
	local images_dir="$1"
	local invalid_root="${INVALID_IMAGES_DIR:-${images_dir%/}_invalid}"
	local invalid_log="/work/logs/invalid_images.txt"
	local total=0
	local valid=0
	local invalid=0
	local start=$SECONDS

	: >"$invalid_log"
	rm -rf "$invalid_root"
	mkdir -p "$invalid_root"

	while IFS= read -r -d '' src; do
		local rel="${src#"${images_dir%/}"/}"
		local dst="${invalid_root%/}/${rel}"
		total=$((total + 1))

		if ffmpeg -nostdin -v error -i "$src" -f null - >/dev/null 2>"/tmp/colmap-image-validate.err"; then
			valid=$((valid + 1))
			continue
		fi

		invalid=$((invalid + 1))
		mkdir -p "$(dirname "$dst")"
		mv "$src" "$dst"
		printf '%s\t%s\t%s\n' "$rel" "$dst" "$(tr '\n' ' ' </tmp/colmap-image-validate.err)" >>"$invalid_log"
		log "Skipping unreadable image: ${rel}"
		: >"/tmp/colmap-image-validate.err"
	done < <(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) -print0)

	rm -f /tmp/colmap-image-validate.err
	timing_log "validate_images" "$((SECONDS - start))"
	log "Image preflight complete: total=${total} valid=${valid} invalid=${invalid} invalid_dir=${invalid_root}"

	if [[ "$valid" -eq 0 ]]; then
		die "No readable images remain under ${images_dir} after preflight validation"
	fi
}

# main orchestrates the full COLMAP pipeline:
# - optional S3 download
# - optional video frame extraction
# - optional downscale
# - SfM/matching/undistort
# - optional S3 upload/checkpointing
copy_colmap_outputs() {
	local src="$1"
	local dest="${2:-}"

	if [[ -z "$dest" ]]; then
		log "COLMAP_PERSIST_DIR not set; skipping copy"
		return 0
	fi

	if [[ "$dest" == "$src" ]]; then
		log "COLMAP_PERSIST_DIR matches source; skipping copy"
		return 0
	fi

	mkdir -p "$dest"
	log "Copying COLMAP outputs to ${dest}"

	if command -v rsync >/dev/null 2>&1; then
		rsync -a --delete "${src%/}/" "${dest%/}/"
	else
		log "rsync not available; copying without delete (stale files may remain)"
		cp -a "${src%/}/." "${dest%/}/"
	fi
}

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
