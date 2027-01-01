#!/bin/sh
# Download the sorted I360 source video to the scratch folder of this stream. The Job in
# job.yaml runs this file.
set -eu
case "${JOB_COMPLETION_INDEX:?missing indexed Job completion}" in
  0|1) stream_index="${JOB_COMPLETION_INDEX}" ;;
  *) exit 64 ;;
esac
source="s3://${S3_BUCKET}/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv"
destination="/work/cvat-i360-transcode-benchmark/stream${stream_index}/source.insv"
mkdir -p "$(dirname "${destination}")"
trap 'rm -f "${destination}"' EXIT
aws --endpoint-url "${S3_ENDPOINT_URL}" s3 cp "${source}" "${destination}" --only-show-errors
test -s "${destination}"
trap - EXIT
