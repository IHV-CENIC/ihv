"""Render direct-ODM multispectral orthophotos one aligned band at a time.

Sequential rendering bounds peak memory while preserving the measured pixel density and
spatial reference supplied by the approved recovery manifest.
"""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from ingestion.odm.direct_odm_batch_profiles import DirectOdmResourceProfile
from ingestion.odm.direct_odm_gdal_preflight import gdal_tool_preflight


def build_sequential_band_recovery_script(
    workdir: str,
    profile: DirectOdmResourceProfile,
    settings: Mapping[str, Any],
) -> str:
    """Render each aligned mesh separately before assembling the four-band GeoTIFF.

    Args:
        workdir: Absolute shared-workspace path containing aligned multispectral meshes.
        profile: CPU and GDAL-cache limits for the recovery renderer.
        settings: Validated pixel density, UTM offsets, and spatial reference.

    Returns:
        Bash script that renders four bands sequentially and assembles one GeoTIFF.
    """

    quoted_workdir = shlex.quote(workdir)
    pixels_per_meter = shlex.quote(str(settings["pixels_per_meter"]))
    north_offset = shlex.quote(str(settings["utm_north_offset"]))
    east_offset = shlex.quote(str(settings["utm_east_offset"]))
    srs = shlex.quote(str(settings["a_srs"]))
    output_dir = f"{quoted_workdir}/odm_orthophoto"
    model_dir = f"{quoted_workdir}/odm_texturing_25d"
    return (
        "set -euo pipefail\n"
        + gdal_tool_preflight()
        + f'test -n "$(find {quoted_workdir}/images -type f -print -quit)"\n'
        + f"mkdir -p {output_dir}\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "render_band() {\n"
        + "  band=$1\n  model=$2\n  output=$3\n"
        + "  /code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + '    -inputFiles "$model" -logFile "$output.log" -outputFile "$output" \\\n'
        + f'    -resolution {pixels_per_meter} -verbose -outputCornerFile "$output.corners" \\\n'
        + '    -bands "$band" \\\n'
        + f"    -utm_north_offset {north_offset} -utm_east_offset {east_offset} -a_srs {srs} \\\n"
        + "    -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n"
        + f"    -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu}\n"
        + "}\n"
        + f"render_band Red {model_dir}/red/odm_textured_model_geo.obj {output_dir}/band-red.tif\n"
        + f"render_band Green {model_dir}/odm_textured_model_geo.obj {output_dir}/band-green.tif\n"
        + f"render_band NIR {model_dir}/nir/odm_textured_model_geo.obj {output_dir}/band-nir.tif\n"
        + f"render_band RedEdge {model_dir}/rededge/odm_textured_model_geo.obj {output_dir}/band-rededge.tif\n"
        + f"gdalbuildvrt -separate {output_dir}/odm_orthophoto.vrt \\\n"
        + f"  {output_dir}/band-red.tif {output_dir}/band-green.tif {output_dir}/band-nir.tif {output_dir}/band-rededge.tif\n"
        + "gdal_translate -of GTiff -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 \\\n"
        + f"  -co BIGTIFF=IF_SAFER -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu} \\\n"
        + f"  {output_dir}/odm_orthophoto.vrt {output_dir}/odm_orthophoto.tif\n"
        + f"gdalinfo -json {output_dir}/odm_orthophoto.tif | python3 -c \\\n"
        + "'import json, sys; assert len(json.load(sys.stdin).get(\"bands\", [])) == 4'\n"
        + f"rm -f {output_dir}/band-*.tif {output_dir}/odm_orthophoto.vrt\n"
    )


__all__ = ["build_sequential_band_recovery_script"]
