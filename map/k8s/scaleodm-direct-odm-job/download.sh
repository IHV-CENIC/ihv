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
mkdir -p /workspace/odm-direct-h4-202601081557-002/images
rclone copy 's3:ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/' \
  /workspace/odm-direct-h4-202601081557-002/images \
  --config /config/rclone/rclone.conf \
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
echo 'Imagery download complete'
exit 0
