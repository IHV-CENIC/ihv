"""Measure public COG validity inside the assigned catalog boundary."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from affine import Affine
import numpy as np
import pytest
import rasterio
from rasterio.enums import ColorInterp, MaskFlags

import ingestion.odm.direct.cog_coverage_review as coverage
import ingestion.odm.direct.batch_registration as registration


def _cog(path: Path, *, gap_rows: int, footprint_width: float = 1.0) -> None:
    """Write a small projected COG with an explicit validity band."""

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=100,
        height=100,
        count=4,
        dtype="uint8",
        crs="EPSG:4326",
        transform=Affine(footprint_width / 100, 0, 0, 0, -0.01, 1),
    ) as dataset:
        for band in (1, 2, 3):
            dataset.write(np.full((100, 100), 120, dtype="uint8"), band)
        alpha = np.full((100, 100), 255, dtype="uint8")
        alpha[:gap_rows] = 0
        dataset.write(alpha, 4)
        dataset.colorinterp = (
            ColorInterp.red,
            ColorInterp.green,
            ColorInterp.blue,
            ColorInterp.alpha,
        )


def _record() -> dict[str, object]:
    """Return a boundary that includes the whole synthetic raster."""

    return {
        "boundary_id": "vineyard_block:h4",
        "boundary_name": "H4",
        "boundary_type": "vineyard_block",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
        },
    }


@pytest.mark.parametrize("gap_rows,expected", [(0, "passed"), (5, "passed"), (15, "failed")])
def test_boundary_coverage_measures_alpha_and_persists_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gap_rows: int, expected: str
) -> None:
    """A mosaic at 95% passes the 90% floor, and a gap that leaves 85% blocks registration."""

    cog = tmp_path / "ortho.tif"
    _cog(cog, gap_rows=gap_rows)
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    product = {
        "public_asset_uri": str(cog),
        "block_id": "H4",
        "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/H4/2026-07-27/m3m/example/",
    }
    execution: dict[str, object] = {"state": "awaiting_public_cog", "report_paths": {}}

    accepted = coverage.gate_cog_coverage(product, execution, tmp_path, "example")

    assert accepted is (expected == "passed")
    report = json.loads(Path(execution["report_paths"]["cog_coverage_review"]).read_text())
    assert report["status"] == expected
    assert report["mask_source"] == "alpha"
    assert report["policy"]["min_valid_fraction"] == 0.90
    assert report["measurements"][0]["boundary_id"] == "vineyard_block:h4"
    if expected == "failed":
        assert execution["state"] == "failed"
        assert report["measurements"][0]["valid_fraction"] < 0.90
    else:
        assert execution["state"] == "awaiting_public_cog"
        assert report["measurements"][0]["valid_fraction"] >= 0.90


def test_missing_boundary_fails_before_catalog_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """A product without an assigned boundary cannot claim full coverage."""

    monkeypatch.setattr(
        coverage,
        "load_postgis_boundary_records",
        lambda: (_ for _ in ()).throw(AssertionError("unexpected read")),
    )
    review = coverage.review_cog_coverage({"public_asset_uri": "https://example.test/cog.tif"})
    assert review["status"] == "failed"
    assert review["reason"] == "cog_boundary_missing"


def test_boundary_area_outside_cog_counts_as_uncovered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cropped COG with solid alpha cannot pass half a mapped block."""

    cog = tmp_path / "cropped.tif"
    _cog(cog, gap_rows=0, footprint_width=0.5)
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    review = coverage.review_cog_coverage(
        {
            "public_asset_uri": str(cog),
            "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/H4/2026-07-27/m3m/example/",
        }
    )
    assert review["status"] == "failed"
    assert review["reason"] == "cog_boundary_coverage_incomplete"
    assert review["measurements"][0]["valid_fraction"] == pytest.approx(0.5)


