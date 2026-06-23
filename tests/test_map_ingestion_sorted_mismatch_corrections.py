"""Tests for approved sorted-media mismatch correction planning."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from map.ingestion import sorted_mismatch_corrections as corrections
from map.ingestion.sorted_mismatch_corrections import (
    SortedMismatchCorrectionRequest,
    apply_sorted_mismatch_corrections,
)


def test_apply_sorted_mismatch_corrections_plans_split_candidate(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    """Split candidates should copy media by block and duplicate sidecars."""

    source_set = "H4/2026-03-25/m3m/DJI_001"
    root_prefix = "IHV_UPLOAD/_sorted_data/BLOCKS"
    media_h4 = f"{root_prefix}/{source_set}/DJI_20260325150238_0001_D.JPG"
    media_h5 = f"{root_prefix}/{source_set}/DJI_20260325150239_0002_D.JPG"
    sidecar = f"{root_prefix}/{source_set}/DJI_001.MRK"
    source_objects = [
        {"Key": media_h4, "Size": 30, "ETag": '"etag-h4"'},
        {"Key": media_h5, "Size": 31, "ETag": '"etag-h5"'},
        {"Key": sidecar, "Size": 10, "ETag": '"etag-sidecar"'},
    ]

    def fake_list_objects(
        prefix: str,
        root: object,
        runtime: object,
    ) -> list[dict[str, object]]:
        if prefix == f"{root_prefix}/{source_set}/":
            return source_objects
        return []

    monkeypatch.setattr(corrections, "_list_objects", fake_list_objects)
    csv_path = tmp_path / "sorted-media-tag-mismatches.csv"
    output_path = tmp_path / "apply-report.json"
    _write_rows(
        csv_path,
        [
            {
                "relative_set_path": source_set,
                "path_block": "H4",
                "gps_suggested_block": "",
                "finding_category": "split_candidate",
                "split_candidate_plan_json": json.dumps(
                    {
                        "action": "split_block",
                        "relative_set_path": source_set,
                        "status": "ready",
                        "blocks": [
                            {
                                "block_id": "H4",
                                "media_relative_paths": [
                                    f"{source_set}/DJI_20260325150238_0001_D.JPG"
                                ],
                                "sidecar_relative_paths": [f"{source_set}/DJI_001.MRK"],
                            },
                            {
                                "block_id": "H5",
                                "media_relative_paths": [
                                    f"{source_set}/DJI_20260325150239_0002_D.JPG"
                                ],
                                "sidecar_relative_paths": [f"{source_set}/DJI_001.MRK"],
                            },
                        ],
                    }
                ),
            }
        ],
    )

    report = apply_sorted_mismatch_corrections(
        SortedMismatchCorrectionRequest(
            mismatch_csv_path=csv_path,
            output_report_path=output_path,
            root_uri=f"s3://ihv-cenic/{root_prefix}/",
        )
    )

    source = report["source_prefixes"][0]
    assert source["operation"] == "object_split"
    assert source["planned_destination_count"] == "4"
    assert source["planned_delete_count"] == "1"
    assert report["syncs"] == []
    assert report["summary"]["planned_destination_objects"] == 4
    assert report["summary"]["planned_object_copies"] == 2
    assert report["summary"]["remaining_source_objects"] == {source_set: 3}


def _write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
