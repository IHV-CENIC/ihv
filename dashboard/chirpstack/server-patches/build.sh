#!/usr/bin/env bash
# Purpose: Build the pinned ChirpStack release with the tested DevStatusAns repair.
# Usage: ./dashboard/chirpstack/server-patches/build.sh NEW_SOURCE_DIRECTORY
# Side effects: Clones source into a new directory and builds a local Docker image.
set -euo pipefail
patch_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source_dir=${1:?Supply a new source directory}
git clone --depth 1 --branch v4.19.0 https://github.com/chirpstack/chirpstack.git "$source_dir"
[[ $(git -C "$source_dir" rev-parse HEAD) == eacda534a5bf2ddca64899750c578e4806894fe0 ]]
git -C "$source_dir" apply --check "$patch_dir/dev-status-margin.patch"
git -C "$source_dir" apply "$patch_dir/dev-status-margin.patch"
mkdir -p "$source_dir/lrwn/tests"
cp "$patch_dir/ihv_dev_status.rs" "$source_dir/lrwn/tests/ihv_dev_status.rs"
cp "$patch_dir/Dockerfile" "$source_dir/Dockerfile.ihv"
docker build -f "$source_dir/Dockerfile.ihv" -t ihv/chirpstack:4.19.0-devstatus-1 "$source_dir"
