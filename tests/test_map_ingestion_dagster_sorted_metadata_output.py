"""Verify local companion reports and explicit S3 publication for the parallel merge."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ingestion.dagster import dagster_sorted_metadata_parallel as merge


@pytest.mark.parametrize("final_root", ["", "s3://bucket/reports"])
def test_merge_writes_all_companions_before_publication(tmp_path, monkeypatch, final_root):
    """The local report and six companions must exist when publication starts."""

    output = tmp_path / "metadata.json"
    config = {"output_path": str(output), "final_report_root": final_root}
    report = {"source": {"uri": "s3://bucket/media"}, "summary": {}, "sets": []}
    calls = []
    released = []
    monkeypatch.setattr(merge, "_sorted_metadata_config", dict)
    monkeypatch.setattr(merge, "_sorted_metadata_options", lambda config: config)
    monkeypatch.setattr(merge, "_read_json_reports", lambda paths: [])
    monkeypatch.setattr(
        merge, "_merge_sorted_metadata_reports", lambda reports, options: report
    )
    monkeypatch.setattr(
        merge, "_release_report_operation_lock", lambda context, token: released.append(token)
    )

    def publish(artifacts, destination_root):
        """Inspect real files at the S3 transport boundary without network access."""

        assert len(artifacts) == 7
        assert all(Path(path).is_file() for path in artifacts.values())
        assert json.loads(Path(artifacts["sorted_metadata"]).read_text()) == report
        for key in ("tag_mismatch_json", "set_relations_json"):
            assert json.loads(Path(artifacts[key]).read_text())["source"] == report["source"]
        calls.append((artifacts, destination_root))
        return (
            {name: f"{destination_root}/{path.name}" for name, path in artifacts.items()}
            if destination_root
            else {}
        )

    monkeypatch.setattr(merge, "_publish_local_artifacts_to_s3", publish)
    events = list(
        merge.sorted_metadata_merge_sets.compute_fn.decorated_fn(
            SimpleNamespace(op_config=config), "lock-token", []
        )
    )
    assert events[-1].value == report
    assert calls[0][1] == final_root
    assert released == ["lock-token"]
    assert bool(events[0].metadata.get("s3_reports")) == bool(final_root)


def test_merge_rejects_s3_output_before_reads_or_writes(monkeypatch):
    """An S3 primary path must fail before partial reads, while releasing the lock."""

    released = []
    monkeypatch.setattr(merge, "_sorted_metadata_config", dict)
    monkeypatch.setattr(
        merge, "_read_json_reports", lambda paths: pytest.fail("read before validation")
    )
    monkeypatch.setattr(
        merge, "_write_configured_report", lambda *args: pytest.fail("write before validation")
    )
    monkeypatch.setattr(
        merge, "_release_report_operation_lock", lambda context, token: released.append(token)
    )
    with pytest.raises(ValueError, match="use final_report_root for S3 publication"):
        list(
            merge.sorted_metadata_merge_sets.compute_fn.decorated_fn(
                SimpleNamespace(op_config={"output_path": "s3://bucket/metadata.json"}),
                "lock-token",
                [],
            )
        )
    assert released == ["lock-token"]
