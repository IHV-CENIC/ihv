"""Check that poor ODM camera geometry blocks COG and catalog publication."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from botocore.exceptions import ClientError
import pytest

import ingestion.odm.direct_odm_batch_publication as publication
import ingestion.odm.direct_odm_batch_registration as registration
import ingestion.odm.direct_odm_geometry_review as geometry


_ENTRY = {
    "asset_class": "drone_multispectral",
    "dataset_id": "drone-multispectral-example",
    "set_prefix": "IHV/SORTED/UGCS/Big-1/2026-07-27/m3m/example",
}


class _S3Client:
    """Return one saved ODM report or a selected transport failure."""

    def __init__(self, stats: bytes | Exception) -> None:
        self.stats = stats

    def get_object(self, **_kwargs: Any) -> dict[str, io.BytesIO]:
        """Return a closeable report body."""

        if isinstance(self.stats, Exception):
            raise self.stats
        return {"Body": io.BytesIO(self.stats)}


def _stats(
    average: float,
    ce90: float,
    *,
    initial_shots: int = 1927,
    reconstructed_shots: int = 1927,
    components: int = 1,
) -> bytes:
    """Build the reported reconstruction and camera-to-GPS metrics."""

    return json.dumps(
        {
            "gps_errors": {"average_error": average, "ce90": ce90},
            "reconstruction_statistics": {
                "has_gps": True,
                "initial_shots_count": initial_shots,
                "reconstructed_shots_count": reconstructed_shots,
                "components": components,
            },
        }
    ).encode()


class _Transition:
    """Expose the state and result surface used by publication owners."""

    def __init__(self, report_directory: Path) -> None:
        self.entry = dict(_ENTRY)
        self.execution: dict[str, Any] = {
            "state": "workspace_upload_submitted",
            "report_paths": {},
        }
        self.context = SimpleNamespace(
            report_directory=report_directory,
            submit=True,
            batch_id="quality-gate-test",
            batch_api=object(),
        )
        self.product: dict[str, Any] = {"public_asset_uri": "https://example.test/cog.tif"}
        self.plan: dict[str, Any] = {}

    @property
    def dataset_id(self) -> str:
        """Return the planned dataset ID."""

        return str(self.entry["dataset_id"])

    @property
    def state(self) -> str:
        """Return the current durable state."""

        return str(self.execution["state"])

    def result(self) -> dict[str, str]:
        """Return the controller tick result."""

        return {"dataset_id": self.dataset_id, "state": self.state}


def test_uploaded_geometry_report_screens_known_good_and_july27_metrics(monkeypatch) -> None:
    """A July 27 scale disagreement fails while the other combined-group range passes."""

    cases = [
        (0.268, 0.434, "passed"),
        (0.874, 1.369, "passed"),
        (0.350, 0.536, "passed"),
        (3.648, 5.077, "passed"),
        (26.104, 44.871, "failed"),
    ]
    for average, ce90, status in cases:
        monkeypatch.setattr(
            geometry,
            "review_action_s3_client",
            lambda _endpoint, data=_stats(average, ce90): _S3Client(data),
        )
        review = geometry.review_odm_geometry(_ENTRY)
        assert review["status"] == status
        assert review["metrics"]["average_gps_error_m"] == average
        assert review["metrics"]["gps_ce90_m"] == ce90
        assert review["metrics"]["reconstructed_shot_ratio"] == 1.0
        assert review["source_uri"].endswith(
            "/IHV/PUBLISHED/UGCS/Big-1/2026-07-27/m3m/example/"
            "derivatives/odm/odm_report/stats.json"
        )


def test_bad_geometry_prevents_cog_job_and_catalog_registration(
    tmp_path: Path, monkeypatch
) -> None:
    """A successful upload cannot advance a failed review to either public stage."""

    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(_stats(26.104, 44.871)),
    )
    monkeypatch.setattr(
        publication._kubernetes,
        "observe_job",
        lambda *_args, **_kwargs: SimpleNamespace(state="succeeded"),
    )
    submitted: list[dict[str, Any]] = []
    monkeypatch.setattr(
        publication._kubernetes,
        "submit_job",
        lambda *_args, **_kwargs: submitted.append({}),
    )
    transition = _Transition(tmp_path)
    assert publication.advance_publication_state(transition) == {
        "dataset_id": transition.dataset_id,
        "state": "failed",
    }
    assert submitted == []
    report_path = Path(transition.execution["report_paths"]["geometry_review"])
    assert json.loads(report_path.read_text())["reason"] == "odm_gps_error_exceeds_limit"

    transition.execution["state"] = "awaiting_public_cog"
    monkeypatch.setattr(
        registration,
        "_public_asset_is_available",
        lambda _uri: True,
    )
    monkeypatch.setattr(
        registration,
        "_verify_public_cog",
        lambda *_args: (_ for _ in ()).throw(AssertionError("publication reached")),
    )
    assert registration.register_publication(transition)["state"] == "failed"


def test_transport_error_waits_and_missing_report_fails(tmp_path: Path, monkeypatch) -> None:
    """A retryable read error differs from an absent uploaded report."""

    transition = _Transition(tmp_path)
    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(TimeoutError("temporary S3 fault")),
    )
    assert not geometry.gate_odm_geometry(transition.entry, transition.execution, tmp_path)
    assert transition.execution["state"] == "workspace_upload_submitted"
    assert transition.execution["reason"] == "odm_geometry_stats_read_error"

    missing = ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")
    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(missing),
    )
    assert not geometry.gate_odm_geometry(transition.entry, transition.execution, tmp_path)
    assert transition.execution["state"] == "failed"
    assert transition.execution["reason"] == "odm_geometry_stats_missing"


@pytest.mark.parametrize(
    "asset_class,shots,components,expected",
    [
        ("drone_rgb_image", 90, 1, "passed"),
        ("drone_rgb_image", 89, 1, "failed"),
        ("drone_multispectral", 89, 1, "failed"),
        ("drone_multispectral", 100, 2, "failed"),
    ],
)
def test_reconstruction_completeness_screens_both_image_classes(
    monkeypatch, asset_class: str, shots: int, components: int, expected: str
) -> None:
    """Both image classes need at least 90% of shots in one component."""

    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(
            _stats(
                0.4, 0.5, initial_shots=100, reconstructed_shots=shots, components=components
            )
        ),
    )
    review = geometry.review_odm_geometry({**_ENTRY, "asset_class": asset_class})
    assert review["status"] == expected
    assert review["metrics"]["reconstructed_shot_ratio"] == shots / 100
    if expected == "failed":
        assert review["reason"] == "odm_reconstruction_incomplete"


def test_rgb_incomplete_reconstruction_blocks_cog_and_catalog(
    tmp_path: Path, monkeypatch
) -> None:
    """RGB products cannot bypass the new screen on the way to publication."""

    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(
            _stats(0.4, 0.5, initial_shots=100, reconstructed_shots=89)
        ),
    )
    monkeypatch.setattr(
        publication._kubernetes,
        "observe_job",
        lambda *_args, **_kwargs: SimpleNamespace(state="succeeded"),
    )
    monkeypatch.setattr(
        publication._kubernetes,
        "submit_job",
        lambda *_args, **_kwargs: pytest.fail("COG Job submitted"),
    )
    transition = _Transition(tmp_path)
    transition.entry["asset_class"] = "drone_rgb_image"
    assert publication.advance_publication_state(transition)["state"] == "failed"
    assert transition.execution["reason"] == "odm_reconstruction_incomplete"

    transition.execution["state"] = "awaiting_public_cog"
    monkeypatch.setattr(registration, "_public_asset_is_available", lambda _uri: True)
    monkeypatch.setattr(
        registration,
        "_verify_public_cog",
        lambda *_args: pytest.fail("catalog verification reached"),
    )
    assert registration.register_publication(transition)["state"] == "failed"


@pytest.mark.parametrize(
    "field,value",
    [
        ("has_gps", "false"),
        ("initial_shots_count", True),
        ("reconstructed_shots_count", True),
        ("components", 0),
        ("average_error", "1.0"),
        ("average_error", 10**400),
    ],
)
def test_malformed_odm_statistics_fail_closed(monkeypatch, field: str, value: Any) -> None:
    """Only numeric report metrics and a real GPS reconstruction pass."""

    stats = json.loads(_stats(1.0, 2.0))
    owner = (
        stats["reconstruction_statistics"]
        if field
        in {"has_gps", "initial_shots_count", "reconstructed_shots_count", "components"}
        else stats["gps_errors"]
    )
    owner[field] = value
    monkeypatch.setattr(
        geometry,
        "review_action_s3_client",
        lambda _endpoint: _S3Client(json.dumps(stats).encode()),
    )
    review = geometry.review_odm_geometry(_ENTRY)
    assert review["status"] == "failed"
    assert review["reason"] == "odm_geometry_stats_invalid"