def test_nodata_mask_counts_area_outside_cog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A raster with nodata and no alpha also counts a cropped boundary as empty."""

    cog = tmp_path / "nodata.tif"
    with rasterio.open(
        cog,
        "w",
        driver="GTiff",
        width=100,
        height=100,
        count=1,
        dtype="uint8",
        nodata=0,
        crs="EPSG:4326",
        transform=Affine(0.005, 0, 0, 0, -0.01, 1),
    ) as dataset:
        dataset.write(np.full((100, 100), 120, dtype="uint8"), 1)
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    review = coverage.review_cog_coverage(
        {
            "public_asset_uri": str(cog),
            "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/H4/2026-07-27/m3m/example/",
        }
    )
    assert review["status"] == "failed"
    assert review["mask_source"] == "nodata"
    assert review["measurements"][0]["valid_fraction"] == pytest.approx(0.5)


@pytest.mark.parametrize("gap_rows,expected", [(0, "passed"), (5, "passed"), (15, "failed")])
def test_internal_mask_counts_four_band_valid_pixels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gap_rows: int, expected: str
) -> None:
    """A four-band COG mask controls coverage without an alpha or nodata value."""

    cog = tmp_path / "internal-mask.tif"
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK="YES"):
        with rasterio.open(
            cog,
            "w",
            driver="GTiff",
            width=100,
            height=100,
            count=4,
            dtype="float32",
            crs="EPSG:4326",
            transform=Affine(0.01, 0, 0, 0, -0.01, 1),
        ) as dataset:
            dataset.write(np.full((4, 100, 100), 0.2, dtype="float32"))
            mask = np.full((100, 100), 255, dtype="uint8")
            mask[:gap_rows] = 0
            dataset.write_mask(mask)
    with rasterio.open(cog) as dataset:
        assert MaskFlags.per_dataset in dataset.mask_flag_enums[0]
        assert dataset.count == 4 and dataset.nodata is None
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    review = coverage.review_cog_coverage(
        {
            "public_asset_uri": str(cog),
            "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/example/",
        }
    )
    assert review["status"] == expected
    assert review["mask_source"] == "internal_mask"
    if expected == "failed":
        assert review["measurements"][0]["valid_fraction"] < 0.90
    else:
        assert review["measurements"][0]["valid_fraction"] >= 0.90


def test_ugcs_folder_aliases_resolve_to_typed_route_boundaries() -> None:
    """A legacy block_id cannot turn a Big route into a vineyard block."""

    records = [
        {
            "boundary_id": f"ugcs_route_boundary:big-{number}-still-boundary",
            "boundary_name": f"Big {number}/Still boundary",
            "boundary_type": "ugcs_route_boundary",
        }
        for number in (2, 3, 4)
    ]
    for folder, expected in (("Big-2", 1), ("Big-2+Big-3+Big-4", 3)):
        product = {
            "block_id": "Big-2" if expected == 1 else "",
            "ihv_storage_prefix": f"IHV/PUBLISHED/UGCS/{folder}/2026-06-17/m3m/example/",
        }
        candidates = coverage._boundary_candidates(product)
        ids = coverage._boundary_ids(candidates, records)
        assert len(ids) == expected
        assert all(value.startswith("ugcs_route_boundary:") for value in ids)


@pytest.mark.parametrize("footprint_width,expected", [(1.0, "passed"), (0.5, "failed")])
def test_grouped_block_folder_checks_each_block(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    footprint_width: float,
    expected: str,
) -> None:
    """A Cb and Cc product needs valid pixels inside each separate block."""

    cog = tmp_path / "grouped.tif"
    _cog(cog, gap_rows=0, footprint_width=footprint_width)
    records = []
    for name, left, right in (("Cb", 0, 0.5), ("Cc", 0.5, 1)):
        records.append(
            {
                "boundary_id": f"vineyard_block:{name.lower()}",
                "boundary_name": name,
                "boundary_type": "vineyard_block",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[left, 0], [right, 0], [right, 1], [left, 1], [left, 0]]],
                },
            }
        )
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: records)
    review = coverage.review_cog_coverage(
        {
            "public_asset_uri": str(cog),
            "block_id": "Cb+Cc",
            "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/Cb+Cc/2026-02-08/m3m/example/",
        }
    )

    assert review["status"] == expected
    assert review["boundary_ids"] == ["vineyard_block:cb", "vineyard_block:cc"]
    assert coverage._boundary_candidates({"block_id": "Cb+Cc"}) == [
        ("vineyard_block", "Cb"),
        ("vineyard_block", "Cc"),
    ]
    assert (
        coverage._boundary_ids(
            coverage._boundary_candidates({"block_id": "Cb+Cc"}), records[:1]
        )
        == []
    )
    assert [item["boundary_id"] for item in review["measurements"]] == review["boundary_ids"]
    if expected == "failed":
        assert review["reason"] == "cog_boundary_coverage_incomplete"
        assert review["measurements"][0]["valid_fraction"] == 1.0
        assert review["measurements"][1]["valid_fraction"] == 0.0
    else:
        assert all(item["valid_fraction"] == 1.0 for item in review["measurements"])


def test_failed_coverage_prevents_catalog_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reachable COG with incomplete boundary coverage remains unregistered."""

    cog = tmp_path / "ortho.tif"
    _cog(cog, gap_rows=10)
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    monkeypatch.setattr(registration, "_public_asset_is_available", lambda _uri: True)
    monkeypatch.setattr(registration, "_gate_odm_geometry", lambda *_args: True)
    monkeypatch.setattr(
        registration,
        "_verify_public_cog",
        lambda *_args: {"status": "verified", "spatial_metadata": {}},
    )
    monkeypatch.setattr(
        registration,
        "_catalog_store",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("catalog write reached")),
    )

    class Transition:
        """Provide the publication values used by the registration owner."""

        entry = {"asset_class": "drone_multispectral", "dataset_id": "example"}
        execution: dict[str, object] = {
            "state": "awaiting_public_cog",
            "report_paths": {},
        }
        product = {
            "public_asset_uri": str(cog),
            "block_id": "H4",
            "ihv_storage_prefix": "IHV/PUBLISHED/BLOCKS/H4/2026-07-27/m3m/example/",
        }
        context = SimpleNamespace(report_directory=tmp_path, titiler_url="")
        dataset_id = "example"

        def result(self) -> dict[str, str]:
            """Return the current durable state."""

            return {"dataset_id": self.dataset_id, "state": str(self.execution["state"])}

    transition = Transition()
    assert registration.register_publication(transition)["state"] == "failed"
    assert transition.execution["reason"] == "cog_boundary_coverage_incomplete"


