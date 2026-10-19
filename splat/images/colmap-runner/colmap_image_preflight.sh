#!/usr/bin/env bash

# Purpose: Transform and decode-check staged COLMAP images before reconstruction begins.
# Usage: Source pipeline_common.sh first, then source this file from run_colmap.sh.
# Environment: COLMAP_DOWNSCALE_*, INVALID_IMAGES_DIR, and IMAGES_DIR configure image preflight.
# Inputs/outputs: Reads a staged image tree, writes its optionally downscaled replacement, and
#   moves decode failures to a sibling quarantine with an invalid-image log under /work/logs.
# Side effects: May replace staged images, preserve full-resolution originals, and move unreadable
#   images out of the active dataset.
# Exit behavior: Fails for invalid downscale settings, transform errors, an empty image set, or a
#   dataset with no readable images; disabled downscaling remains a successful no-op.
# Notes: S3 download and optional video frame extraction live in colmap_input_acquisition.sh.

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

	local tmp_dir="${WORK_DIR:-/work}/input/images_downscaled_tmp"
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

	local originals_dir="${WORK_DIR:-/work}/input/images_original"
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

# validate_images quarantines unreadable images before COLMAP starts.
validate_images() {
	local images_dir="$1"
	local invalid_root="${INVALID_IMAGES_DIR:-${images_dir%/}_invalid}"
	local invalid_log="${WORK_DIR:-/work}/logs/invalid_images.txt"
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
