#!/usr/bin/env bash
set -euo pipefail

# Upload a local image directory to Nautilus Ceph S3.
#
# This is meant for staging operator-provided inputs before running the in-cluster COLMAP job.
# It writes directly to the configured input prefix, copying only JPEG inputs, and uses an AWS
# CLI config tuned for Ceph's path-style addressing and conservative multipart behavior.
#
# Required env vars (loaded from configs/storage.yaml by default):
#   S3_BUCKET
#   S3_PREFIX_IN   (destination prefix, e.g. BLOCKS/H4/2026-1-7/images/)
#
# Optional env vars:
#   S3_ENDPOINT_URL (recommended for local/laptop uploads: https://s3-west.nrp-nautilus.io)
#   LOCAL_IMAGES_DIR (or pass as $1)
#
# Override with:
#   STORAGE_CONFIG_PATH=./configs/storage.yaml
#
# Example:
#   ./splat/scripts/upload_local_images.sh splat/data/BLOCKS/H4/2026-1-7/images

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=./scene_identity.sh
source "${here}/scene_identity.sh"
load_storage_config

if ! command -v aws >/dev/null 2>&1; then
	echo "Missing 'aws' CLI. Install awscli or use rclone (see splat/README.md)." >&2
	exit 2
fi

require S3_BUCKET
require S3_PREFIX_IN

# Allow the caller to provide the source directory either positionally or through the persisted
# storage config environment so scripted and ad-hoc operator uploads share one code path.
local_dir="${LOCAL_IMAGES_DIR:-${1:-}}"
if [[ -z "${local_dir}" ]]; then
	echo "Usage: $0 <local-images-dir>" >&2
	exit 2
fi

if [[ ! -d "${local_dir}" ]]; then
	echo "Local images dir not found: ${local_dir}" >&2
	exit 2
fi

export AWS_EC2_METADATA_DISABLED="${AWS_EC2_METADATA_DISABLED:-true}"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

# Nautilus Ceph S3 note:
# The NRP docs call out AWS CLI multipart UploadPart issues for some objects.
# Workaround: raise multipart_threshold so typical files use single PUT (no multipart)
# and force path-style addressing.
# See: https://nrp.ai/documentation/userdocs/storage/ceph-s3/
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

aws_config_file="${tmpdir}/aws-config"
aws_profile="${AWS_PROFILE:-}"
cfg_section="[default]"
if [[ -n "$aws_profile" ]]; then
	# Match AWS CLI's profile header format when the operator wants to reuse a named credentials
	# stanza instead of the default profile from their laptop or notebook environment.
	cfg_section="[profile ${aws_profile}]"
fi

{
	echo "$cfg_section"
	echo "output = json"
	echo "s3 ="
	echo "    signature_version = s3v4"
	echo "    addressing_style = path"
	echo "    multipart_threshold = ${LOCAL_UPLOAD_MULTIPART_THRESHOLD:-1GB}"
	echo "    multipart_chunksize = ${LOCAL_UPLOAD_MULTIPART_CHUNKSIZE:-256MB}"
	if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
		echo "    endpoint_url = ${S3_ENDPOINT_URL}"
	fi
} >"$aws_config_file"

	# Point this invocation at the temporary Ceph-tuned config so the caller's global AWS config is
	# left untouched after the upload completes.
export AWS_CONFIG_FILE="$aws_config_file"

endpoint_args=()
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
	# Pass the endpoint explicitly to `aws s3 sync` as well because some CLI builds honor the
	# command-line endpoint override more reliably than the nested config stanza for S3 subcommands.
	endpoint_args=(--endpoint-url "$S3_ENDPOINT_URL")
fi

# Normalize the destination once so repeated trailing-slash combinations from config files or
# shell args still resolve to the expected single bucket prefix.
dst="s3://${S3_BUCKET%/}/${S3_PREFIX_IN#/}"

echo "Uploading local images: ${local_dir}" >&2
echo "To: ${dst}" >&2

# Avoid uploading macOS artifacts and non-JPEG inputs.
# `aws s3 sync` applies include/exclude rules in order, so start from exclude-all and then admit
# only the JPEG extensions this workflow expects from field-image staging.
filter_args=(--exclude '*')
IFS=',' read -r -a include_patterns <<<"${LOCAL_UPLOAD_INCLUDE:-*.JPG,*.jpg,*.JPEG,*.jpeg}"
IFS=',' read -r -a exclude_patterns <<<"${LOCAL_UPLOAD_EXCLUDE:-.DS_Store}"
for pattern in "${include_patterns[@]}"; do
    [[ -z "$pattern" ]] || filter_args+=(--include "$pattern")
done
for pattern in "${exclude_patterns[@]}"; do
    [[ -z "$pattern" ]] || filter_args+=(--exclude "$pattern")
done
aws "${endpoint_args[@]}" s3 sync --no-progress \
    "${filter_args[@]}" "${local_dir%/}/" "${dst%/}/"

echo "OK: upload complete" >&2