def test_survey_requires_a_complete_field_and_labels_partial_route(tmp_path, monkeypatch):
    """A half-route mosaic is useful only when a declared physical field is complete."""
    cog = tmp_path / "partial.tif"
    _cog(cog, gap_rows=50)
    route = dict(
        _record(),
        boundary_id="route:big2",
        boundary_type="ugcs_route_boundary",
        boundary_name="Big 2/Still boundary",
    )
    field = dict(
        _record(),
        boundary_id="field:l",
        boundary_name="L",
        geometry={
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 0.4], [0, 0.4], [0, 0]]],
        },
    )
    monkeypatch.setattr(coverage, "_GRID_SIZE", 256)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [route, field])
    product = dict(
        public_asset_uri=str(cog),
        route_boundary_id="Big 2/Still boundary",
        processing_metadata={
            "survey_area": {
                "route_boundary_id": "Big 2/Still boundary",
                "version": "a" * 64,
                "eligible_fields": ["L"],
            }
        },
    )
    review = coverage.review_cog_coverage(product)
    assert review["status"] == "passed"
    assert review["survey_coverage"] == "partial"
    assert review["complete_fields"] == ["L"]
    assert 0 <= review["map_sample_point"][1] <= 0.4
    _cog(cog, gap_rows=90)
    assert coverage.review_cog_coverage(product)["status"] == "failed"


