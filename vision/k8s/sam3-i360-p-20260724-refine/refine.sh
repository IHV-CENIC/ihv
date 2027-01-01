#!/bin/sh
# Install the refine packages, then refine the canopy masks of the stream and the segment
# of this completion index. The Job in job.yaml runs this file.
set -eu
python -m pip install --no-cache-dir -q boto3 'numpy>=2.0,<3' 'opencv-python-headless>=4.10' 'zstandard>=0.25'
ordinal="${JOB_COMPLETION_INDEX:?}"
export STREAM_INDEX="$((ordinal % 2))" SEGMENT_INDEX="$((ordinal / 2))"
echo "index=$ordinal stream=$STREAM_INDEX segment=$SEGMENT_INDEX"
python /scripts/refine.py
