"""The seam and vine-row checks of the reflectance factors on synthetic maps."""

from __future__ import annotations

import json
import threading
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


def _map(
    path: Path, x0: float, values: dict[str, float], *, size: int = 200, tile: int = 0
) -> None:
    """Write a float map of 0.1 m pixels from x0 whose bands hold values, half of it canopy.

    A tile above 0 writes square tiles of that many pixels, else strips.
    """
    pixels = np.zeros((5, size, size), dtype="float32")
    tiles = {"tiled": True, "blockxsize": tile, "blockysize": tile} if tile else {}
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
        **tiles,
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


def test_rows_leave_out_pixels_that_the_scale_clipped_and_report_their_share(
    tmp_path: Path,
) -> None:
    """A pixel at 1.0 after the scale holds no ratio, so it stays out of the medians and NDVI.

    On December 27 the Cd block of a map held NIR up to 0.63 before a factor of 4.15. Its
    clipped pixels made the NDVI correlation 0.88, while the other pixels scaled exactly.
    """
    rng = np.random.default_rng(7)
    values = {
        "R": rng.uniform(0.005, 0.02, (200, 200)),
        "G": rng.uniform(0.01, 0.03, (200, 200)),
        "NIR": rng.uniform(0.03, 0.08, (200, 200)),
        "RE": rng.uniform(0.02, 0.05, (200, 200)),
    }
    # Rows 0 to 39 lie above y 4256996, and the block holds 20 of its 160 rows there.
    values["NIR"][:40] = rng.uniform(0.3, 0.6, (40, 200))
    before = tmp_path / "before.tif"
    _map(before, 500000, {band: 1.0 for band in BANDS})
    with rasterio.open(before, "r+") as raster:
        for index, band in enumerate(BANDS, start=1):
            raster.write(values[band].astype("float32"), index)
    after = tmp_path / "after.tif"
    reflectance_scale.scale_cog(before, after, FACTORS_A)
    result = reflectance_verify.row_medians(str(before), str(after), BLOCK, FACTORS_A)
    assert result["clipped_share"] == pytest.approx(0.125, abs=0.01)
    for band in BANDS:
        assert result["bands"][band]["ratio"] == pytest.approx(FACTORS_A[band], rel=1e-3)
    assert result["ndvi"]["correlation"] == pytest.approx(1.0, abs=1e-6)
    assert result["ndvi"]["after"] == pytest.approx(
        result["ndvi"]["predicted_after"], abs=1e-4
    )
    assert reflectance_verify.row_problems(result, FACTORS_A) == [
        f"{result['clipped_share']:.1%} of the block clips at 1.0"
    ]
    few = {**result, "clipped_share": 0.005}
    assert reflectance_verify.row_problems(few, FACTORS_A) == []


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


def test_a_long_block_side_reads_4_windows_of_full_pixels(monkeypatch) -> None:
    """A side of 256 pixels past a limit of 64 takes 4 windows of 16, and a side of 40 one."""
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 64)
    monkeypatch.setattr(reflectance_verify, "SAMPLE_SIDE", 16)
    windows = reflectance_verify.sample_windows(
        (500000.0, 4256996.0, 500025.6, 4257000.0), 0.1
    )
    assert [shape for _, shape in windows] == [(40, 16)] * 4
    assert [round(bounds[0], 1) for bounds, _ in windows] == [
        500002.4,
        500008.8,
        500015.2,
        500021.6,
    ]
    assert {(bounds[1], bounds[3]) for bounds, _ in windows} == {(4256996.0, 4257000.0)}
    small = reflectance_verify.sample_windows((500000.0, 4256996.0, 500004.0, 4257000.0), 0.1)
    assert small == [((500000.0, 4256996.0, 500004.0, 4257000.0), (40, 40))]


def _on_grid(offset: float, size: float) -> bool:
    """Return whether an offset from a tile edge is a whole number of tiles."""
    return abs(offset / size - round(offset / size)) < 1e-6


def test_long_block_sides_sample_windows_that_start_on_the_tile_grid(monkeypatch) -> None:
    """Each window of a long side starts at a tile edge, at most half a tile from its step."""
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 64)
    monkeypatch.setattr(reflectance_verify, "SAMPLE_SIDE", 16)
    bounds = (500000.0, 4256974.4, 500025.6, 4257000.0)
    grid = reflectance_verify.TileGrid(left=499999.7, top=4257000.35, width=1.6, height=1.6)
    even = reflectance_verify.sample_windows(bounds, 0.1)
    aligned = reflectance_verify.sample_windows(bounds, 0.1, grid)
    assert [shape for _, shape in aligned] == [(16, 16)] * 16
    for (x0, y0, x1, y1), _ in aligned:
        assert _on_grid(x0 - grid.left, grid.width)
        assert _on_grid(grid.top - y1, grid.height)
        assert (x1 - x0, y1 - y0) == pytest.approx((1.6, 1.6))
    for (step, _), (window, _) in zip(even, aligned, strict=True):
        assert abs(window[0] - step[0]) <= grid.width / 2 + 1e-9
        assert abs(window[1] - step[1]) <= grid.height / 2 + 1e-9
    short = (500000.0, 4256996.0, 500004.0, 4257000.0)
    assert reflectance_verify.sample_windows(short, 0.1, grid) == [(short, (40, 40))]