def test_survey_does_not_accept_a_complete_route_without_a_complete_field(
    tmp_path, monkeypatch
):
    """A field outside the raster cannot be made complete by route pixels."""
    cog = tmp_path / "route.tif"
    _cog(cog, gap_rows=0)
    route = dict(
        _record(),
        boundary_id="route:big2",
        boundary_type="ugcs_route_boundary",
        boundary_name="Big 2/Still boundary",
    )
    field = dict(
        _record(),
        boundary_id="field:l",
        boundary_name="L",
        geometry={
            "type": "Polygon",
            "coordinates": [[[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]]],
        },
    )
    monkeypatch.setattr(coverage, "_GRID_SIZE", 256)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [route, field])
    product = dict(
        public_asset_uri=str(cog),
        route_boundary_id="Big 2/Still boundary",
        processing_metadata={
            "survey_area": {
                "route_boundary_id": "Big 2/Still boundary",
                "version": "a" * 64,
                "eligible_fields": ["L"],
            }
        },
    )
    assert coverage.review_cog_coverage(product)["status"] == "failed"


def test_survey_measures_each_big_route_that_its_published_folder_names(tmp_path, monkeypatch):
    """A route-group product has no single route, so its published folder names the routes."""
    cog = tmp_path / "group.tif"
    _cog(cog, gap_rows=50)
    big2 = dict(
        _record(),
        boundary_id="route:big2",
        boundary_type="ugcs_route_boundary",
        boundary_name="Big 2/Still boundary",
    )
    big3 = dict(
        big2,
        boundary_id="route:big3",
        boundary_name="Big 3/Still boundary",
        geometry={
            "type": "Polygon",
            "coordinates": [[[2, 0], [3, 0], [3, 1], [2, 1], [2, 0]]],
        },
    )
    field = dict(
        _record(),
        boundary_id="field:l",
        boundary_name="L",
        geometry={
            "type": "Polygon",
            "coordinates": [[[0, 0], [1, 0], [1, 0.4], [0, 0.4], [0, 0]]],
        },
    )
    monkeypatch.setattr(coverage, "_GRID_SIZE", 256)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [big2, big3, field])
    product = dict(
        public_asset_uri=str(cog),
        ihv_storage_prefix="IHV/PUBLISHED/UGCS/Big-2+Big-3/2026-03-26/m3m/mission-big-2-big-3/",
        processing_metadata={
            "survey_area": {
                "route_boundary_id": "Big 2/Still boundary+Big 3/Still boundary",
                "version": "a" * 64,
                "eligible_fields": ["L"],
            }
        },
    )
    review = coverage.review_cog_coverage(product)
    assert review["status"] == "passed"
    assert review["boundary_ids"] == ["route:big2", "route:big3", "field:l"]
    assert review["complete_fields"] == ["L"]
    assert review["survey_coverage"] == "partial"


@pytest.mark.parametrize(
    ("folder", "area"),
    [
        pytest.param("Ca-Cc", "Big 2/Still boundary", id="other-route"),
        pytest.param("Big-2+Ca-Cc", "Big 2/Still boundary", id="group-with-other-route"),
        pytest.param("Big-3", "Big 2/Still boundary", id="record-names-another-route"),
        pytest.param(
            "Big-3+Big-2", "Big 2/Still boundary+Big 3/Still boundary", id="unsorted-group"
        ),
    ],
)
def test_survey_identity_needs_its_area_in_its_published_folder(monkeypatch, folder, area):
    """A survey whose folder does not name its recorded area fails before any boundary read."""
    monkeypatch.setattr(
        coverage, "load_postgis_boundary_records", lambda: pytest.fail("boundary read")
    )
    product = dict(
        public_asset_uri="unread.tif",
        route_boundary_id="Big 2/Still boundary",
        ihv_storage_prefix=f"IHV/PUBLISHED/UGCS/{folder}/2026-03-26/m3m/mission/",
        processing_metadata={
            "survey_area": {
                "route_boundary_id": area,
                "version": "a" * 64,
                "eligible_fields": ["L"],
            }
        },
    )
    assert coverage.review_cog_coverage(product) == {
        "status": "failed",
        "reason": "cog_survey_identity_invalid",
    }


RERUN_PREFIX = "IHV/PUBLISHED/BLOCKS/H4/2025-12-16/m3m/DJI_008/derivatives/odm-pose-1224b/"


