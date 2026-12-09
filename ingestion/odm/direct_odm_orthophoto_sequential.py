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
from ingestion.odm.direct_odm_orthophoto_bands import (
    BANDS,
    assemble_four_bands,
    band_model,
    odm_orthophoto_command,
)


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
    output_dir = f"{quoted_workdir}/odm_orthophoto"
    model_dir = f"{quoted_workdir}/odm_texturing_25d"
    renders = "".join(
        f"render_band {band} {band_model(model_dir, subdirectory)} {output_dir}/band-{short}.tif\n"
        for band, short, subdirectory in BANDS
    )
    return (
        "set -euo pipefail\n"
        + gdal_tool_preflight()
        + f'test -n "$(find {quoted_workdir}/images -type f -print -quit)"\n'
        + f"mkdir -p {output_dir}\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "render_band() {\n"
        + "  band=$1\n  model=$2\n  output=$3\n"
        + odm_orthophoto_command('"$model"', profile, settings, "  ")
        + "}\n"
        + renders
        + assemble_four_bands(output_dir, ".tif", profile)
        + f"rm -f {output_dir}/band-*.tif {output_dir}/odm_orthophoto.vrt\n"
    )


__all__ = ["build_sequential_band_recovery_script"]
