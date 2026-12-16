#!/usr/bin/env bash
set -euo pipefail

# Purpose: Prepare a complete COLMAP source archive with the canonical context owner.
# Usage: CTX_ROOT=<staging-parent> ARCHIVE_PATH=<archive> prepare_colmap_buildctx.sh
# Environment: BUILD_CONTEXT_CONFIG_PATH selects a partial profile; exported values win.
# Side effects: Uses a fresh staging child and atomically replaces only the selected archive.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$here/../.." && pwd)"
# shellcheck source=./load_yaml_env.sh
source "$here/load_yaml_env.sh"
load_yaml_env "${BUILD_CONTEXT_CONFIG_PATH:-}"
load_yaml_env "$repo_root/splat/configs/build_context.yaml"
source_root="${BUILD_CONTEXT_SOURCE_ROOT:-$repo_root}"
ctx_root="${CTX_ROOT:-$repo_root/tmp/splat-colmap-buildctx}"
archive_path="${ARCHIVE_PATH:-$repo_root/tmp/splat-colmap-buildctx.tgz}"
mkdir -p "$ctx_root" "$(dirname "$archive_path")"
staging="$(mktemp -d "$ctx_root/context.XXXXXX")"
archive_tmp="$(mktemp "${archive_path}.XXXXXX")"
trap 'rm -rf "$staging"; rm -f "$archive_tmp"' EXIT
bash "$here/stage_colmap_context.sh" "$source_root" "$staging/splat"
# The native builder also needs these source owners when expanding the minimal archive, and
# restaging from the archive needs the shared AWS CLI installer at its repository path.
mkdir -p "$staging/common" "$staging/ingestion" "$staging/dev/install"
cp -R "$staging/splat/python/common/." "$staging/common/"
cp -R "$staging/splat/python/ingestion/." "$staging/ingestion/"
cp "$staging/splat/dev/install/install_aws_cli.sh" "$staging/dev/install/install_aws_cli.sh"
cp "$here/stage_colmap_context.sh" "$staging/splat/scripts/"
COPYFILE_DISABLE=1 tar -C "$staging" -czf "$archive_tmp" splat common ingestion dev
mv -f "$archive_tmp" "$archive_path"
ls -lh "$archive_path"
