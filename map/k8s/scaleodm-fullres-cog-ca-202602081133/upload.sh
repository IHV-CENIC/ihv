#!/bin/sh
# Wait for the status of the COG conversion, then publish the COG to S3 when it passed. The
# Job in job.yaml runs this file.
set -eu
while [ ! -f /work/.cog-status ]; do sleep 5; done
if [ "$(cat /work/.cog-status)" != 0 ]; then
  echo 'COG conversion failed; skipping publication' >&2
  exit 1
fi
rclone copyto /work/odm_orthophoto.cog.tif \
  's3:ihv-cenic/IHV/PUBLISHED/BLOCKS/Ca/2026-02-08/m3m/DJI_202602081133_001/odm_orthophoto.cog.tif' \
  --config /config/rclone/rclone.conf
rclone lsl \
  's3:ihv-cenic/IHV/PUBLISHED/BLOCKS/Ca/2026-02-08/m3m/DJI_202602081133_001/odm_orthophoto.cog.tif' \
  --config /config/rclone/rclone.conf
echo 'Full-resolution COG published'
