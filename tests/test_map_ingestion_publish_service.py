"""Tests for report-driven map dataset publish decisions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from map.ingestion.cli import main as ingestion_main
from map.ingestion.pipeline import load_metadata, register_dataset
from map.ingestion.publish_service import apply_publish_report
from map.ingestion.store import CatalogStore


FIXTURES = Path("map/fixtures/datasets")


def test_apply_publish_report_publishes_registered_dataset(tmp_path: Path) -> None:
    """Publishing a registration report uses the existing dataset publish transition."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    result = apply_publish_report(
        {"registered_dataset_ids": ["drone-rgb-20260318-p"]},
        store,
        report_uri="tmp/stac-registration-report.json",
    )

    assert result["mode"] == "publish"
    assert result["summary"] == {
        "selected_dataset_count": 1,
        "published_dataset_count": 1,
        "catalog_only_dataset_count": 0,
        "skipped_dataset_count": 0,
        "by_skip_reason": {},
    }
    assert result["published_dataset_ids"] == ["drone-rgb-20260318-p"]

    dataset = json.loads(
        (tmp_path / "catalog" / "datasets" / "drone-rgb-20260318-p.json").read_text(
            encoding="utf-8"
        )
    )
    stac_item = json.loads(
        (
            tmp_path
            / "catalog"
            / "stac"
            / "items"
            / "ihv-drone-rgb-imagery"
            / "drone-rgb-20260318-p.json"
        ).read_text(encoding="utf-8")
    )
    history_events = [
        json.loads(line)
        for line in (
            tmp_path / "catalog" / "history" / "dataset" / "drone-rgb-20260318-p.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert dataset["processing_state"] == "published"
    assert stac_item["properties"]["ihv:processing_state"] == "published"
    assert history_events[-1]["action"] == "dataset_published"


def test_cli_publish_report_records_catalog_only_decision(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Catalog-only mode writes an audit event and leaves dataset state unchanged."""

    store_root = tmp_path / "store"
    store = CatalogStore.from_path(store_root)
    register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)
    report_path = tmp_path / "stac-registration-report.json"
    output_path = tmp_path / "publish-report.json"
    report_path.write_text(
        json.dumps({"registered_dataset_ids": ["i360-20260107-h4-vid-022"]}) + "\n",
        encoding="utf-8",
    )

    assert (
        ingestion_main(
            [
                "--store-root",
                str(store_root),
                "publish-report",
                "--report",
                str(report_path),
                "--catalog-only",
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    cli_output = json.loads(capsys.readouterr().out)
    result = json.loads(output_path.read_text(encoding="utf-8"))
    dataset = json.loads(
        (
            store_root / "catalog" / "datasets" / "i360-20260107-h4-vid-022.json"
        ).read_text(encoding="utf-8")
    )
    history_events = [
        json.loads(line)
        for line in (
            store_root
            / "catalog"
            / "history"
            / "dataset"
            / "i360-20260107-h4-vid-022.jsonl"
        )
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert cli_output == {"output": str(output_path), "summary": result["summary"]}
    assert result["mode"] == "catalog-only"
    assert result["catalog_only_dataset_ids"] == ["i360-20260107-h4-vid-022"]
    assert result["summary"] == {
        "selected_dataset_count": 1,
        "published_dataset_count": 0,
        "catalog_only_dataset_count": 1,
        "skipped_dataset_count": 0,
        "by_skip_reason": {},
    }
    assert dataset["processing_state"] == "registered"
    assert [event["action"] for event in history_events] == [
        "dataset_registered",
        "dataset_catalog_only",
    ]
    assert history_events[-1]["previous_state"]["processing_state"] == "registered"
    assert history_events[-1]["new_state"]["visibility"] == "catalog_only"
