"""Check that poor ODM camera geometry blocks COG and catalog publication."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from botocore.exceptions import ClientError
import pytest

import ingestion.direct_odm_batch_publication as publication
import ingestion.direct_odm_batch_registration as registration
import ingestion.direct_odm_geometry_review as geometry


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


def _stats(average: float, ce90: float) -> bytes:
    """Build the two reported camera-to-GPS metrics required for publication."""

    return json.dumps(
        {
            "gps_errors": {"average_error": average, "ce90": ce90},
            "reconstruction_statistics": {
                "has_gps": True,
                "reconstructed_shots_count": 1927,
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
    "field,value",
    [
        ("has_gps", "false"),
        ("reconstructed_shots_count", True),
        ("average_error", "1.0"),
        ("average_error", 10**400),
    ],
)
def test_malformed_odm_statistics_fail_closed(monkeypatch, field: str, value: Any) -> None:
    """Only numeric report metrics and a real GPS reconstruction pass."""

    stats = json.loads(_stats(1.0, 2.0))
    owner = (
        stats["reconstruction_statistics"]
        if field in {"has_gps", "reconstructed_shots_count"}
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
