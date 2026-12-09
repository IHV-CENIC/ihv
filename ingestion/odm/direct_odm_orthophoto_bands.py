"""Share the band render and the four-band assembly of the ODM orthophoto recovery scripts.

The sequential and the spatially tiled recovery strategies differ only in how they divide
each band's mesh. Both render with the same ``odm_orthophoto`` options and assemble the
same four-band GeoTIFF, so a change to an output option reaches both strategies.
"""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from ingestion.odm.direct_odm_batch_profiles import DirectOdmResourceProfile

# Each band: the odm_orthophoto band name, the short file name, and the model directory
# below odm_texturing_25d. ODM writes the green band model at the top of that directory.
BANDS = (
    ("Red", "red", "red/"),
    ("Green", "green", ""),
    ("NIR", "nir", "nir/"),
    ("RedEdge", "rededge", "rededge/"),
)


def band_model(model_dir: str, subdirectory: str) -> str:
    """Return the shell path of one band's textured 2.5D model.

    Args:
        model_dir: Shell-quoted ``odm_texturing_25d`` directory.
        subdirectory: Band directory from :data:`BANDS`, empty for the green band.

    Returns:
        The model path for a Bash script.
    """

    return f"{model_dir}/{subdirectory}odm_textured_model_geo.obj"


def odm_orthophoto_command(
    mesh: str,
    profile: DirectOdmResourceProfile,
    settings: Mapping[str, Any],
    indent: str,
) -> str:
    """Render the ``$band`` band of one mesh to the tiled, compressed GeoTIFF ``$output``.

    The log and corner files sit beside ``$output``.

    Args:
        mesh: Shell expression for the input mesh.
        profile: Resource profile that sets the GeoTIFF writer threads.
        settings: Validated pixel density, UTM offsets, and spatial reference.
        indent: Indent of the command line inside the generated Bash function.

    Returns:
        Bash lines that run ``odm_orthophoto`` with the measured spatial settings.
    """

    pixels_per_meter = shlex.quote(str(settings["pixels_per_meter"]))
    north_offset = shlex.quote(str(settings["utm_north_offset"]))
    east_offset = shlex.quote(str(settings["utm_east_offset"]))
    srs = shlex.quote(str(settings["a_srs"]))
    more = indent + "  "
    return (
        f"{indent}/code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + f'{more}-inputFiles {mesh} -logFile "$output.log" -outputFile "$output" \\\n'
        + f'{more}-resolution {pixels_per_meter} -verbose -outputCornerFile "$output.corners" \\\n'
        + f'{more}-bands "$band" \\\n'
        + f"{more}-utm_north_offset {north_offset} -utm_east_offset {east_offset} -a_srs {srs} \\\n"
        + f"{more}-co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n"
        + f"{more}-co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu}\n"
    )


def assemble_four_bands(
    output_dir: str, suffix: str, profile: DirectOdmResourceProfile
) -> str:
    """Stack the four band rasters into one GeoTIFF and check its band count.

    Args:
        output_dir: Shell-quoted ``odm_orthophoto`` directory.
        suffix: File suffix of each band raster, ``.tif`` or ``.vrt``.
        profile: Resource profile that sets the GeoTIFF writer threads.

    Returns:
        Bash lines that write ``odm_orthophoto.tif`` and fail unless it has four bands.
    """

    bands = " ".join(f"{output_dir}/band-{short}{suffix}" for _, short, _ in BANDS)
    return (
        f"gdalbuildvrt -separate {output_dir}/odm_orthophoto.vrt \\\n"
        + f"  {bands}\n"
        + "gdal_translate -of GTiff -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 \\\n"
        + f"  -co BIGTIFF=IF_SAFER -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu} \\\n"
        + f"  {output_dir}/odm_orthophoto.vrt {output_dir}/odm_orthophoto.tif\n"
        + f"gdalinfo -json {output_dir}/odm_orthophoto.tif | python3 -c \\\n"
        + "'import json, sys; assert len(json.load(sys.stdin).get(\"bands\", [])) == 4'\n"
    )


__all__ = ["BANDS", "assemble_four_bands", "band_model", "odm_orthophoto_command"]
