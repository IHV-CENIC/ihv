#!/usr/bin/env bash
# Purpose: Build the pinned ChirpStack release with tested DevStatus and MQTT repairs.
# Usage: ./sensors/chirpstack/server-patches/build.sh NEW_SOURCE_DIRECTORY
# Side effects: Clones source into a new directory and builds a local Docker image.
set -euo pipefail
patch_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source_dir=${1:?Supply a new source directory}
git clone --depth 1 --branch v4.19.2 https://github.com/chirpstack/chirpstack.git "$source_dir"
[[ $(git -C "$source_dir" rev-parse HEAD) == 9cebc094436f6bb532656c515db15777b3ca8d23 ]]
git -C "$source_dir" apply --check "$patch_dir/dev-status-margin.patch"
git -C "$source_dir" apply "$patch_dir/dev-status-margin.patch"
git -C "$source_dir" apply --check "$patch_dir/mqtt-session-expiry.patch"
git -C "$source_dir" apply "$patch_dir/mqtt-session-expiry.patch"
git -C "$source_dir" apply --check "$patch_dir/ordered-gateway-uplinks.patch"
git -C "$source_dir" apply "$patch_dir/ordered-gateway-uplinks.patch"
mkdir -p "$source_dir/lrwn/tests"
cp "$patch_dir/ihv_dev_status.rs" "$source_dir/lrwn/tests/ihv_dev_status.rs"
cp "$patch_dir/ihv_mqtt_sessions.rs" "$source_dir/chirpstack/src/integration/ihv_mqtt_sessions.rs"
cp "$patch_dir/ihv_gateway_mqtt_sessions.rs" "$source_dir/chirpstack/src/gateway/backend/ihv_gateway_mqtt_sessions.rs"
cp "$patch_dir/ihv_reception_order.rs" "$source_dir/chirpstack/src/uplink/ihv_reception_order.rs"
cp "$patch_dir/Dockerfile" "$source_dir/Dockerfile.ihv"
docker build -f "$source_dir/Dockerfile.ihv" -t ihv/chirpstack:4.19.2-ihv.3 "$source_dir"