def _rerun_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, new: float, old: float | None
) -> tuple[bool, dict[str, object], dict[str, object]]:
    """Gate a rerun COG that covers ``new`` of its block against a map that covers ``old``.

    Each COG lies inside the block, so its width is its valid fraction. ``old`` None is a
    first product, with no map to replace.
    """

    _cog(tmp_path / "new.tif", gap_rows=0, footprint_width=new)
    replaced = None
    if old is not None:
        _cog(tmp_path / "old.tif", gap_rows=0, footprint_width=old)
        replaced = {
            "dataset_id": "derived-odm-h4-202512161357-008",
            "public_asset_uri": str(tmp_path / "old.tif"),
            "storage_uri": "s3://ihv-cenic/old.tif",
            "alternate_maps": [],
        }
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    product = {
        "public_asset_uri": str(tmp_path / "new.tif"),
        "ihv_storage_prefix": RERUN_PREFIX,
    }
    execution: dict[str, object] = {"state": "awaiting_public_cog", "report_paths": {}}
    accepted = coverage.gate_cog_coverage(
        product, execution, tmp_path, "rerun", replaced_map=replaced
    )
    report = json.loads(
        Path(str(execution["report_paths"]["cog_coverage_review"])).read_text()
    )
    return accepted, execution, report


@pytest.mark.parametrize(
    ("new", "old", "expected"),
    [
        pytest.param(0.28, 0.28, "passed", id="h5-as-before"),
        pytest.param(0.024, 0.025, "passed", id="cd-a-little-less"),
        pytest.param(0.28, 0.20, "passed", id="h5-more-than-before"),
        pytest.param(0.14, 0.28, "failed", id="h5-broken-at-half"),
        pytest.param(0.0125, 0.025, "failed", id="cd-broken-at-half"),
        pytest.param(0.25, 0.28, "failed", id="h5-past-the-tolerance"),
        pytest.param(0.92, 1.0, "passed", id="full-block-at-the-floor"),
        pytest.param(0.85, 1.0, "failed", id="full-block-under-the-floor"),
    ],
)
def test_a_rerun_is_held_to_the_map_that_it_replaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, new: float, old: float, expected: str
) -> None:
    """A rerun of a partial set passes at the old coverage less 5%, or at the 90% floor."""

    accepted, execution, report = _rerun_gate(tmp_path, monkeypatch, new, old)

    assert accepted is (expected == "passed")
    assert report["status"] == expected
    assert execution["state"] == ("failed" if expected == "failed" else "awaiting_public_cog")
    assert report["policy"]["rerun_tolerance"] == 0.05
    measurement = report["measurements"][0]
    assert measurement["valid_fraction"] == pytest.approx(new)
    assert measurement["replaced_valid_fraction"] == pytest.approx(old)
    assert measurement["required_valid_fraction"] == pytest.approx(min(0.90, old * 0.95))
    replaced = report["replaced_map"]
    assert replaced["dataset_id"] == "derived-odm-h4-202512161357-008"
    assert replaced["mask_source"] == "alpha"
    assert replaced["measurements"][0]["boundary_id"] == "vineyard_block:h4"
    assert replaced["measurements"][0]["valid_fraction"] == pytest.approx(old)


