#!/bin/sh
# Upload the proxy of one stream, its probe, and its manifest to S3, then remove the
# scratch files. The Job in job.yaml runs this file.
set -eu
case "${JOB_COMPLETION_INDEX:?missing indexed Job completion}" in
  0|1) stream_index="${JOB_COMPLETION_INDEX}" ;;
  *) echo "unexpected stream index: ${JOB_COMPLETION_INDEX}" >&2; exit 64 ;;
esac
workdir="/work/i360-two-stream-transcode/stream${stream_index}"
filename="VID_20260717_164253_00_006_stream${stream_index}_2880_h265_lossless.mp4"
output="${workdir}/${filename}"
probe="${workdir}/source-stream${stream_index}.json"
manifest="${workdir}/${filename%.mp4}.manifest.json"
destination="s3://${PROXY_S3_BUCKET}/${PROXY_S3_PREFIX}/${filename}"
endpoint_args=""
if [ -n "${S3_ENDPOINT_URL:-}" ]; then
  endpoint_args="--endpoint-url ${S3_ENDPOINT_URL}"
fi
aws configure set default.s3.max_concurrent_requests 32
aws configure set default.s3.multipart_threshold 64MB
aws configure set default.s3.multipart_chunksize 128MB
output_sha256="$(sha256sum "${output}" | awk '{print $1}')"
printf '%s\n' \
  '{' \
  '  "source": "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv",' \
  "  \"stream_index\": ${stream_index}," \
  "  \"output\": \"${filename}\"," \
  '  "resolution": [2880, 2880],' \
  '  "codec": "h265/libx265",' \
  '  "video_profile": "lossless=1; preset=ultrafast; pools=32; frame_threads=15",' \
  '  "audio_profile": "source AAC stream copied",' \
  "  \"sha256\": \"${output_sha256}\"" \
  '}' > "${manifest}"
aws ${endpoint_args} s3 cp "${output}" "${destination}" --only-show-errors
aws ${endpoint_args} s3 cp "${probe}" "${destination%.mp4}.source-stream.json" --only-show-errors
aws ${endpoint_args} s3 cp "${manifest}" "${destination%.mp4}.manifest.json" --only-show-errors
rm -f "${output}" "${probe}" "${manifest}" "${workdir}/source.insv"
rmdir "${workdir}" 2>/dev/null || true
