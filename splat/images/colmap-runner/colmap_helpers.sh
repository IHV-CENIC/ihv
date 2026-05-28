#!/usr/bin/env bash

# COLMAP-specific runtime helpers sourced by `run_colmap.sh`.
#
# These helpers collect reproducibility metadata, manage periodic checkpoint uploads, and stage
# images from S3 before the main runner executes the heavier COLMAP phases. Keeping them in a
# sourced library lets `run_colmap.sh` stay focused on the pipeline order while the shared shell
# behaviors live in one place.

# write_versions_json captures the runtime versions and selected environment settings used by a
# COLMAP run.
write_versions_json() {
	local dst="$1"
	mkdir -p "$(dirname "$dst")"

	# Use inline Python so the recorded manifest reflects the live runtime image and environment
	# without depending on jq or any extra shell-side JSON tooling.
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

# start_checkpoint_loop launches periodic COLMAP checkpoint uploads while the job is running.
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
			# Sleep in <=60s chunks so shutdowns can stop the uploader promptly instead of waiting for
			# the entire checkpoint interval to elapse.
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

# stop_checkpoint_loop terminates the background checkpoint uploader, if one is active.
stop_checkpoint_loop() {
	if [[ -n "${checkpoint_pid}" ]]; then
		kill "${checkpoint_pid}" >/dev/null 2>&1 || true
		wait "${checkpoint_pid}" >/dev/null 2>&1 || true
		checkpoint_pid=""
	fi
}

# maybe_checkpoint_after_phase uploads a checkpoint after a named phase when enabled.
maybe_checkpoint_after_phase() {
	local phase="$1"
	if [[ "${COLMAP_S3_CHECKPOINT_AFTER_PHASES:-0}" != "1" ]]; then
		return 0
	fi
	log "Checkpointing after phase: ${phase}"
	maybe_upload_s3 || log "Checkpoint upload failed (continuing)"
}

# maybe_upload_s3 synchronizes COLMAP outputs and logs to S3 when uploads are enabled.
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

# s3_sync_down stages source images from S3 into the local working directory.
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
	local -a default_include_patterns=("*.JPG" "*.jpg" "*.JPEG" "*.jpeg")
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
	else
		sync_filter_args+=(--exclude '*')
		for pattern in "${default_include_patterns[@]}"; do
			sync_filter_args+=(--include "$pattern")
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

	if [[ -n "${S3_PREFIX_IN_SOURCES:-}" ]]; then
		# Multi-source mode lets one run combine images from several prefixes into one working tree
		# before COLMAP starts, which is useful for stitched day/block inputs.
		log "Multi-source mode detected: S3_PREFIX_IN_SOURCES=${S3_PREFIX_IN_SOURCES}"
		IFS=',' read -ra SOURCES <<<"$S3_PREFIX_IN_SOURCES"

		for prefix in "${SOURCES[@]}"; do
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

# downscale_images reduces image resolution before COLMAP when requested.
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
		# Preserve the pre-downscale dataset under a deterministic sibling path so later debugging or
		# export steps can still inspect the original full-resolution inputs.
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

# extract_video_frames converts input videos to still frames using the shared extractor script.
extract_video_frames() {
	local images_dir="$1"
	local video_dir="/work/input/videos"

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

	local extract_args=(--output "$images_dir")

	local videos=()
	while IFS= read -r -d '' video; do
		videos+=("$video")
	done < <(find "$video_dir" -type f \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.avi" -o -iname "*.mkv" \) -print0)

	extract_args+=(--input "${videos[@]}")

	if [[ -n "${VIDEO_FPS:-}" ]]; then
		extract_args+=(--fps "$VIDEO_FPS")
	elif [[ -n "${VIDEO_FRAME_INTERVAL:-}" ]]; then
		extract_args+=(--interval "$VIDEO_FRAME_INTERVAL")
	else
		extract_args+=(--fps 1)
	fi

	if [[ -n "${VIDEO_FRAME_QUALITY:-}" ]]; then
		extract_args+=(--quality "$VIDEO_FRAME_QUALITY")
	fi

	log "Running frame extraction with: python3 /opt/splat/scripts/extract_video_frames.py ${extract_args[*]}"
	python3 /opt/splat/scripts/extract_video_frames.py "${extract_args[@]}"

	local frame_count
	frame_count=$(find "$images_dir" -type f \( -iname "*.jpg" -o -iname "*.png" \) | wc -l)
	log "Extracted ${frame_count} frames from ${video_count} video(s)"
}

# validate_images quarantines unreadable images before COLMAP starts.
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

# copy_colmap_outputs persists generated COLMAP artifacts to an optional output directory.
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