def test_a_first_product_keeps_the_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A product that replaces no map fails at half of its block, with no old map measured."""

    accepted, execution, report = _rerun_gate(tmp_path, monkeypatch, 0.5, None)

    assert accepted is False
    assert (execution["state"], execution["reason"]) == (
        "failed",
        "cog_boundary_coverage_incomplete",
    )
    assert report["measurements"][0]["valid_fraction"] == pytest.approx(0.5)
    assert "replaced_map" not in report
    assert "required_valid_fraction" not in report["measurements"][0]


@pytest.mark.parametrize(("new", "expected"), [(0.28, "unavailable"), (0.95, "passed")])
def test_a_rerun_waits_when_the_old_map_does_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, new: float, expected: str
) -> None:
    """An old map that does not read holds a short rerun for a later tick, and fails none."""

    _cog(tmp_path / "new.tif", gap_rows=0, footprint_width=new)
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    product = {
        "public_asset_uri": str(tmp_path / "new.tif"),
        "ihv_storage_prefix": RERUN_PREFIX,
    }
    execution: dict[str, object] = {"state": "awaiting_public_cog", "report_paths": {}}
    replaced = {"dataset_id": "old", "public_asset_uri": str(tmp_path / "gone.tif")}

    accepted = coverage.gate_cog_coverage(
        product, execution, tmp_path, "rerun", replaced_map=replaced
    )

    assert accepted is (expected == "passed")
    assert execution["state"] == "awaiting_public_cog"
    report = json.loads(
        Path(str(execution["report_paths"]["cog_coverage_review"])).read_text()
    )
    assert report["status"] == expected
    assert report["replaced_map"]["reason"] == "cog_coverage_read_error"
    assert report["measurements"][0]["required_valid_fraction"] == 0.90
    if expected == "unavailable":
        assert execution["reason"] == "cog_replaced_map_read_error"


def test_registration_holds_a_rerun_to_its_published_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The registration owner gives the gate the ``published_map`` of the entry."""

    seen: list[object] = []

    def gate(*_args: object, replaced_map: object = None) -> bool:
        seen.append(replaced_map)
        return False

    monkeypatch.setattr(registration, "_public_asset_is_available", lambda _uri: True)
    monkeypatch.setattr(registration, "_gate_odm_geometry", lambda *_args: True)
    monkeypatch.setattr(
        registration,
        "_verify_public_cog",
        lambda *_args: {"status": "verified", "spatial_metadata": {}},
    )
    monkeypatch.setattr(registration, "_gate_cog_coverage", gate)
    published = {"dataset_id": "derived-odm-h4-202512161357-008", "public_asset_uri": "old"}
    transition = SimpleNamespace(
        entry={"dataset_id": "rerun", "published_map": published},
        execution={"state": "awaiting_public_cog", "report_paths": {}},
        product={"public_asset_uri": "new"},
        context=SimpleNamespace(report_directory=tmp_path, titiler_url=""),
        dataset_id="rerun",
        result=lambda: {"dataset_id": "rerun", "state": "awaiting_public_cog"},
    )

    registration.register_publication(transition)

    assert seen == [published]


def _broken_cog(path: Path) -> None:
    """Write a float COG with no alpha band, internal mask, or nodata, as H4 _007 was."""

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=100,
        height=100,
        count=4,
        dtype="float32",
        crs="EPSG:4326",
        transform=Affine(0.01, 0, 0, 0, -0.01, 1),
    ) as dataset:
        for band in (1, 2, 3, 4):
            dataset.write(np.full((100, 100), 0.2, dtype="float32"), band)


@pytest.mark.parametrize(("gap_rows", "expected"), [(23, "passed"), (100, "failed")])
def test_a_rerun_replaces_a_broken_map_below_the_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gap_rows: int, expected: str
) -> None:
    """A map that the review cannot measure is broken, so a rerun of it needs no floor.

    The rerun of H4 2025-12-16 _007 covered 77% of H4, and the map that it replaces had no
    validity mask. A rerun that covers none of its block still fails.
    """

    _cog(tmp_path / "new.tif", gap_rows=gap_rows)
    _broken_cog(tmp_path / "old.tif")
    monkeypatch.setattr(coverage, "_GRID_SIZE", 128)
    monkeypatch.setattr(coverage, "load_postgis_boundary_records", lambda: [_record()])
    product = {
        "public_asset_uri": str(tmp_path / "new.tif"),
        "ihv_storage_prefix": RERUN_PREFIX,
    }
    execution: dict[str, object] = {"state": "awaiting_public_cog", "report_paths": {}}
    replaced = {"dataset_id": "old", "public_asset_uri": str(tmp_path / "old.tif")}

    accepted = coverage.gate_cog_coverage(
        product, execution, tmp_path, "rerun", replaced_map=replaced
    )

    assert accepted is (expected == "passed")
    report = json.loads(
        Path(str(execution["report_paths"]["cog_coverage_review"])).read_text()
    )
    assert report["status"] == expected
    assert report["replaced_map"]["reason"] == "cog_validity_mask_missing"
    measurement = report["measurements"][0]
    assert measurement["valid_fraction"] == pytest.approx(1 - gap_rows / 100, abs=0.01)
    assert measurement["replaced_valid_fraction"] is None
    assert measurement["required_valid_fraction"] == 0.0
