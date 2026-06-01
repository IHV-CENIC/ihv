#!/usr/bin/env bash
# Prepare a minimal COLMAP build-context tarball under tmp/.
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

rm -rf "$ctx_root"
mkdir -p "$ctx_root/configs" "$ctx_root/images/colmap-runner" "$ctx_root/scripts/python"

cp "$repo_root/splat/configs/colmap.yaml" "$ctx_root/configs/colmap.yaml"
cp "$repo_root/splat/images/colmap-runner/Dockerfile" "$ctx_root/images/colmap-runner/Dockerfile"
cp "$repo_root/splat/images/colmap-runner/run_colmap.sh" "$ctx_root/images/colmap-runner/run_colmap.sh"
cp "$repo_root/splat/scripts/python/extract_video_frames.py" "$ctx_root/scripts/python/extract_video_frames.py"

rm -f "$archive_path"
tar -C "$repo_root" -czf "$archive_path" "${ctx_root#${repo_root}/}"

ls -lh "$archive_path"