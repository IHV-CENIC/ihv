#!/usr/bin/env bash
set -euo pipefail

# Purpose: Build the minimal top-level splat/ source archive consumed by COLMAP image builds.
# Usage: bash splat/scripts/prepare_colmap_buildctx.sh
# Environment: CTX_ROOT selects the staging directory; ARCHIVE_PATH selects the tarball path.
# Inputs/outputs: Copies the checked-in COLMAP runtime/config sources and frame extractor into a
#   minimal tree, then writes one gzip-compressed tar archive.
# Side effects: Replaces only the configured context directory and archive path before listing the
#   completed archive.
# Exit behavior: Fails on missing sources or copy/archive errors and exits zero after a complete
#   archive is written.

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
ctx_root="${CTX_ROOT:-$repo_root/tmp/splat-colmap-buildctx}"
archive_path="${ARCHIVE_PATH:-$repo_root/tmp/splat-colmap-buildctx.tgz}"
stage_root="${ctx_root%/}/splat"

rm -rf "$ctx_root"
mkdir -p \
  "$stage_root/configs" \
  "$stage_root/images/colmap-runner" \
  "$stage_root/images/splat-trainer" \
  "$stage_root/scripts"

cp "$repo_root/splat/configs/colmap.yaml" "$stage_root/configs/colmap.yaml"
cp "$repo_root/splat/images/colmap-runner/Dockerfile" "$stage_root/images/colmap-runner/Dockerfile"
cp "$repo_root/splat/images/colmap-runner/colmap_input_acquisition.sh" "$stage_root/images/colmap-runner/colmap_input_acquisition.sh"
cp "$repo_root/splat/images/colmap-runner/colmap_image_preflight.sh" "$stage_root/images/colmap-runner/colmap_image_preflight.sh"
cp "$repo_root/splat/images/colmap-runner/colmap_output_helpers.sh" "$stage_root/images/colmap-runner/colmap_output_helpers.sh"
cp "$repo_root/splat/images/colmap-runner/colmap_reconstruction_helpers.sh" "$stage_root/images/colmap-runner/colmap_reconstruction_helpers.sh"
cp "$repo_root/splat/images/colmap-runner/run_colmap.sh" "$stage_root/images/colmap-runner/run_colmap.sh"
cp "$repo_root/splat/images/splat-trainer/pipeline_common.sh" "$stage_root/images/splat-trainer/pipeline_common.sh"
cp "$repo_root/splat/scripts/extract_video_frames.py" "$stage_root/scripts/extract_video_frames.py"

rm -f "$archive_path"
tar -C "$ctx_root" -czf "$archive_path" splat

ls -lh "$archive_path"
