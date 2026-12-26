"""The seam and vine-row checks of the reflectance factors on synthetic maps."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import ColorInterp, Resampling
from rasterio.warp import transform as transform_points

from ingestion.odm.direct import reflectance_scale, reflectance_verify
from ingestion.odm.direct.orthophoto_quality_review import BlockOutline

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


def _square(x0: float, y0: float, x1: float, y1: float) -> dict:
    """Return a WGS84 polygon of a UTM 10N box."""
    lons, lats = transform_points("EPSG:32610", "EPSG:4326", [x0, x1], [y0, y1])
    ring = [
        [lons[0], lats[0]],
        [lons[1], lats[0]],
        [lons[1], lats[1]],
        [lons[0], lats[1]],
        [lons[0], lats[0]],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


BLOCK = _square(500002, 4256982, 500018, 4256998)
BASE = {"R": 0.01, "G": 0.012, "NIR": 0.05, "RE": 0.03}


def test_rows_scale_by_their_factors_and_ndvi_moves_as_predicted(tmp_path: Path) -> None:
    """Over the canopy each band scales by its factor; NDVI follows the NIR to red ratio."""
    before = tmp_path / "before.tif"
    _map(before, 500000, BASE)
    after = tmp_path / "after.tif"
    reflectance_scale.scale_cog(before, after, FACTORS_A)
    result = reflectance_verify.row_medians(str(before), str(after), BLOCK, FACTORS_A)
    for band in BANDS:
        assert result["bands"][band]["ratio"] == pytest.approx(FACTORS_A[band], rel=1e-3)
    assert result["ndvi"]["before"] == pytest.approx(0.8181, abs=1e-3)
    predicted = result["ndvi"]["predicted_after"]
    assert result["ndvi"]["after"] == pytest.approx(predicted, abs=1e-4)
    assert result["ndvi"]["after"] == pytest.approx(0.7778, abs=1e-3)
    assert reflectance_verify.row_problems(result, FACTORS_A) == []
    assert reflectance_verify.row_problems(result, {**FACTORS_A, "NIR": 3.0}) == [
        "NIR changed by 4.0, not 3.0"
    ]
    assert result["ndvi"]["correlation"] is None
    mixed = {**result, "ndvi": {**result["ndvi"], "correlation": 0.5}}
    assert reflectance_verify.row_problems(mixed, FACTORS_A) == ["NDVI correlation 0.5"]


def test_seam_problems_flag_a_step_that_the_factors_make_larger() -> None:
    """A step that shrinks or stays within the noise passes."""
    steps = {
        "band_steps": {
            "G": {"before": 0.10, "after": -0.01},
            "R": {"before": 0.01, "after": 0.02},
            "NIR": {"before": 0.02, "after": 0.08},
        }
    }
    assert reflectance_verify.seam_problems(steps) == ["NIR step 0.02 before, 0.08 after"]


def test_a_block_comes_from_the_catalog_outlines() -> None:
    """The rows check finds a block by its name among the PostGIS outlines."""
    outlines = [BlockOutline("P", BLOCK)]
    assert reflectance_verify.block_outline("P", outlines) == BLOCK
    with pytest.raises(ValueError, match="no vineyard block"):
        reflectance_verify.block_outline("Q", outlines)


class _Runtime:
    """A fake catalog of one scaled map and two maps without factors."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path

    def record(self, dataset_id: str) -> dict:
        if dataset_id == "scaled":
            return {
                "dataset_id": "scaled",
                "storage_uri": str(self.tmp_path / "after.tif"),
                "processing_metadata": {
                    reflectance_scale.METADATA_KEY: {
                        "method": "post_odm_band_scale",
                        "unscaled_storage_uri": str(self.tmp_path / "before.tif"),
                        "factors": FACTORS_A,
                    }
                },
            }
        return {
            "dataset_id": dataset_id,
            "storage_uri": str(self.tmp_path / f"{dataset_id}.tif"),
            "processing_metadata": {},
        }

    def plan(self, dataset_id: str) -> dict:
        return {"factors": FACTORS_A if dataset_id == "a" else FACTORS_B}


def test_the_dagster_checks_read_scaled_maps_seams_and_the_survey(tmp_path: Path) -> None:
    """Rows of each block under a scaled map, seams of two flights, and leave-one-out."""
    _map(tmp_path / "before.tif", 500000, BASE)
    reflectance_scale.scale_cog(tmp_path / "before.tif", tmp_path / "after.tif", FACTORS_A)
    _map(tmp_path / "a.tif", 500000, BASE)
    _map(tmp_path / "b.tif", 500010, {band: value * 1.1 for band, value in BASE.items()})
    far = _square(510000, 4256982, 510016, 4256998)
    outlines = [BlockOutline("P", BLOCK), BlockOutline("far", far)]
    result = reflectance_verify.verify(
        _Runtime(tmp_path),
        dataset_ids=["scaled", "a"],
        seam_pairs=[["a", "b"]],
        outlines_loader=lambda: outlines,
    )
    rows, unscaled, seams = result["checks"]
    assert rows["status"] == "pass" and list(rows["blocks"]) == ["P"]
    assert unscaled["status"] == "not_scaled"
    assert seams["status"] == "pass"
    assert seams["band_steps"]["G"]["after"] == pytest.approx(-0.01, abs=1e-3)
    assert result["counts"] == {"not_scaled": 1, "pass": 2}
    assert result["leave_one_out"]["RE"]["max_abs"] < 0.2


