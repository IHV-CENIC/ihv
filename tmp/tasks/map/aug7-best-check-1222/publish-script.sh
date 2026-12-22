#!/usr/bin/env bash
# Publish the August 7 B North prior orthophoto. Job aug7-bnorth-publish-1222 ran this
# script on December 22, as saved in publish-job-final.yaml.
set -euo pipefail
S3() { aws --endpoint-url "$S3_ENDPOINT_URL" s3 "$@"; }
P=IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/
C=IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/derivatives/odm-checkpoints/map-odm-retry-drone-multispectral-20260807-b-north-dji-53df48fa/
W=/west/trial-aug7-bnorth-heading-1221-prior
N="${P}derivatives/odm/"

echo "step 0: checks"
test "$(cat "$W/trial-exit-code")" = 0
test "$(cat "$W/trial-dense-exit-code")" = 0
missing=0
for o in odm_orthophoto/odm_orthophoto.tif opensfm/reconstruction.json opensfm/reconstruction.topocentric.json images.json cameras.json options.json odm_geometry_guard.json odm_georeferencing/odm_georeferenced_model.bounds.geojson odm_report/report.pdf trial-heading-gate.json trial-odm.log trial-dense-odm.log trial-dense-sparse.sha256; do test -s "$W/$o" || { echo "missing $o"; missing=1; }; done
test "$missing" = 0
for e in odm-source-rtk-summary.json odm-metadata-source-sha256.json; do S3 ls "s3://ihv-cenic/$C$e" > /dev/null || { echo "no $e in the checkpoint"; exit 1; }; done
if S3 ls "s3://ihv-cenic/${P}odm_orthophoto.cog.tif" > /dev/null 2>&1; then echo "COG key exists, stop"; exit 1; fi
if [ -n "$(S3 ls --recursive "s3://ihv-cenic/$N" | head -1)" ]; then echo "$N is not empty, stop"; exit 1; fi
before=$(S3 ls --recursive "s3://ihv-cenic/$C" | awk '{n++; s+=$3} END{print n, s}')
echo "checkpoint before: $before"

echo "step 1: COG"
gdal_translate -of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER -co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE "$W/odm_orthophoto/odm_orthophoto.tif" /work/odm_orthophoto.cog.tif
python3 - "$W/odm_orthophoto/odm_orthophoto.tif" /work/odm_orthophoto.cog.tif <<'PY'
import json, subprocess, sys
source = json.loads(subprocess.check_output(['gdalinfo', '-json', sys.argv[1]]))
cog = json.loads(subprocess.check_output(['gdalinfo', '-json', sys.argv[2]]))
if source.get('size') != cog.get('size'): raise SystemExit('COG size changed')
if len(source.get('bands', [])) != len(cog.get('bands', [])): raise SystemExit('COG band count changed')
if cog.get('metadata', {}).get('IMAGE_STRUCTURE', {}).get('LAYOUT') != 'COG': raise SystemExit('not a COG layout')
print(json.dumps({'size': cog.get('size'), 'bands': [b.get('description') for b in cog['bands']]}))
PY
ls -l /work/odm_orthophoto.cog.tif

echo "step 2: trial outputs and source evidence to $N"
for o in odm_orthophoto/odm_orthophoto.tif opensfm/reconstruction.json opensfm/reconstruction.topocentric.json images.json cameras.json options.json odm_geometry_guard.json odm_georeferencing/odm_georeferenced_model.bounds.geojson odm_report/report.pdf trial-heading-gate.json trial-odm.log trial-dense-odm.log trial-dense-sparse.sha256; do S3 cp --only-show-errors "$W/$o" "s3://ihv-cenic/$N$o"; done
for e in odm-source-rtk-summary.json odm-metadata-source-sha256.json; do S3 cp --only-show-errors "s3://ihv-cenic/$C$e" "s3://ihv-cenic/$N$e"; done
for e in odm-source-rtk-summary.json odm-metadata-source-sha256.json; do
  a=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "$C$e" --query ContentLength --output text)
  b=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "$N$e" --query ContentLength --output text)
  echo "$e checkpoint $a copy $b"; test "$a" = "$b"
done
S3 ls --recursive "s3://ihv-cenic/$N"

echo "step 3: publish ${P}odm_orthophoto.cog.tif"
if S3 ls "s3://ihv-cenic/${P}odm_orthophoto.cog.tif" > /dev/null 2>&1; then echo "COG key appeared, stop"; exit 1; fi
S3 cp --only-show-errors /work/odm_orthophoto.cog.tif "s3://ihv-cenic/${P}odm_orthophoto.cog.tif"
size=$(stat -c %s /work/odm_orthophoto.cog.tif)
stored=$(aws --endpoint-url "$S3_ENDPOINT_URL" s3api head-object --bucket ihv-cenic --key "${P}odm_orthophoto.cog.tif" --query ContentLength --output text)
echo "local $size stored $stored"
test "$size" = "$stored"
python3 - https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/odm_orthophoto.cog.tif /work/odm_orthophoto.cog.tif <<'PY'
import json, sys
import rasterio
from rasterio.warp import transform_bounds
with rasterio.open('/vsicurl/' + sys.argv[1]) as remote, rasterio.open(sys.argv[2]) as local:
    same = (remote.width, remote.height, remote.count, remote.transform) == (local.width, local.height, local.count, local.transform)
    if not same: raise SystemExit('public COG differs from the local COG')
    print(json.dumps({'public_size': [remote.width, remote.height], 'bands': list(remote.descriptions),
                      'bounds_wgs84': transform_bounds(remote.crs, 'EPSG:4326', *remote.bounds)}))
PY
after=$(S3 ls --recursive "s3://ihv-cenic/$C" | awk '{n++; s+=$3} END{print n, s}')
echo "checkpoint after: $after"
test "$before" = "$after"
echo "published"
