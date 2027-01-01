#!/bin/sh
# Encode three seconds of one stream of the I360 source and report the speed. The Job in
# job.yaml runs this file.
set -eu
case "${JOB_COMPLETION_INDEX:?missing indexed Job completion}" in
  0|1) stream_index="${JOB_COMPLETION_INDEX}" ;;
  *) echo "unexpected stream index: ${JOB_COMPLETION_INDEX}" >&2; exit 64 ;;
esac
workdir="/work/cvat-i360-transcode-benchmark/stream${stream_index}"
trap 'rm -rf "${workdir}"' EXIT
ffmpeg -nostdin -hide_banner -benchmark -ss 00:01:00 -t 3 \
  -i "${workdir}/source.insv" \
  -map 0:v:"${stream_index}" -an -vf "scale=2880:2880:flags=lanczos" \
  -c:v libx265 -preset ultrafast \
  -x265-params lossless=1:pools=32:frame-threads=15 -f null -
