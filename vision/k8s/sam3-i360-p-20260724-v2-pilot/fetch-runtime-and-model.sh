#!/bin/sh
# Download the SAM3 runtime archive and the SAM3 checkpoint to the work volume. The Job in
# job.yaml runs this file.
set -eu
endpoint="${S3_ENDPOINT_URL}"
aws --endpoint-url "$endpoint" s3 cp \
  s3://ihv-cenic/_cvat/tests/sam3/semantic-i360-p-20260724/runtime/sam3-runtime-2345a4ad.tar.gz \
  /work/sam3-runtime.tar.gz --only-show-errors
aws --endpoint-url "$endpoint" s3 cp \
  s3://ihv-cenic/_cvat/models/sam3/sam3.pt \
  /work/sam3.pt --only-show-errors
test -s /work/sam3-runtime.tar.gz
test -s /work/sam3.pt
