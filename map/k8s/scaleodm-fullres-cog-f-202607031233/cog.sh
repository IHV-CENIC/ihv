#!/bin/bash
# Convert the orthophoto to a Cloud Optimized GeoTIFF, check its size and bands, and write
# the exit status for the upload container. The Job in job.yaml runs this file.
set -euo pipefail
input=/work/input/odm_orthophoto.tif
output=/work/odm_orthophoto.cog.tif
status_file=/work/.cog-status
finish() {
  rc=$?
  trap - EXIT
  printf '%s\n' "$rc" > "$status_file"
  exit "$rc"
}
trap finish EXIT
gdal_translate \
  -of COG \
  -co COMPRESS=DEFLATE \
  -co PREDICTOR=2 \
  -co BIGTIFF=IF_SAFER \
  -co BLOCKSIZE=512 \
  -co NUM_THREADS=ALL_CPUS \
  -co RESAMPLING=AVERAGE \
  "$input" "$output"
python3 - "$input" "$output" <<'PY'
import json
import subprocess
import sys

source, cog = sys.argv[1:]
def info(path):
    return json.loads(subprocess.check_output(["gdalinfo", "-json", path]))

source_info = info(source)
cog_info = info(cog)
if source_info.get("size") != cog_info.get("size"):
    raise SystemExit(
        f"COG size changed: {source_info.get('size')} -> {cog_info.get('size')}"
    )
if len(source_info.get("bands", [])) != len(cog_info.get("bands", [])):
    raise SystemExit("COG band count changed")
print(json.dumps({
    "source_size": source_info.get("size"),
    "cog_size": cog_info.get("size"),
    "source_bands": len(source_info.get("bands", [])),
    "cog_bands": len(cog_info.get("bands", [])),
    "source_geotransform": source_info.get("geoTransform"),
    "cog_geotransform": cog_info.get("geoTransform"),
    "cog_wgs84_extent": cog_info.get("wgs84Extent"),
}, sort_keys=True))
PY
