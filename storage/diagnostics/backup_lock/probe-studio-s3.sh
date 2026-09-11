#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
set -a
source "$HOME/.config/ihv/upload.env"
set +a
aws --endpoint-url "$S3_ENDPOINT_URL" s3api list-objects-v2 --bucket ihv-cenic --prefix IHV_UPLOAD/_coordination/media-inventory.lock.d/ --output json --no-cli-pager
aws --endpoint-url "$S3_ENDPOINT_URL" s3api get-object --bucket ihv-cenic --key IHV_UPLOAD/_coordination/media-inventory.lock.d/diagnostic-absent-20260906.json /dev/null --no-cli-pager
