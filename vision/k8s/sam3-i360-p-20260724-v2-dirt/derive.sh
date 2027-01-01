#!/bin/sh
# Install the packages of the dirt split, then split bare dirt from dry ground cover in the
# masks of the stream and the segment of this completion index. The Job in job.yaml runs
# this file.
set -eu
python -m pip install --no-cache-dir -q boto3 'numpy>=2.0,<3' 'zstandard>=0.25'
ordinal="${JOB_COMPLETION_INDEX:?}"
export STREAM_INDEX="$((ordinal % 2))" SEGMENT_INDEX="$((ordinal / 2))"
echo "index=$ordinal stream=$STREAM_INDEX segment=$SEGMENT_INDEX"
python /scripts/derive.py
