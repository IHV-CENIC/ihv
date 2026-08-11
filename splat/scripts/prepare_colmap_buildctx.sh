#!/usr/bin/env bash
# Prepare a minimal COLMAP source tarball with the top-level splat/ tree expected by the
# in-cluster image-build job.
#
# Usage:
#   bash splat/scripts/prepare_colmap_buildctx.sh
#
# Optional environment:
#   CTX_ROOT      Destination directory for the staged build context.
#   ARCHIVE_PATH  Destination path for the generated tarball.

set -euo pipefail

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
cp "$repo_root/splat/images/colmap-runner/colmap_input_helpers.sh" "$stage_root/images/colmap-runner/colmap_input_helpers.sh"
cp "$repo_root/splat/images/colmap-runner/colmap_output_helpers.sh" "$stage_root/images/colmap-runner/colmap_output_helpers.sh"
cp "$repo_root/splat/images/colmap-runner/run_colmap.sh" "$stage_root/images/colmap-runner/run_colmap.sh"
cp "$repo_root/splat/images/splat-trainer/pipeline_common.sh" "$stage_root/images/splat-trainer/pipeline_common.sh"
cp "$repo_root/splat/scripts/extract_video_frames.py" "$stage_root/scripts/extract_video_frames.py"

rm -f "$archive_path"
tar -C "$ctx_root" -czf "$archive_path" splat

ls -lh "$archive_path"
