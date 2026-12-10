#!/usr/bin/env bash
# Purpose: Build the pinned ChirpStack release with tested DevStatus and MQTT repairs.
# Usage: ./sensors/chirpstack/server-patches/build.sh NEW_SOURCE_DIRECTORY
# Side effects: Clones source into a new directory and builds a local Docker image with a tag
#   that no earlier build used. Saves the image to NEW_SOURCE_DIRECTORY.tar and writes the
#   tag, image ID, platform, archive SHA-256 and build inputs to NEW_SOURCE_DIRECTORY.receipt.
set -euo pipefail
patch_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source_dir=${1:?Supply a new source directory}
release=4.19.2-ihv.3
upstream_commit=9cebc094436f6bb532656c515db15777b3ca8d23
archive="${source_dir}.tar"
receipt="${source_dir}.receipt"

# Hash every file in this directory, so a changed repair changes the hash.
inputs_sha256=$( (cd "$patch_dir" && find . -type f ! -name '.*' | LC_ALL=C sort | xargs sha256sum) |
	sha256sum | cut -d ' ' -f 1)
# Each build gets a new tag: the UTC start time, the first eight characters of the input hash,
# and six random hex characters. The random part keeps two builds in the same second apart.
started=$(date -u +%Y%m%dT%H%M%SZ)
random=$(od -An -N3 -tx1 /dev/urandom | tr -d ' \n')
tag="ihv/chirpstack:${release}-${started}-${inputs_sha256:0:8}-${random}"
if docker image inspect "$tag" >/dev/null 2>&1; then
	echo "Image tag $tag already exists. Each build needs a new tag." >&2
	exit 1
fi
for output in "$archive" "$receipt"; do
	if [[ -e "$output" ]]; then
		echo "$output already exists. Keep it, and build into a new directory." >&2
		exit 1
	fi
done

git clone --depth 1 --branch v4.19.2 https://github.com/chirpstack/chirpstack.git "$source_dir"
[[ $(git -C "$source_dir" rev-parse HEAD) == "$upstream_commit" ]]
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
docker build -f "$source_dir/Dockerfile.ihv" -t "$tag" "$source_dir"
docker save -o "$archive" "$tag"
# Assignments stop the script on a failed lookup, so the receipt never holds an empty value.
image_id=$(docker image inspect --format '{{.Id}}' "$tag")
platform=$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$tag")
archive_sha256=$(sha256sum "$archive" | cut -d ' ' -f 1)
built_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf '%s\n' "tag=$tag" "image_id=$image_id" "platform=$platform" "archive=$archive" \
	"archive_sha256=$archive_sha256" "upstream_commit=$upstream_commit" \
	"patch_inputs_sha256=$inputs_sha256" "built_at=$built_at" >"$receipt"
cat "$receipt"
