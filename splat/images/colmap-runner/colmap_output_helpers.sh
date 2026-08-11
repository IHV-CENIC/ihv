#!/usr/bin/env bash

# Purpose: Record, checkpoint, upload, and persist COLMAP runtime outputs.
# Usage: Source pipeline_common.sh first, then source this file from run_colmap.sh.
# Environment: COLMAP_*, S3_PREFIX_OUT, S3_ENDPOINT_URL, UPLOAD_S3, and RUN_UNDISTORT
#   describe the run and configure output persistence.
# Inputs/outputs: Reads reconstruction artifacts, logs, and runtime metadata; writes provenance,
#   optional persistent copies, and stage-owned S3 artifact/log trees.
# Side effects: Invokes version probes, copies output trees, records checkpoint uploads, and may
#   synchronize artifacts through the shared retrying S3 transport.
# Exit behavior: Propagates provenance, copy, and final transfer failures; disabled uploads,
#   best-effort phase checkpoints, and absent persistence targets remain successful.
# Notes: Input acquisition lives in colmap_input_acquisition.sh, image transformation and decode
#   validation live in colmap_image_preflight.sh, and reconstruction preset/command policy lives
#   in colmap_reconstruction_helpers.sh; shared retry, checkpoint scheduling, and S3 transport
#   policy remain in pipeline_common.sh.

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
    """Return one dependency version command's output or captured error."""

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
	local dst_base
	if ! dst_base="$(resolve_s3_output_base)"; then
		return 0
	fi

	local colmap_root="${COLMAP_ROOT:-/work/colmap}"
	local status=0
	sync_s3_output_tree \
		"$colmap_root" \
		"${dst_base%/}/colmap" \
		"Uploading COLMAP artifacts to ${dst_base}" \
		"s3_upload_colmap" || status=$?
	sync_s3_output_tree \
		"/work/logs" \
		"${dst_base%/}/logs/colmap" \
		"Uploading COLMAP logs to ${dst_base%/}/logs/colmap" \
		"s3_upload_colmap_logs" || status=$?
	return "$status"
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
