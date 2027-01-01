#!/bin/sh
# Encode one stream of the I360 source as a 2880-pixel lossless H.265 proxy. The Job in
# job.yaml runs this file.
set -eu
case "${JOB_COMPLETION_INDEX:?missing indexed Job completion}" in
  0|1) stream_index="${JOB_COMPLETION_INDEX}" ;;
  *) echo "unexpected stream index: ${JOB_COMPLETION_INDEX}" >&2; exit 64 ;;
esac
workdir="/work/i360-two-stream-transcode/stream${stream_index}"
source="${workdir}/source.insv"
output="${workdir}/VID_20260717_164253_00_006_stream${stream_index}_2880_h265_lossless.mp4"
probe="${workdir}/source-stream${stream_index}.json"
mkdir -p "${workdir}"
# The two streams have a combined 1.32 TiB uncompressed upper bound
# after their 2880x2880 conversion. Do not start below 1.5 TiB free.
available_kib="$(df -Pk /work | awk 'NR == 2 { print $4 }')"
test "${available_kib}" -ge 1610612736
rm -f "${output}" "${probe}"
ffprobe -v error -read_intervals "%+#1" -select_streams "v:${stream_index}" \
  -show_format -show_streams -of json "${source}" > "${probe}"
ffmpeg -nostdin -hide_banner -y -i "${source}" \
  -map 0:v:"${stream_index}" -map 0:a? -c:a copy \
  -vf "scale=2880:2880:flags=lanczos" \
  -c:v libx265 -preset ultrafast \
  -x265-params lossless=1:pools=32:frame-threads=15 \
  -tag:v hvc1 -movflags +faststart "${output}"
test -s "${output}"