def test_the_rows_check_reads_windows_on_the_tiles_of_the_map_before(
    tmp_path: Path, monkeypatch
) -> None:
    """Each sample window of a block covers whole tiles of the map before."""
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 64)
    monkeypatch.setattr(reflectance_verify, "SAMPLE_SIDE", 16)
    before = tmp_path / "before.tif"
    _map(before, 500000, BASE, tile=16)
    after = tmp_path / "after.tif"
    reflectance_scale.scale_cog(before, after, FACTORS_A)
    reads: list[tuple[str, tuple[float, ...]]] = []
    read = reflectance_verify._read

    def spy(path: str, bounds, shape):
        reads.append((path, tuple(bounds)))
        return read(path, bounds, shape)

    monkeypatch.setattr(reflectance_verify, "_read", spy)
    result = reflectance_verify.row_medians(str(before), str(after), BLOCK, FACTORS_A)
    assert len(reads) == 32
    for _, (x0, _, _, y1) in reads:
        assert _on_grid(x0 - 500000, 1.6)
        assert _on_grid(4257000 - y1, 1.6)
    for band in BANDS:
        assert result["bands"][band]["ratio"] == pytest.approx(FACTORS_A[band], rel=1e-3)


def test_the_dagster_checks_read_maps_at_the_same_time_in_their_order(
    tmp_path: Path, monkeypatch
) -> None:
    """Two workers check two maps at once, each in a GDAL environment of its own."""
    both = threading.Barrier(2, timeout=10)
    retries = []

    def rows(record: dict, outlines) -> dict:
        both.wait()
        retries.append(rasterio.env.getenv()["GDAL_HTTP_MAX_RETRY"])
        return {"check": "rows", "dataset_id": record["dataset_id"], "status": "pass"}

    monkeypatch.setattr(reflectance_verify, "scaled_map_rows", rows)
    ids = ["d1", "d2", "d3", "d4"]
    result = reflectance_verify.verify(
        _Runtime(tmp_path), dataset_ids=ids, loo=False, outlines_loader=list, workers=2
    )
    assert [check["dataset_id"] for check in result["checks"]] == ids
    assert retries == [4] * 4
    assert result["counts"] == {"pass": 4}


def test_the_rank_correlation_is_1_for_any_rising_function() -> None:
    """NDVI after an exact scale rises with NDVI before, but not on a line."""
    before = np.linspace(0.1, 0.9, 50)
    assert reflectance_verify.rank_correlation(before, np.exp(8 * before)) == pytest.approx(
        1.0
    )
    assert reflectance_verify.rank_correlation(before, -before) == pytest.approx(-1.0)
    assert reflectance_verify._ranks(np.array([0.5, 0.2, 0.5, 0.9])).tolist() == [
        2.5,
        1,
        2.5,
        4,
    ]


def _noise_map(path: Path, values: np.ndarray, overviews: Resampling) -> None:
    """Write a tiled 256-pixel map of values, with overviews from one resampling method."""
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=256,
        height=256,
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
        raster.write(values)
        raster.build_overviews([2, 4, 8], overviews)


def test_the_rows_check_reads_full_pixels_where_the_overviews_differ(
    tmp_path: Path, monkeypatch
) -> None:
    """The old COG of one map had overviews of another method than its scaled COG.

    Here the map before keeps single pixels in its overviews and the map after their means. A
    read of the overviews would pair a single pixel with a mean of 16, so the NDVI order would
    not hold. The windows of full pixels pair each pixel with itself times its factor.
    """
    monkeypatch.setattr(reflectance_verify, "MAX_SIDE", 64)
    monkeypatch.setattr(reflectance_verify, "SAMPLE_SIDE", 16)
    rng = np.random.default_rng(7)
    values = np.empty((5, 256, 256), dtype="float32")
    values[0] = rng.uniform(0.01, 0.03, (256, 256))
    values[1] = rng.uniform(0.01, 0.03, (256, 256))
    values[2] = rng.uniform(0.03, 0.08, (256, 256))
    values[3] = rng.uniform(0.02, 0.05, (256, 256))
    values[4] = 255.0
    scale = np.array([FACTORS_A[band] for band in BANDS] + [1.0], dtype="float32")
    _noise_map(tmp_path / "before.tif", values, Resampling.nearest)
    _noise_map(tmp_path / "after.tif", values * scale[:, None, None], Resampling.average)
    block = _square(500000, 4256974.4, 500025.6, 4257000)
    result = reflectance_verify.row_medians(
        str(tmp_path / "before.tif"), str(tmp_path / "after.tif"), block, FACTORS_A
    )
    assert result["canopy_pixels"] == pytest.approx(0.4 * 16 * 16 * 16, rel=0.01)
    for band in BANDS:
        assert result["bands"][band]["ratio"] == pytest.approx(FACTORS_A[band], rel=1e-4)
    assert result["ndvi"]["correlation"] == pytest.approx(1.0, abs=1e-4)
    assert reflectance_verify.row_problems(result, FACTORS_A) == []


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
