#!/bin/bash
# Run ODM on the downloaded images with the GPU, and write the exit status for the upload
# container. The Job in job.yaml runs this file.
set -euo pipefail
job_id='odm-direct-f-202607031233-004'
status_file='/workspace/.process-status'
finish() {
  rc=$?
  trap - EXIT
  printf '%s\n' "$rc" > "$status_file"
  exit "$rc"
}
trap finish EXIT
echo 'Guarding exifread against empty DJI MakerNote values'
python3 - <<'PY'
from pathlib import Path

path = Path('/code/venv/lib/python3.12/site-packages/exifread/core/exif_header.py')
source = path.read_text()
old = 'printable = str(values[0])'
new = 'printable = str(values[0]) if values else ""'
if old not in source and new not in source:
    raise SystemExit('expected exifread printable-value expression not found')
if old in source:
    path.write_text(source.replace(old, new, 1))
PY
echo 'Starting F multispectral ODM processing'
python3 run.py --radiometric-calibration camera --feature-type sift --max-concurrency 32 --orthophoto-resolution "${MAP_SCALEODM_ORTHOPHOTO_RESOLUTION:-0.1}" --project-path /workspace "$job_id"
