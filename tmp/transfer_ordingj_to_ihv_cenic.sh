#!/usr/bin/env bash
set -euo pipefail

cd /Users/josephording/Downloads/ihv
source ./splat/scripts/storage_env.sh

if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" || -z "${S3_ENDPOINT_URL:-}" ]]; then
  echo "Missing S3 credentials or endpoint in environment." >&2
  exit 2
fi

tmpconf="$(mktemp)"
cleanup() {
  rm -f "${tmpconf}"
}
trap cleanup EXIT

cat > "${tmpconf}" <<EOF
[nautilus]
type = s3
provider = Ceph
env_auth = false
access_key_id = ${AWS_ACCESS_KEY_ID}
secret_access_key = ${AWS_SECRET_ACCESS_KEY}
endpoint = ${S3_ENDPOINT_URL}
force_path_style = true
acl = private
EOF
chmod 600 "${tmpconf}"

rclone copy \
  "nautilus:ihv-splat-ordingj-e9076de2/IHV_UPLOAD" \
  "nautilus:ihv-cenic/IHV_UPLOAD" \
  --config "${tmpconf}" \
  --fast-list \
  --checkers 32 \
  --transfers 32 \
  --retries 10 \
  --low-level-retries 20 \
  --stats 20s \
  --stats-one-line \
  --stats-log-level NOTICE \
  --log-level INFO

echo "Transfer complete."