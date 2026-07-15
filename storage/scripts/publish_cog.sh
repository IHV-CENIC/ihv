#!/usr/bin/env bash
set -euo pipefail

# Convert one raster to a Cloud-Optimized GeoTIFF and publish it under the browser-loadable
# prefix. The bucket policy must already allow anonymous reads for the published prefix.
#
# Usage:
#   S3_BUCKET=ihv-cenic \
#   S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io \
#   AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... \
#   ./storage/scripts/publish_cog.sh \
#     https://s3-west.nrp-nautilus.io/ihv-cenic/IHV_UPLOAD/GIS/input.tif \
#     IHV/PUBLISHED/COG/GIS/input.cog.tif

: "${S3_BUCKET:?S3_BUCKET is required}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID is required}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY is required}"

if ! command -v gdal_translate >/dev/null 2>&1; then
	echo "Missing 'gdal_translate'. Install GDAL to publish COGs." >&2
	exit 2
fi
if ! command -v aws >/dev/null 2>&1; then
	echo "Missing 'aws' CLI. Install awscli v2 to publish COGs." >&2
	exit 2
fi

source_uri="${1:?source HTTP(S) URI or local raster is required}"
destination_key="${2:?destination key is required}"
destination_key="${destination_key#/}"
if [[ "${destination_key}" != IHV/PUBLISHED/COG/* ]]; then
	echo "Destination must be under IHV/PUBLISHED/COG/." >&2
	exit 2
fi

# GDAL must use the virtual curl filesystem for remote HTTP(S) GeoTIFFs. Passing the URL
# directly makes curl try to decode the Ceph RGW `aws-chunked` transport encoding as raster data.
gdal_source="${source_uri}"
case "${source_uri}" in
http://* | https://*) gdal_source="/vsicurl/${source_uri}" ;;
esac

endpoint_args=()
if [[ -n "${S3_ENDPOINT_URL:-}" ]]; then
	endpoint_args+=(--endpoint-url "${S3_ENDPOINT_URL}")
fi

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT
output="${tmpdir}/$(basename "${destination_key}")"

gdal_translate \
	-of COG \
	-co COMPRESS=DEFLATE \
	-co BIGTIFF=IF_SAFER \
	-co BLOCKSIZE=512 \
	-co RESAMPLING=AVERAGE \
	"${gdal_source}" \
	"${output}"

aws "${endpoint_args[@]}" s3 cp "${output}" "s3://${S3_BUCKET}/${destination_key}" \
	--only-show-errors \
	--content-type 'image/tiff; application=geotiff; profile=cloud-optimized' \
	--cache-control 'public,max-age=86400'

public_base="${PUBLIC_ASSET_BASE_URL:-${S3_ENDPOINT_URL:-https://s3.amazonaws.com}/${S3_BUCKET}}"
public_base="${public_base%/}"
echo "${public_base}/${destination_key}"
