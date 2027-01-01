#!/bin/sh
# Upload the segments, the manifest, and the stream probe to S3, then remove the scratch
# folder. The Job in job.yaml runs this file.
set -eu
workdir=/work/sam3-semantic-i360-p-20260724
destination=s3://ihv-cenic/_cvat/semantic/i360-p-20260724-161356-001
count="$(cat "$workdir/stream0.complete")"
test "$count" = "$(cat "$workdir/stream1.complete")"
printf '{"source":"IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/VID_20260724_161356_00_001.insv","source_streams":[0,1],"representation":"raw_dual_fisheye_resized_h264","frame_dimensions":[1536,1536],"encoder":"libx264","crf":16,"segment_seconds":30,"segments_per_stream":%s,"purpose":"SAM3 dense semantic candidate labeling"}\n' "$count" > "$workdir/manifest.json"
for stream in 0 1; do
  aws --endpoint-url "$S3_ENDPOINT_URL" s3 sync \
    "$workdir/stream${stream}/" "$destination/segments/stream${stream}/" --only-show-errors
  published="$(aws --endpoint-url "$S3_ENDPOINT_URL" s3 ls "$destination/segments/stream${stream}/" | awk '$4 ~ /segment-[0-9]+\.mp4$/ { n++ } END { print n+0 }')"
  test "$published" = "$count"
done
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp "$workdir/manifest.json" "$destination/manifest.json" --only-show-errors
aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp "$workdir/source-streams.json" "$destination/source-streams.json" --only-show-errors
rm -rf "$workdir"