def test_the_rows_command_reads_outlines_from_a_feature_collection(
    tmp_path: Path, capsys
) -> None:
    """``--blocks-geojson`` replaces the PostGIS outlines for a recovery run."""
    before = tmp_path / "before.tif"
    _map(before, 500000, BASE)
    reflectance_scale.scale_cog(before, tmp_path / "after.tif", FACTORS_A)
    blocks = tmp_path / "blocks.geojson"
    feature = {
        "type": "Feature",
        "properties": {"boundary_type": "vineyard_block", "boundary_name": "P"},
        "geometry": BLOCK,
    }
    blocks.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}))
    status = reflectance_verify.main(
        [
            "rows",
            str(before),
            str(tmp_path / "after.tif"),
            "--block",
            "P",
            "--blocks-geojson",
            str(blocks),
            "--factors",
            json.dumps(FACTORS_A),
        ]
    )
    assert status == 0
    assert json.loads(capsys.readouterr().out)["bands"]["NIR"]["ratio"] == pytest.approx(4.0)


def test_the_loo_command_prints_the_survey_check(capsys) -> None:
    """``loo`` needs no map."""
    assert reflectance_verify.main(["loo"]) == 0
    assert len(json.loads(capsys.readouterr().out)["flights"]) == 11


def _checkerboard_map(path: Path, size: int = 256) -> None:
    """Write a tiled map whose bands alternate 1 and 3 per pixel, with overviews of mean 2."""
    pixels = np.empty((5, size, size), dtype="float32")
    pixels[:4] = (np.indices((size, size)).sum(axis=0) % 2) * 2.0 + 1.0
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
        transform=Affine(0.1, 0, 500000, 0, -0.1, 4257000),
        photometric="MINISBLACK",
        ALPHA="YES",
        tiled=True,
        blockxsize=64,
        blockysize=64,
    ) as raster:
        raster.descriptions = ("Red", "Green", "NIR", "RedEdge", None)
        raster.colorinterp = (ColorInterp.gray,) * 4 + (ColorInterp.alpha,)
        raster.write(pixels)
        raster.build_overviews([2, 4, 8], Resampling.average)


def test_the_read_shape_halves_the_map_a_whole_number_of_times(monkeypatch) -> None:
    """A decimation of a power of two matches a COG overview, so GDAL reads that overview.

    256 pixels over a side of at most 80 need 3.2. The shape takes 4, rounded down.
    """
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 80)
    bounds = (500000.0, 4256974.4, 500025.6, 4257000.0)
    assert reflectance_verify._shape(bounds, 0.1) == (64, 64)
    assert reflectance_verify._shape((0.0, 0.0, 150.0, 150.0), 0.04492) == (52, 52)
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 2048)
    assert reflectance_verify._shape((0.0, 0.0, 150.0, 150.0), 0.04492) == (1669, 1669)
    assert reflectance_verify._shape((0.0, 0.0, 20.0, 20.0), 0.1) == (200, 200)


def test_a_decimated_read_comes_from_the_overviews(tmp_path: Path) -> None:
    """A read at a quarter of the width returns the overview mean, not single full pixels.

    The full pixels alternate 1 and 3, and each overview holds their mean 2. A read of the full
    pixels gives 1 or 3. That read of each full tile made the check of one Big route map take
    hours.
    """
    path = tmp_path / "board.tif"
    _checkerboard_map(path)
    bounds = (500000.0, 4256974.4, 500025.6, 4257000.0)
    bands, mask = reflectance_verify._read(str(path), bounds, (64, 64))
    assert mask.all()
    assert np.unique(bands["NIR"]).tolist() == [2.0]


def test_a_window_past_the_map_edge_reads_no_valid_pixel_there(tmp_path: Path) -> None:
    """The part of a block outside the map reads 0, so the mask leaves it out."""
    path = tmp_path / "a.tif"
    _map(path, 500000, BASE)
    bands, mask = reflectance_verify._read(
        str(path), (499990.0, 4256980.0, 500010.0, 4257000.0), (200, 200)
    )
    assert not mask[:, :100].any()
    assert mask[:, 100:].all()
    assert np.allclose(bands["R"][:, 100:], BASE["R"])


def test_an_odm_calibrated_map_checks_its_rows_by_the_scale_and_has_no_seams(
    tmp_path: Path,
) -> None:
    """The rows check compares the maps by the scale; seams need a map before the factors."""
    ratio = {band: 1.02 for band in FACTORS_A}
    _map(tmp_path / "odm.tif", 500000, BASE)
    reflectance_scale.scale_cog(tmp_path / "odm.tif", tmp_path / "odm-after.tif", ratio)

    class _OdmRuntime(_Runtime):
        def record(self, dataset_id: str) -> dict:
            if dataset_id != "odm":
                return super().record(dataset_id)
            return {
                "dataset_id": "odm",
                "storage_uri": str(self.tmp_path / "odm-after.tif"),
                "processing_metadata": {
                    reflectance_scale.METADATA_KEY: {
                        "method": "post_odm_band_scale",
                        "unscaled_storage_uri": str(self.tmp_path / "odm.tif"),
                        "factors": FACTORS_A,
                        "scale": ratio,
                        "odm_factors": FACTORS_B,
                    }
                },
            }

    result = reflectance_verify.verify(
        _OdmRuntime(tmp_path),
        dataset_ids=["odm"],
        seam_pairs=[["odm", "a"]],
        outlines_loader=lambda: [BlockOutline("P", BLOCK)],
        loo=False,
    )
    rows, seams = result["checks"]
    assert rows["status"] == "pass"
    assert seams["status"] == "error" and "factors of its ODM run" in seams["detail"]
