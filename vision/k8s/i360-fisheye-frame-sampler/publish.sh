#!/bin/sh
# Upload the 178 frames and their metadata to the CVAT seed prefix in S3. The Job in
# job.yaml runs this file.
set -eu
workdir="/work/i360-fisheye-frame-sampler"
destination="s3://${S3_BUCKET}/${S3_PREFIX}"
endpoint_args=""
if [ -n "${S3_ENDPOINT_URL:-}" ]; then
  endpoint_args="--endpoint-url ${S3_ENDPOINT_URL}"
fi
frame_count="$(find "${workdir}/frames" -maxdepth 1 -name '*.png' -type f | wc -l | tr -d ' ')"
test "${frame_count}" = "178"
aws configure set default.s3.max_concurrent_requests 32
aws ${endpoint_args} s3 sync "${workdir}" "${destination}" --only-show-errors
published_count="$(aws ${endpoint_args} s3 ls "${destination}/frames/" | awk '$4 ~ /\.png$/ { count += 1 } END { print count + 0 }')"
test "${published_count}" = "178"
