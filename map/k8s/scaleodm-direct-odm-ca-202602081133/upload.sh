#!/bin/sh
# Wait for the status of the ODM run, then upload the derivatives to S3 when it passed. The
# Job in job.yaml runs this file.
set -eu
job_id='odm-direct-ca-202602081133-001'
workdir="/workspace/${job_id}"
while [ ! -f /workspace/.process-status ]; do sleep 10; done
if [ "$(cat /workspace/.process-status)" != 0 ]; then
  echo 'ODM processing failed; skipping upload' >&2
  exit 1
fi
rm -rf "${workdir}/images"
rclone copy "${workdir}" 's3:ihv-cenic/IHV/PUBLISHED/BLOCKS/Ca/2026-02-08/m3m/DJI_202602081133_001/derivatives/odm/' \
  --config /config/rclone/rclone.conf \
  --exclude '/images/**' \
  --exclude '.process-status'
echo 'ODM products uploaded'
