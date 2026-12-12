"""Tests for sequential live I360 stitch Job submission."""

from __future__ import annotations

import json
from typing import Any

import pytest

from pathlib import Path

from ingestion.media import i360_stitch_runner
from ingestion.media.i360_stitch_runner import run_i360_stitch_jobs


def _job(stage: str, *, dataset: str = "i360-proof") -> dict[str, object]:
    """Build one Kubernetes Job manifest for a named stitch stage and dataset."""

    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"{dataset}-{stage}",
            "namespace": "ihv-cenic",
            "labels": {
                "ihv.cenic/dataset": dataset,
                "ihv.cenic/stage": stage,
            },
        },
    }


def test_complete_i360_stitch_operations_keep_intermediates_private() -> None:
    """Keep selection and admission details behind complete operations."""

    assert i360_stitch_runner.__all__ == [
        "build_i360_stitch_kubernetes_list",
        "run_i360_stitch_jobs",
        "write_i360_stitch_kubernetes_list",
    ]
    for name in (
        "ordered_i360_stitch_jobs",
        "I360_STITCH_STAGE_ORDER",
        "PlannedI360StitchJob",
        "plan_i360_stitch_jobs",
        "i360_stitch_derivative_jobs",
        "summarize_i360_stitch_kubernetes_list",
    ):
        assert not hasattr(i360_stitch_runner, name)
    assert not Path("ingestion/i360_stitch_execution_plan.py").exists()
    assert not Path("ingestion/i360_stitch_manifest.py").exists()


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


def test_i360_stitch_plan_rejects_an_incomplete_dataset() -> None:
    """Publication can never be submitted without its prior stages."""

    with pytest.raises(ValueError, match="missing media-sdk-stitch, publish"):
        run_i360_stitch_jobs(
            {"items": [_job("source-download")]}, command_runner=_reject_submission
        )


def test_i360_stitch_execution_preserves_dataset_order_and_validated_metadata() -> None:
    """Group by first-seen dataset while ordering every dataset's three stages."""

    manifest = {
        "items": [
            _job("publish", dataset="second-seen-first"),
            _job("media-sdk-stitch", dataset="second-seen-first"),
            _job("source-download", dataset="later"),
            _job("source-download", dataset="second-seen-first"),
            _job("publish", dataset="later"),
            _job("media-sdk-stitch", dataset="later"),
        ]
    }

    result = run_i360_stitch_jobs(manifest, command_runner=lambda *_args, **_kwargs: None)
    planned = result["completed_jobs"]

    assert [
        (job["name"].removesuffix("-" + job["stage"]), job["stage"]) for job in planned
    ] == [
        ("second-seen-first", "source-download"),
        ("second-seen-first", "media-sdk-stitch"),
        ("second-seen-first", "publish"),
        ("later", "source-download"),
        ("later", "media-sdk-stitch"),
        ("later", "publish"),
    ]
    assert planned[0]["name"] == "second-seen-first-source-download"
    assert planned[0]["namespace"] == "ihv-cenic"


@pytest.mark.parametrize(
    ("manifest", "message"),
    [
        ({}, "must contain a list of items"),
        ({"items": []}, "contains no Jobs"),
        ({"items": [{"kind": "ConfigMap"}]}, "must be Kubernetes Jobs"),
        ({"items": [{"kind": "Job"}]}, "missing metadata"),
        ({"items": [{"kind": "Job", "metadata": {}}]}, "missing labels"),
        (
            {"items": [_job("not-a-stage")]},
            "invalid dataset, stage, name, or namespace",
        ),
        (
            {"items": [_job("source-download"), _job("source-download")]},
            "duplicates source-download",
        ),
    ],
)
def test_i360_stitch_plan_rejects_invalid_manifest_contracts(
    manifest: dict[str, Any],
    message: str,
) -> None:
    """Reject malformed Jobs before the runtime can create any Kubernetes resources."""

    with pytest.raises(ValueError, match=message):
        run_i360_stitch_jobs(manifest, command_runner=_reject_submission)


def _reject_submission(*_args, **_kwargs):
    """Fail if malformed input reaches the subprocess seam."""
    raise AssertionError("Invalid manifests must be rejected before any submission")
