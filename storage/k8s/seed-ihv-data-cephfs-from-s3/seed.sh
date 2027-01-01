#!/bin/sh
# Sync the whole S3 bucket to the CephFS claim, once, to seed it. The Job in job.yaml runs
# this file.
set -eu
: "${S3_BUCKET:=ihv-cenic}"
: "${S3_ENDPOINT_URL:?Missing S3_ENDPOINT_URL}"
: "${AWS_ACCESS_KEY_ID:?Missing AWS_ACCESS_KEY_ID}"
: "${AWS_SECRET_ACCESS_KEY:?Missing AWS_SECRET_ACCESS_KEY}"

cat > /tmp/rclone.conf <<EOF
[s3src]
type = s3
provider = Other
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
endpoint = ${S3_ENDPOINT_URL}
acl = private
no_check_bucket = true
EOF

echo "Starting S3 → CephFS sync: s3://${S3_BUCKET}/ → /data ..."
rclone sync "s3src:${S3_BUCKET}/" /data \
  --config /tmp/rclone.conf \
  --log-level INFO \
  --stats-log-level NOTICE \
  --checkers 32 \
  --transfers 16 \
  --retries 10 \
  --low-level-retries 20 \
  --contimeout 30s \
  --timeout 10m \
  --stats 30s \
  --stats-one-line \
  --exclude ".DS_Store" \
  --exclude "**/.DS_Store" \
  --exclude "._*" \
  --exclude "**/._*"

echo "Sync complete."
