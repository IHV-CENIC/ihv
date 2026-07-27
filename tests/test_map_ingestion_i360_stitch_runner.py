"""Tests for sequential live I360 stitch Job submission."""

from __future__ import annotations

import json
from typing import Any

import pytest

from map.ingestion.i360_stitch_runner import ordered_i360_stitch_jobs, run_i360_stitch_jobs


def test_run_i360_stitch_jobs_creates_and_waits_in_stage_order() -> None:
    """The next stage is not created until the previous Job completed."""

    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_runner(command: list[str], **kwargs: Any) -> None:
        calls.append((command, kwargs))

    summary = run_i360_stitch_jobs(
        {"items": [_job("publish"), _job("source-download"), _job("media-sdk-stitch")]},
        kubectl_binary="kubectl-test",
        wait_timeout="26h",
        command_runner=fake_runner,
    )

    assert [entry["stage"] for entry in summary["completed_jobs"]] == [
        "source-download",
        "media-sdk-stitch",
        "publish",
    ]
    assert [command[1] for command, _kwargs in calls] == [
        "create",
        "-n",
        "create",
        "-n",
        "create",
        "-n",
    ]
    created_stages = [
        json.loads(kwargs["input"])["metadata"]["labels"]["ihv.cenic/stage"]
        for command, kwargs in calls
        if command[1] == "create"
    ]
    assert created_stages == ["source-download", "media-sdk-stitch", "publish"]
    assert all("--timeout=26h" in command for command, _kwargs in calls if command[1] == "-n")


def test_ordered_i360_stitch_jobs_rejects_an_incomplete_dataset() -> None:
    """Publication can never be submitted without its prior stages."""

    with pytest.raises(ValueError, match="missing media-sdk-stitch, publish"):
        ordered_i360_stitch_jobs({"items": [_job("source-download")]})


def _job(stage: str) -> dict[str, object]:
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"i360-{stage}",
            "namespace": "ihv-cenic",
            "labels": {
                "ihv.cenic/dataset": "i360-proof",
                "ihv.cenic/stage": stage,
            },
        },
    }
