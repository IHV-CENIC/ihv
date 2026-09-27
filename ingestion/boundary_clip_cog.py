"""Build one boundary-clipped COG and count its valid native pixels.

The caller supplies a typed boundary record from the live catalog. This module
does not alter the full source mosaic or register an output in STAC.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import math
import os
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from affine import Affine
from rasterio.enums import ColorInterp  # type: ignore[import-untyped]
from rasterio.features import bounds, rasterize  # type: ignore[import-untyped]
from rasterio.shutil import copy as copy_raster  # type: ignore[import-untyped]
from rasterio.warp import transform_geom  # type: ignore[import-untyped]
from rasterio.windows import Window, from_bounds  # type: ignore[import-untyped]

_BOUNDARY_TYPES = frozenset({"vineyard_block", "ugcs_route_boundary"})
_BLOCK_SIZE = 512


def build_boundary_clip_cog(
    source_uri: str,
    boundary: Mapping[str, Any],
    output_path: Path,
) -> dict[str, Any]:
    """Write a masked COG on the source grid and count boundary-valid pixels.

    Args:
        source_uri: Local path or GDAL-readable HTTPS URL of the full COG.
        boundary: Live typed boundary record with WGS84 polygon geometry.
        output_path: New COG path. An existing output is never overwritten.

    Returns:
        Boundary identity, source and output paths, native pixel counts, and
        the valid-pixel coverage fraction.

    Raises:
        ValueError: If the boundary, source grid, or alpha band is unsuitable.
        FileExistsError: If the output path already exists.
    """

    boundary_id = str(boundary.get("boundary_id") or "").strip()
    boundary_name = str(boundary.get("boundary_name") or "").strip()
    boundary_type = str(boundary.get("boundary_type") or "").strip()
    geometry = boundary.get("geometry")
    if not boundary_id or not boundary_name or boundary_type not in _BOUNDARY_TYPES:
        raise ValueError("clip requires a typed boundary ID and name")
    if not isinstance(geometry, Mapping) or geometry.get("type") not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError("clip requires a WGS84 polygon boundary")
    if output_path.exists():
        raise FileExistsError(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    ):
        with rasterio.open(source_uri) as source:
            if source.crs is None or source.transform.b != 0 or source.transform.d != 0:
                raise ValueError("clip source requires a north-up grid with a CRS")
            if source.transform.a <= 0 or source.transform.e >= 0:
                raise ValueError("clip source requires a north-up grid with a CRS")
            alpha_bands = [
                index
                for index, color in enumerate(source.colorinterp, start=1)
                if color == ColorInterp.alpha
            ]
            if len(alpha_bands) != 1:
                raise ValueError("clip source requires one explicit alpha band")
            projected = transform_geom("EPSG:4326", source.crs, dict(geometry))
            left, bottom, right, top = bounds(projected)
            raw_window = from_bounds(left, bottom, right, top, transform=source.transform)
            column = math.floor(raw_window.col_off)
            row = math.floor(raw_window.row_off)
            width = math.ceil(raw_window.col_off + raw_window.width) - column
            height = math.ceil(raw_window.row_off + raw_window.height) - row
            if width <= 0 or height <= 0:
                raise ValueError("clip boundary has no pixels on the source grid")
            profile = source.profile.copy()
            profile.update(
                driver="GTiff",
                width=width,
                height=height,
                transform=source.transform @ Affine.translation(column, row),
                tiled=True,
                blockxsize=_BLOCK_SIZE,
                blockysize=_BLOCK_SIZE,
                compress="deflate",
                BIGTIFF="YES",
            )
            inside_count = 0
            valid_count = 0
            with TemporaryDirectory(prefix="boundary-clip-", dir=output_path.parent) as temp:
                intermediate = Path(temp) / "masked.tif"
                candidate = Path(temp) / "clip.cog.tif"
                with rasterio.open(intermediate, "w", **profile) as target:
                    target.colorinterp = source.colorinterp
                    target.descriptions = source.descriptions
                    for _, window in target.block_windows(1):
                        inside = rasterize(
                            [(projected, 1)],
                            out_shape=(int(window.height), int(window.width)),
                            transform=profile["transform"]
                            @ Affine.translation(window.col_off, window.row_off),
                            dtype="uint8",
                        ).astype(bool)
                        inside_count += int(np.count_nonzero(inside))
                        if not np.any(inside):
                            continue
                        tile_width = int(window.width)
                        tile_height = int(window.height)
                        read_column = int(column + window.col_off)
                        read_row = int(row + window.row_off)
                        source_left = max(0, read_column)
                        source_top = max(0, read_row)
                        source_right = min(source.width, read_column + tile_width)
                        source_bottom = min(source.height, read_row + tile_height)
                        pixels = np.zeros(
                            (source.count, tile_height, tile_width),
                            dtype=source.dtypes[0],
                        )
                        if source_right > source_left and source_bottom > source_top:
                            read_window = Window(
                                source_left,
                                source_top,
                                source_right - source_left,
                                source_bottom - source_top,
                            )
                            pixels[
                                :,
                                source_top - read_row : source_bottom - read_row,
                                source_left - read_column : source_right - read_column,
                            ] = source.read(window=read_window)
                        valid_count += int(
                            np.count_nonzero(inside & (pixels[alpha_bands[0] - 1] > 0))
                        )
                        pixels[:, ~inside] = 0
                        target.write(pixels, window=window)
                if inside_count <= 0:
                    raise ValueError("clip boundary has no native grid pixels")
                copy_raster(
                    intermediate,
                    candidate,
                    driver="COG",
                    BLOCKSIZE=_BLOCK_SIZE,
                    COMPRESS="DEFLATE",
                    OVERVIEW_RESAMPLING="NEAREST",
                    BIGTIFF="YES",
                )
                with rasterio.open(candidate) as result:
                    if (
                        result.width != width
                        or result.height != height
                        or result.count != source.count
                        or result.transform != profile["transform"]
                        or result.colorinterp != source.colorinterp
                        or result.descriptions != source.descriptions
                        or result.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG"
                    ):
                        raise ValueError("clip COG lost source grid or band semantics")
                os.link(candidate, output_path)

    return {
        "source_uri": source_uri,
        "output_path": str(output_path),
        "boundary_id": boundary_id,
        "boundary_name": boundary_name,
        "boundary_type": boundary_type,
        "grid_width": width,
        "grid_height": height,
        "inside_pixels": inside_count,
        "valid_pixels": valid_count,
        "valid_fraction": valid_count / inside_count,
        "fraction_method": "native_valid_alpha_pixels_over_boundary_center_pixels",
    }


__all__ = ["build_boundary_clip_cog"]
