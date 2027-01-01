#!/bin/sh
# Extract every 300th frame of stream 0 as a lossless PNG, and record the source metadata.
# The Job in job.yaml runs this file.
set -eu
source="/work/i360-fisheye-source/VID_20260717_164253_00_006.insv"
workdir="/work/i360-fisheye-frame-sampler"
frames="${workdir}/frames"
mkdir -p "${frames}"
test -s "${source}"
ffprobe -v error -select_streams v:0 -show_format -show_streams -of json \
  "${source}" > "${workdir}/source-stream0.json"
ffmpeg -nostdin -hide_banner -y -threads 8 -i "${source}" -map 0:v:0 -an \
  -vf "select='not(mod(n\\,300))'" -fps_mode passthrough -compression_level 1 \
  "${frames}/raw-fisheye-%06d.png"
frame_count="$(find "${frames}" -maxdepth 1 -name '*.png' -type f | wc -l | tr -d ' ')"
test "${frame_count}" = "178"
printf '%s\n' \
  '{' \
  '  "source": "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006/VID_20260717_164253_00_006.insv",' \
  '  "source_stream": 0,' \
  '  "representation": "raw-dual-fisheye",' \
  '  "frame_step": 300,' \
  "  \"frame_count\": ${frame_count}," \
  '  "format": "png",' \
  '  "pixel_change": "none after source video decode"' \
  '}' > "${workdir}/manifest.json"
