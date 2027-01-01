#!/bin/sh
# Download the ODM orthophoto of the set from S3 to the work volume. The init container of
# the Job in job.yaml runs this file.
set -eu
mkdir -p /config/rclone /work/input
cat > /config/rclone/rclone.conf <<EOF
[s3]
type = s3
provider = Other
env_auth = true
region = ${AWS_DEFAULT_REGION:-us-east-1}
endpoint = ${AWS_S3_ENDPOINT}
force_path_style = true
EOF
rclone copyto \
  's3:ihv-cenic/IHV/PUBLISHED/BLOCKS/Ca/2026-02-08/m3m/DJI_202602081133_001/derivatives/odm/odm_orthophoto/odm_orthophoto.tif' \
  /work/input/odm_orthophoto.tif \
  --config /config/rclone/rclone.conf
test -s /work/input/odm_orthophoto.tif
