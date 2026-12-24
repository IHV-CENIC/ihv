"""The seam and vine-row checks of the reflectance factors on synthetic maps."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import ColorInterp
from rasterio.warp import transform as transform_points

from ingestion.odm.direct import reflectance_scale, reflectance_verify

BANDS = ("R", "G", "NIR", "RE")
FACTORS_A = {"G": 5.0, "R": 5.0, "RE": 4.5, "NIR": 4.0}
FACTORS_B = {"G": 4.5, "R": 4.5, "RE": 4.05, "NIR": 3.6}


def _map(path: Path, x0: float, values: dict[str, float], *, size: int = 200) -> None:
    """Write a float map of 0.1 m pixels from x0 whose bands hold values, half of it canopy."""
    pixels = np.zeros((5, size, size), dtype="float32")
    for index, band in enumerate(BANDS):
        pixels[index] = values[band]
    pixels[2, : size // 2, :] *= 2.0
    pixels[4] = 255.0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=size,
        height=size,
        count=5,
        dtype="float32",
        crs="EPSG:32610",
        transform=Affine(0.1, 0, x0, 0, -0.1, 4257000),
        photometric="MINISBLACK",
        ALPHA="YES",
    ) as raster:
        raster.descriptions = ("Red", "Green", "NIR", "RedEdge", None)
        raster.colorinterp = (ColorInterp.gray,) * 4 + (ColorInterp.alpha,)
        raster.write(pixels)


def test_seam_step_before_and_after_the_flight_factors(tmp_path: Path) -> None:
    """Flight B reads 10% high; its smaller factors remove the step."""
    base = {"R": 0.01, "G": 0.012, "NIR": 0.05, "RE": 0.03}
    _map(tmp_path / "a.tif", 500000, base)
    _map(tmp_path / "b.tif", 500010, {band: value * 1.1 for band, value in base.items()})
    result = reflectance_verify.seam_steps(
        str(tmp_path / "a.tif"), str(tmp_path / "b.tif"), FACTORS_A, FACTORS_B
    )
    assert result["overlap_pixels"] == 100 * 200
    for band in BANDS:
        assert result["band_steps"][band]["before"] == pytest.approx(0.1, abs=1e-3)
        assert result["band_steps"][band]["after"] == pytest.approx(-0.01, abs=1e-3)
    assert result["ndvi_step"]["before"] == pytest.approx(0.0, abs=1e-3)


def test_maps_without_overlap_are_refused(tmp_path: Path) -> None:
    """Maps of flights that do not touch have no seam."""
    base = {"R": 0.01, "G": 0.012, "NIR": 0.05, "RE": 0.03}
    _map(tmp_path / "a.tif", 500000, base)
    _map(tmp_path / "b.tif", 500100, base)
    with pytest.raises(ValueError, match="do not overlap"):
        reflectance_verify.seam_steps(
            str(tmp_path / "a.tif"), str(tmp_path / "b.tif"), FACTORS_A, FACTORS_A
        )


def test_rows_scale_by_their_factors_and_ndvi_moves_as_predicted(tmp_path: Path) -> None:
    """Over the canopy each band scales by its factor; NDVI follows the NIR to red ratio."""
    before = tmp_path / "before.tif"
    _map(before, 500000, {"R": 0.01, "G": 0.012, "NIR": 0.05, "RE": 0.03})
    after = tmp_path / "after.tif"
    reflectance_scale.scale_cog(before, after, FACTORS_A)
    lons, lats = transform_points(
        "EPSG:32610", "EPSG:4326", [500002, 500018], [4256982, 4256998]
    )
    ring = [
        [lons[0], lats[0]],
        [lons[1], lats[0]],
        [lons[1], lats[1]],
        [lons[0], lats[1]],
        [lons[0], lats[0]],
    ]
    result = reflectance_verify.row_medians(
        str(before), str(after), {"type": "Polygon", "coordinates": [ring]}, FACTORS_A
    )
    for band in BANDS:
        assert result["bands"][band]["ratio"] == pytest.approx(FACTORS_A[band], rel=1e-3)
    assert result["ndvi"]["before"] == pytest.approx(0.8181, abs=1e-3)
    predicted = result["ndvi"]["predicted_after"]
    assert result["ndvi"]["after"] == pytest.approx(predicted, abs=1e-4)
    assert result["ndvi"]["after"] == pytest.approx(0.7778, abs=1e-3)


def test_a_block_comes_from_the_boundary_export() -> None:
    """The rows check reads a block by its name from our export."""
    assert reflectance_verify.block_polygon("P")["type"] in {"Polygon", "MultiPolygon"}
    with pytest.raises(ValueError, match="no block"):
        reflectance_verify.block_polygon("no such block")


def test_the_loo_command_prints_the_survey_check(capsys) -> None:
    """``loo`` needs no map."""
    assert reflectance_verify.main(["loo"]) == 0
    assert len(json.loads(capsys.readouterr().out)["flights"]) == 6
