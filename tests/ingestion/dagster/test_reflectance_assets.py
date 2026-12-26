"""The Dagster reflectance scale and check assets: config, run metadata, and failures."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

dagster = pytest.importorskip("dagster")

from ingestion.dagster.direct_odm import reflectance_assets as assets  # noqa: E402
from ingestion.odm.direct import reflectance_scale as scale  # noqa: E402
from ingestion.odm.direct import reflectance_scale_batch as batch  # noqa: E402
from ingestion.odm.direct import reflectance_verify  # noqa: E402


class _Runtime:
    """A fake catalog whose single-flight query lists two maps, one of several flights."""

    def __init__(self) -> None:
        self.closed = False
        self.queries: list[str] = []
        cursor = SimpleNamespace(
            execute=lambda query, params=None: self.queries.append(query),
            fetchall=lambda: [("big-3",), ("two-flights",)],
        )

        @contextmanager
        def open_cursor():
            yield cursor

        self.store = SimpleNamespace(
            schema="map_catalog",
            connection=SimpleNamespace(cursor=open_cursor, rollback=lambda: None),
        )

    def record(self, dataset_id: str) -> dict[str, Any]:
        return {"dataset_id": dataset_id, "processing_metadata": {}}

    def plan(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "two-flights":
            raise scale.ScaleRefusal("several_flights", "the map holds 2 flights")
        return {
            "dataset_id": dataset_id,
            "bucket": "ihv-cenic",
            "source_key": "X/odm_orthophoto.cog.tif",
            "scaled_key": f"X/{scale.SCALED_NAME}",
            "receipt_key": f"X/{scale.RECEIPT_NAME}",
            "storage_uri": f"s3://ihv-cenic/X/{scale.SCALED_NAME}",
            "factors": {"G": 5.4, "R": 5.2, "RE": 4.9, "NIR": 4.3},
            "method": "panel",
            "match": "stem",
            "flight": "UGCS/Big-3/2026-05-27/m3m/DJI_202605271438_005",
        }

    def exists(self, bucket: str, key: str) -> bool:
        return False

    def close(self) -> None:
        self.closed = True


def _materialize(asset: Any, config: dict[str, Any]) -> Any:
    return dagster.materialize(
        [asset],
        run_config={"ops": {asset.op.name: {"config": config}}},
        raise_on_error=False,
    )


def _metadata(result: Any, name: str) -> dict[str, Any]:
    events = result.get_asset_materialization_events() or []
    if events:
        return dict(events[0].materialization.metadata)
    failure = next(event for event in result.all_events if event.is_step_failure)
    return dict(failure.step_failure_data.user_failure_data.metadata)


def test_a_dry_run_of_all_single_flight_maps_lists_the_refused_ones(monkeypatch) -> None:
    """The run reads the catalog, refuses the multi-flight map, and writes nothing."""
    runtime = _Runtime()
    monkeypatch.setattr(assets, "_runtime", lambda: runtime)
    result = _materialize(assets.map_reflectance_scale, {"all_single_flight": True})
    assert result.success
    metadata = _metadata(result, "map_reflectance_scale")
    assert metadata["counts"].value == {"refused": 1, "would_scale": 1}
    assert "two-flights | several_flights" in metadata["refused"].value
    assert metadata["dry_run"].value is True
    assert "processing_state = 'published'" in runtime.queries[0]
    assert runtime.closed


def test_a_dry_run_of_all_scaled_maps_reads_the_scaled_query(monkeypatch) -> None:
    """``all_scaled`` takes the maps of the post-ODM scale, to scale again where needed."""
    runtime = _Runtime()
    monkeypatch.setattr(assets, "_runtime", lambda: runtime)
    result = _materialize(assets.map_reflectance_scale, {"all_scaled": True})
    assert result.success
    assert _metadata(result, "map_reflectance_scale")["counts"].value == {
        "refused": 1,
        "would_scale": 1,
    }
    assert "post_odm_band_scale" in runtime.queries[0]


@pytest.mark.parametrize(
    "config",
    [
        {"dataset_ids": ["big-3"], "all_single_flight": True},
        {"all_single_flight": True, "all_scaled": True},
        {"dataset_ids": ["big-3"], "all_scaled": True},
        {},
        {"dataset_ids": ["big-3"], "dry_run": False, "image": ""},
        {"dataset_ids": ["big-3"], "limit": 0},
    ],
)
def test_a_config_without_one_choice_of_maps_an_image_or_a_limit_fails(
    monkeypatch, config: dict[str, Any]
) -> None:
    """Datasets or all maps, an image to write, and a positive limit."""
    monkeypatch.setattr(assets, "_runtime", _Runtime)
    assert not _materialize(assets.map_reflectance_scale, config).success


def test_a_failed_scale_fails_the_run_with_the_results(monkeypatch) -> None:
    """A map whose Job failed makes the run fail, and its result stays in the metadata."""
    monkeypatch.setattr(assets, "_runtime", _Runtime)
    monkeypatch.setattr(assets, "_batch_api", lambda: object())
    seen: dict[str, Any] = {}

    def scale_maps(runtime, api, dataset_ids, settings):
        seen.update(ids=list(dataset_ids), settings=settings)
        return {
            "counts": {"scale_failed": 1},
            "maps": [{"dataset_id": "big-3", "status": "scale_failed", "job": "j"}],
        }

    monkeypatch.setattr(batch, "scale_maps", scale_maps)
    result = _materialize(
        assets.map_reflectance_scale,
        {"dataset_ids": ["big-3"], "dry_run": False, "image": "registry/map@sha256:a"},
    )
    assert not result.success
    assert "big-3 | scale_failed" in _metadata(result, "map_reflectance_scale")["maps"].value
    assert seen["ids"] == ["big-3"] and seen["settings"].dry_run is False
    assert seen["settings"].batch_id.startswith("dagster-")


@pytest.mark.parametrize(("status", "success"), [("pass", True), ("flag", False)])
def test_the_check_run_fails_on_a_flag(monkeypatch, status: str, success: bool) -> None:
    """The check results are metadata; a flagged map fails the run."""
    monkeypatch.setattr(assets, "_runtime", _Runtime)
    calls: dict[str, Any] = {}

    def verify(runtime, *, dataset_ids, seam_pairs, loo):
        calls.update(ids=dataset_ids, pairs=seam_pairs, loo=loo)
        check = {"check": "rows", "dataset_id": "big-3", "status": status}
        return {"checks": [check], "counts": {status: 1}}

    monkeypatch.setattr(reflectance_verify, "verify", verify)
    result = _materialize(
        assets.map_reflectance_verify,
        {"dataset_ids": ["big-3"], "seam_pairs": [["a", "b"]]},
    )
    assert result.success is success
    assert _metadata(result, "map_reflectance_verify")["counts"].value == {status: 1}
    assert calls == {"ids": ["big-3"], "pairs": [["a", "b"]], "loo": True}


def test_a_seam_pair_needs_two_maps(monkeypatch) -> None:
    """A pair of one dataset is a config fault."""
    monkeypatch.setattr(assets, "_runtime", _Runtime)
    result = _materialize(assets.map_reflectance_verify, {"seam_pairs": [["a"]]})
    assert not result.success
