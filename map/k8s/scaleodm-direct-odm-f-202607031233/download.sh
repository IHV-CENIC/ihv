#!/bin/sh
# Download the sorted images of the set from S3 to the workspace. The init container of the
# Job in job.yaml runs this file.
set -eu
mkdir -p /config/rclone
cat > /config/rclone/rclone.conf <<EOF
[s3]
type = s3
provider = Other
env_auth = true
region = ${AWS_DEFAULT_REGION:-us-east-1}
endpoint = ${AWS_S3_ENDPOINT}
force_path_style = true
EOF
mkdir -p /workspace/odm-direct-f-202607031233-004/images
rclone copy 's3:ihv-cenic/IHV/SORTED/BLOCKS/F/2026-07-03/m3m/DJI_202607031233_004/' \
  /workspace/odm-direct-f-202607031233-004/images \
  --config /config/rclone/rclone.conf \
  --filter '- derivatives/**' \
  --filter '- output/**' \
  --filter '- **/output/**' \
  --filter '+ *.jpg' \
  --filter '+ *.jpeg' \
  --filter '+ *.JPG' \
  --filter '+ *.JPEG' \
  --filter '+ *.tiff' \
  --filter '+ *.tif' \
  --filter '+ *.TIFF' \
  --filter '+ *.TIF' \
  --filter '- *'
echo 'F imagery download complete'
