"""Make synthetic orthophoto rasters and block outlines for the orthophoto review tests.

The ground texture sums smooth noise at three scales, as real imagery has texture at many
scales. Phase correlation needs that texture, and a texture of one fine scale stops matching
under a small rotation. Rows are a cosine across a bearing in degrees east of north. The maps
lie in EPSG:32610 at an arbitrary origin, not at our site.
"""

from __future__ import annotations

import math
from pathlib import Path

from affine import Affine
import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.enums import ColorInterp
from rasterio.warp import transform_geom

from ingestion.odm.direct.orthophoto_quality_review import BlockOutline

ORIGIN = (500_000.0, 4_000_064.0)


def texture(shape: tuple[int, int], seed: int = 1) -> npt.NDArray[np.float64]:
    """Return standardized ground texture with features of 2, 8, and 32 pixels."""

    rows, cols = np.fft.fftfreq(shape[0])[:, None], np.fft.fftfreq(shape[1])[None, :]
    total = np.zeros(shape)
    for offset, scale in enumerate((2, 8, 32)):
        noise = np.random.default_rng(seed + offset).standard_normal(shape)
        gain = np.exp(-(rows**2 + cols**2) * (2 * math.pi * scale) ** 2 / 2)
        layer = np.fft.ifft2(np.fft.fft2(noise) * gain).real
        total += (layer - layer.mean()) / layer.std()
    return total / 3


def rows(
    shape: tuple[int, int], period_px: float, bearing_deg: float
) -> npt.NDArray[np.float64]:
    """Return vine rows that run along a bearing, with one period across the rows."""

    y, x = np.mgrid[0 : shape[0], 0 : shape[1]]
    angle = math.radians(bearing_deg)
    return np.cos(2 * math.pi * (x * math.cos(angle) + y * math.sin(angle)) / period_px)


def rotated(
    values: npt.NDArray[np.float64], degrees: float
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.bool_]]:
    """Turn a raster counterclockwise about its centre, as the self-test of the method did.

    Returns:
        The nearest-neighbour turned raster and the mask of pixels that it covers.
    """

    angle = math.radians(degrees)
    height, width = values.shape
    y, x = np.mgrid[0:height, 0:width]
    cy, cx = (height - 1) / 2, (width - 1) / 2
    sx = np.rint(cx + (x - cx) * math.cos(angle) - (y - cy) * math.sin(angle)).astype(int)
    sy = np.rint(cy + (x - cx) * math.sin(angle) + (y - cy) * math.cos(angle)).astype(int)
    inside = (sx >= 0) & (sx < width) & (sy >= 0) & (sy < height)
    turned = np.zeros_like(values)
    turned[inside] = values[sy[inside], sx[inside]]
    return turned, inside


def write_orthophoto(
    path: Path,
    band: npt.NDArray[np.float64],
    valid: npt.NDArray[np.bool_],
    res_m: float = 0.1,
) -> Path:
    """Write a NIR band and an ODM-style alpha band without a description, north up."""

    height, width = band.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=2,
        dtype="float32",
        crs="EPSG:32610",
        transform=Affine(res_m, 0, ORIGIN[0], 0, -res_m, ORIGIN[1]),
    ) as dataset:
        dataset.write(band.astype("float32"), 1)
        dataset.write(np.where(valid, 255.0, 0.0).astype("float32"), 2)
        dataset.descriptions = ("NIR", None)
        dataset.colorinterp = (ColorInterp.gray, ColorInterp.alpha)
    return path


def write_overview_only_map(
    folder: Path,
    band: npt.NDArray[np.float64],
    valid: npt.NDArray[np.bool_],
    *,
    native_m: float,
    factor: int,
) -> Path:
    """Write a VRT that claims ``factor`` times the pixels of a map, with that map as overview.

    The map is written at ``native_m * factor`` metres. The VRT has ``factor`` squared times
    its pixels at ``native_m``, and lists the map as its only overview. So a reader that keeps
    to the overviews reads only the small map, as a COG reader reads its overview levels.
    """

    small = write_orthophoto(folder / "overview.tif", band, valid, res_m=native_m * factor)
    height, width = band.shape

    def band_xml(number: int, extra: str) -> str:
        """Return one VRT band that upsamples the map, with the map as its overview."""

        source = f'<SourceFilename relativeToVRT="1">{small.name}</SourceFilename>'
        return (
            f'<VRTRasterBand dataType="Float32" band="{number}">{extra}'
            f"<SimpleSource>{source}<SourceBand>{number}</SourceBand>"
            f'<SrcRect xOff="0" yOff="0" xSize="{width}" ySize="{height}"/>'
            f'<DstRect xOff="0" yOff="0" xSize="{width * factor}" ySize="{height * factor}"/>'
            f"</SimpleSource><Overview>{source}<SourceBand>{number}</SourceBand></Overview>"
            "</VRTRasterBand>"
        )

    path = folder / "map.vrt"
    path.write_text(
        f'<VRTDataset rasterXSize="{width * factor}" rasterYSize="{height * factor}">'
        "<SRS>EPSG:32610</SRS>"
        f"<GeoTransform>{ORIGIN[0]}, {native_m}, 0, {ORIGIN[1]}, 0, {-native_m}</GeoTransform>"
        + band_xml(1, "<Description>NIR</Description><ColorInterp>Gray</ColorInterp>")
        + band_xml(2, "<ColorInterp>Alpha</ColorInterp>")
        + "</VRTDataset>",
        encoding="utf-8",
    )
    return path


def block_outline(
    name: str, west: float, north: float, east: float, south: float
) -> BlockOutline:
    """Return a WGS84 block over a box in metres east and south of ``ORIGIN``."""

    x0, x1 = ORIGIN[0] + west, ORIGIN[0] + east
    y0, y1 = ORIGIN[1] - north, ORIGIN[1] - south
    ring = [(x0, y1), (x1, y1), (x1, y0), (x0, y0), (x0, y1)]
    polygon = {"type": "Polygon", "coordinates": [ring]}
    return BlockOutline(name, transform_geom("EPSG:32610", "EPSG:4326", polygon))
