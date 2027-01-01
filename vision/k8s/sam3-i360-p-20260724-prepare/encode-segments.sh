#!/bin/sh
# Encode each fisheye stream of the source as 30-second H.264 segments of 1536 pixels. The
# Job in job.yaml runs this file.
set -eu
workdir=/work/sam3-semantic-i360-p-20260724
source="$workdir/source.insv"
test -s "$source"
mkdir -p "$workdir/stream0" "$workdir/stream1"
ffprobe -v error -show_entries format=duration:stream=index,codec_type,width,height,r_frame_rate,nb_frames \
  -of json "$source" > "$workdir/source-streams.json"
for stream in 0 1; do
  if [ -s "$workdir/stream${stream}.complete" ]; then
    continue
  fi
  rm -f "$workdir/stream${stream}/"segment-*.mp4
  (
    ffmpeg -nostdin -hide_banner -loglevel warning -stats_period 20 -y \
      -i "$source" -map "0:v:${stream}" -an \
      -vf scale=1536:1536:flags=lanczos,format=yuv420p \
      -c:v libx264 -preset veryfast -crf 16 -threads 6 \
      -g 30 -keyint_min 30 -sc_threshold 0 -fps_mode passthrough \
      -f segment -segment_time 30 -reset_timestamps 1 \
      "$workdir/stream${stream}/segment-%03d.mp4"
    count="$(find "$workdir/stream${stream}" -name 'segment-*.mp4' -type f | wc -l | tr -d ' ')"
    test "$count" -ge 31
    printf '%s\n' "$count" > "$workdir/stream${stream}.complete"
  ) &
done
wait
test -s "$workdir/stream0.complete"
test -s "$workdir/stream1.complete"
test "$(cat "$workdir/stream0.complete")" = "$(cat "$workdir/stream1.complete")"
