"""Native-grid boundary clip and valid-pixel coverage checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import ColorInterp

from ingestion.spatial.boundary_clip_cog import build_boundary_clip_cog


def _source(path: Path, *, alpha: bool = True, multispectral: bool = False) -> None:
    """Create a small full raster with one internal alpha gap."""

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=(5 if multispectral else 4) if alpha else 3,
        dtype="uint8",
        crs="EPSG:4326",
        transform=Affine(1, 0, 0, 0, -1, 4),
    ) as raster:
        pixels = np.full((raster.count, 4, 4), 60, dtype="uint8")
        if alpha:
            pixels[-1] = 255
            pixels[-1, 1, 1] = 0
            if multispectral:
                raster.descriptions = ("Red", "Green", "NIR", "RedEdge", None)
            raster.colorinterp = (
                (
                    ColorInterp.red,
                    ColorInterp.green,
                    ColorInterp.gray,
                    ColorInterp.gray,
                    ColorInterp.alpha,
                )
                if multispectral
                else (
                    ColorInterp.red,
                    ColorInterp.green,
                    ColorInterp.blue,
                    ColorInterp.alpha,
                )
            )
        raster.write(pixels)


def _boundary() -> dict[str, object]:
    """Cover nine source pixels and seven outside the full raster."""

    return {
        "boundary_id": "big-1-id",
        "boundary_name": "Big 1/Still boundary",
        "boundary_type": "ugcs_route_boundary",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[-1, 1], [3, 1], [3, 5], [-1, 5], [-1, 1]]],
        },
    }


@pytest.mark.parametrize("multispectral", [False, True])
def test_clip_keeps_native_grid_and_counts_missing_source_and_alpha_gap(
    tmp_path: Path,
    multispectral: bool,
) -> None:
    """The denominator includes boundary pixels beyond the source extent."""

    source = tmp_path / "full.tif"
    output = tmp_path / "clip.cog.tif"
    _source(source, multispectral=multispectral)

    report = build_boundary_clip_cog(str(source), _boundary(), output)

    assert report["inside_pixels"] == 16
    assert report["valid_pixels"] == 8
    assert report["valid_fraction"] == 0.5
    assert report["boundary_type"] == "ugcs_route_boundary"
    with rasterio.open(output) as clipped:
        assert clipped.driver == "GTiff"
        assert clipped.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        assert clipped.width == clipped.height == 4
        assert clipped.transform == Affine(1, 0, -1, 0, -1, 5)
        assert clipped.colorinterp[-1] == ColorInterp.alpha
        assert clipped.count == (5 if multispectral else 4)
        if multispectral:
            assert clipped.descriptions == ("Red", "Green", "NIR", "RedEdge", None)
        alpha = clipped.read(clipped.count)
        assert np.count_nonzero(alpha) == 8
        assert alpha[0, 0] == 0
        assert alpha[2, 2] == 0
        assert clipped.read(1)[0, 0] == 0
    with rasterio.open(source) as full:
        assert full.width == full.height == 4
        assert full.read(full.count)[0, 0] == 255


def test_clip_rejects_missing_alpha_and_preserves_existing_output(tmp_path: Path) -> None:
    """Do not publish an unmeasurable clip or overwrite an earlier output."""

    source = tmp_path / "rgb.tif"
    output = tmp_path / "clip.cog.tif"
    _source(source, alpha=False)
    with pytest.raises(ValueError, match="explicit alpha"):
        build_boundary_clip_cog(str(source), _boundary(), output)
    output.write_bytes(b"earlier clip")
    with pytest.raises(FileExistsError):
        build_boundary_clip_cog(str(source), _boundary(), output)
    assert output.read_bytes() == b"earlier clip"
