"""Tests for ScaleODM-backed OpenDroneMap submission reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from map.ingestion import scaleodm_client
from map.ingestion import scaleodm_submission
from map.ingestion.cli import main as ingestion_main
from map.ingestion.scaleodm_client import (
    ScaleODMClient,
    ScaleODMTaskRequest,
    build_scaleodm_task_request,
)
from map.ingestion.scaleodm_submission import build_scaleodm_submission_report


class _FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


class _FakeClient:
    base_url = "http://scaleodm.internal"

    def __init__(self) -> None:
        self.requests: list[ScaleODMTaskRequest] = []

    def create_task(self, task: ScaleODMTaskRequest) -> dict[str, Any]:
        self.requests.append(task)
        return {"uuid": "scaleodm-task-123"}


def test_scaleodm_task_request_uses_s3_prefixes_and_multispectral_calibration() -> None:
    """Multispectral ODM jobs submit their source and output prefixes to ScaleODM."""

    request = build_scaleodm_task_request(_job(asset_class="drone_multispectral"))

    assert request.name == "ihv-set-a-odm"
    assert request.read_s3_path == "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set-a/"
    assert request.write_s3_path.endswith("/derivatives/odm/")
    assert request.options == (
        ("radiometric-calibration", "camera"),
        ("orthophoto-resolution", 0.1),
    )


def test_scaleodm_task_request_keeps_s3_configuration_on_the_deployment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Map plans must not recreate retired per-task S3 endpoint or region overrides."""

    monkeypatch.setenv("MAP_SCALEODM_S3_ENDPOINT", "https://legacy.example.test")
    monkeypatch.setenv("MAP_SCALEODM_S3_REGION", "legacy-region")

    request = build_scaleodm_task_request(_job(asset_class="drone_multispectral"))

    assert "s3_endpoint" not in ScaleODMTaskRequest.__dataclass_fields__
    assert "s3_region" not in ScaleODMTaskRequest.__dataclass_fields__
    assert "s3Endpoint" not in request.payload()
    assert "s3Region" not in request.payload()
    source = Path(scaleodm_client.__file__).read_text(encoding="utf-8")
    assert "MAP_SCALEODM_S3_ENDPOINT" not in source
    assert "MAP_SCALEODM_S3_REGION" not in source


def test_scaleodm_task_request_accepts_configured_orthophoto_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Future runs can choose a different ODM resolution through one environment variable."""

    monkeypatch.setenv("MAP_SCALEODM_ORTHOPHOTO_RESOLUTION", "5")

    request = build_scaleodm_task_request(_job(asset_class="drone_multispectral"))

    assert request.options[-1] == ("orthophoto-resolution", 5.0)


def test_scaleodm_submission_defaults_to_a_no_side_effect_plan() -> None:
    """Planning records the exact request without contacting the cluster."""

    result = build_scaleodm_submission_report(_report())

    execution = result["summary"]["scaleodm_execution"]
    assert execution["apply"] is False
    assert execution["planned_count"] == 1
    assert execution["submitted_count"] == 0
    assert result["derivative_jobs"][0]["scaleodm"]["status"] == "planned"
    assert "task_id" not in result["derivative_jobs"][0]["scaleodm"]
    assert "scaleodm" not in result["derivative_jobs"][1]


def test_scaleodm_submission_records_task_id_and_is_idempotent() -> None:
    """Applying once records the task ID and rerunning the report skips it."""

    client = _FakeClient()
    submitted = build_scaleodm_submission_report(
        _report(), client=client, apply=True, submitted_at="2026-07-14T12:00:00Z"
    )

    metadata = submitted["derivative_jobs"][0]["scaleodm"]
    assert metadata["status"] == "submitted"
    assert metadata["task_id"] == "scaleodm-task-123"
    assert metadata["submitted_at"] == "2026-07-14T12:00:00Z"
    assert len(client.requests) == 1

    rerun = build_scaleodm_submission_report(submitted, client=client, apply=True)
    assert rerun["summary"]["scaleodm_execution"]["already_submitted_count"] == 1
    assert len(client.requests) == 1


def test_scaleodm_client_posts_json_payload() -> None:
    """The client uses the JSON form accepted by the deployed NodeODM-compatible API."""

    requests: list[object] = []

    def opener(request: object, *, timeout: float) -> _FakeResponse:
        requests.append(request)
        return _FakeResponse({"uuid": "task-1"})

    client = ScaleODMClient("http://127.0.0.1:31100", opener=opener)
    response = client.create_task(
        ScaleODMTaskRequest(
            name="ihv-test",
            read_s3_path="s3://bucket/images/",
            write_s3_path="s3://bucket/output/",
            options=(("fast-orthophoto", True),),
        )
    )

    assert response == {"uuid": "task-1"}
    request = requests[0]
    assert request.get_method() == "POST"  # type: ignore[union-attr]
    assert json.loads(request.data.decode("utf-8"))["readS3Path"] == "s3://bucket/images/"  # type: ignore[union-attr]


def test_scaleodm_client_and_submission_owners_expose_separate_contracts() -> None:
    """Keep transport/request and report-execution surfaces on their direct owners."""

    assert not hasattr(ScaleODMClient, "task_info")
    assert "processing_mode" not in ScaleODMTaskRequest.__dataclass_fields__
    assert set(scaleodm_client.__all__) == {
        "ScaleODMClient",
        "ScaleODMError",
        "ScaleODMTaskRequest",
        "build_scaleodm_task_request",
    }
    for name in (
        "ScaleODMClient",
        "ScaleODMError",
        "ScaleODMTaskRequest",
        "build_scaleodm_task_request",
    ):
        assert name not in scaleodm_submission.__dict__
    assert set(scaleodm_submission.__all__) == {
        "build_scaleodm_submission_report",
        "write_scaleodm_submission_report",
    }


def test_cli_scaleodm_submit_writes_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """The CLI exposes the safe planning path without requiring a service URL."""

    input_path = tmp_path / "derivatives.json"
    output_path = tmp_path / "scaleodm.json"
    input_path.write_text(json.dumps(_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "scaleodm-submit",
                "--report",
                str(input_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["summary"]["scaleodm_execution"]["planned_count"] == 1
    output = json.loads(output_path.read_text(encoding="utf-8"))
    assert output["derivative_jobs"][0]["scaleodm"]["status"] == "planned"


def _report() -> dict[str, object]:
    return {
        "summary": {"derivative_generation": {"planned_product_count": 2}},
        "derivative_jobs": [
            _job(asset_class="drone_rgb_image"),
            {
                "job_id": "set-a::ndvi-cog",
                "product_name": "ndvi-cog",
                "product_type": "ndvi_cog",
                "required_tool": "gdal",
                "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set-a/",
                "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set-a/derivatives/ndvi-cog/",
                "status": "planned",
            },
        ],
    }


def _job(*, asset_class: str) -> dict[str, object]:
    return {
        "job_id": "set-a::odm",
        "product_name": "odm",
        "product_type": "odm_outputs",
        "required_tool": "opendronemap",
        "source_asset_class": asset_class,
        "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set-a/",
        "destination_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/set-a/derivatives/odm/",
        "status": "planned",
    }
