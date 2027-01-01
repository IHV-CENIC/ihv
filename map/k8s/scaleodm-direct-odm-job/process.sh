#!/bin/bash
# Run ODM on the downloaded images with the GPU, and write the exit status for the upload
# container. The Job in job.yaml runs this file.
set -euo pipefail
job_id='odm-direct-h4-202601081557-002'
status_file='/workspace/.process-status'
finish() {
  rc=$?
  trap - EXIT
  printf '%s\n' "$rc" > "$status_file"
  exit "$rc"
}
trap finish EXIT
echo 'Starting multispectral ODM processing'
python3 run.py --radiometric-calibration camera --feature-type sift --orthophoto-resolution "${MAP_SCALEODM_ORTHOPHOTO_RESOLUTION:-0.1}" --project-path /workspace "$job_id"
