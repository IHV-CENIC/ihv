#!/bin/sh
# Download the P I360 source video of July 24 to the scratch claim. The Job in job.yaml
# runs this file.
set -eu
workdir=/work/sam3-semantic-i360-p-20260724
mkdir -p "$workdir"
test "$(df -Pk /work | awk 'NR == 2 { print $4 }')" -ge 83886080
source=s3://ihv-cenic/IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/VID_20260724_161356_00_001.insv
if [ ! -s "$workdir/source.insv" ]; then
  aws --endpoint-url "$S3_ENDPOINT_URL" s3 cp "$source" "$workdir/source.insv" --only-show-errors
fi
test -s "$workdir/source.insv"
