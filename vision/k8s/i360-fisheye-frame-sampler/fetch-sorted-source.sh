#!/bin/sh
# Download the sorted I360 source video to the scratch folder. The Job in job.yaml runs
# this file.
set -eu
source="s3://${S3_BUCKET}/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv"
destination="/work/i360-fisheye-source/VID_20260717_164253_00_006.insv"
mkdir -p "$(dirname "${destination}")"
aws --endpoint-url "${S3_ENDPOINT_URL}" s3 cp "${source}" "${destination}" --only-show-errors
test -s "${destination}"
