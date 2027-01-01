#!/bin/sh
# Wait for the status of the ODM run, then upload the derivatives to S3 when it passed. The
# Job in job.yaml runs this file.
set -eu
job_id='odm-direct-h4-202601081557-002'
workdir="/workspace/${job_id}"
while [ ! -f /workspace/.process-status ]; do sleep 10; done
if [ "$(cat /workspace/.process-status)" != 0 ]; then
  echo 'ODM processing failed; skipping upload' >&2
  exit 1
fi
rm -rf "${workdir}/images"
rclone copy "${workdir}" 's3:ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/derivatives/odm/' \
  --config /config/rclone/rclone.conf \
  --exclude '/images/**' \
  --exclude '.process-status'
echo 'ODM products uploaded'
