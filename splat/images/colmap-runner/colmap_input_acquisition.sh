#!/usr/bin/env bash

# Purpose: Acquire COLMAP image inputs from S3 prefixes and optional source videos.
# Usage: Source pipeline_common.sh first, then source this file from run_colmap.sh.
# Environment: IMAGES_DIR, S3_BUCKET, S3_PREFIX_IN*, S3_SYNC_*, S3_ENDPOINT_URL, and VIDEO_*
#   configure input acquisition and frame extraction.
# Inputs/outputs: Reads S3 prefixes and /work/input/videos, then writes staged images beneath
#   IMAGES_DIR (default: /work/input/images).
# Side effects: Replaces the staged image directory during S3 download and may extract video
#   frames into the same working tree.
# Exit behavior: Fails for missing source settings or transfer/extraction errors; an absent or
#   empty optional video directory remains a successful no-op.
# Notes: Image transformation and decode validation live in colmap_image_preflight.sh.

# s3_sync_down stages source images from S3 into the local working directory.
s3_sync_down() {
	local dst="${IMAGES_DIR:-${WORK_DIR:-/work}/input/images}"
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

# extract_video_frames converts input videos to still frames using the shared extractor script.
extract_video_frames() {
	local images_dir="$1"
	local video_dir="${VIDEO_INPUT_DIR:-${WORK_DIR:-/work}/input/videos}"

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
