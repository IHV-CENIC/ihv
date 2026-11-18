"""Shared Dagster per-set discovery and partial-report persistence regressions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ingestion.dagster import dagster_parallel_report_sets
from ingestion.dagster.dagster_parallel_report_sets import (
    ParallelReportWorkflow,
)
from ingestion.dagster.dagster_report_writers import set_mapping_key
from common.io.json_helpers import load_json_object


class _Log:
    """Capture Dagster-style formatted info messages."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def info(self, message: str, *args: object) -> None:
        """Record one %-formatted message."""

        self.messages.append(message % args)


class _Context:
    """Provide the operation context fields used by the shared owner."""

    def __init__(self, op_config: dict[str, Any], *, run_id: str = "test-run") -> None:
        self.op_config = op_config
        self.run_id = run_id
        self.log = _Log()


def _config_from_op(op_config: dict[str, Any]) -> dict[str, Any]:
    """Retain raw test config like a workflow-specific default merger."""

    return dict(op_config)


def _options_from_config(config: dict[str, Any]) -> str:
    """Project one typed-options stand-in from test config."""

    return str(config["source"])


def _workflow(
    *,
    discover_sets=lambda _: [],
    build_report=lambda *_: {},
    media_kind="unsorted media",
    partial_label="unsorted intake",
    gallery_state=None,
):
    """Bind controlled report callbacks to the real workflow interface."""
    return ParallelReportWorkflow(
        config_from_op=_config_from_op,
        options_from_config=_options_from_config,
        discover_sets=discover_sets,
        build_report=build_report,
        media_kind=media_kind,
        partial_label=partial_label,
        gallery_state=gallery_state,
    )


def test_emit_report_set_paths_uses_stable_shared_mapping() -> None:
    """Preserve discovery order, mapping identity, and workflow-specific options."""

    context = _Context({"source": "s3://bucket/prefix"})
    discovered_options: list[str] = []

    def discover_sets(options: str) -> list[str]:
        discovered_options.append(options)
        return ["block-b/set-2", "block-a/set-1"]

    outputs = list(
        _workflow(discover_sets=discover_sets, media_kind="sorted media").emit_set_paths(
            context, "coordination-token"
        )
    )

    assert discovered_options == ["s3://bucket/prefix"]
    assert [output.value for output in outputs] == ["block-b/set-2", "block-a/set-1"]
    assert [output.mapping_key for output in outputs] == [
        set_mapping_key("block-b/set-2"),
        set_mapping_key("block-a/set-1"),
    ]
    assert context.log.messages == ["Discovered 2 sorted media sets"]


def test_extract_report_set_writes_run_isolated_json(tmp_path: Path) -> None:
    """Persist callback output under the shared run/set artifact identity."""

    context = _Context(
        {
            "partial_output_root": str(tmp_path),
            "source": "s3://bucket/unsorted",
        },
        run_id="run-123",
    )
    build_calls: list[tuple[str, str]] = []

    def build_report(relative_set_path: str, options: str) -> dict[str, str]:
        build_calls.append((relative_set_path, options))
        return {"relative_set_path": relative_set_path, "source": options}

    output = _workflow(build_report=build_report, partial_label="unsorted intake").extract_set(
        context, "day/set-1"
    )

    output_path = Path(output)
    assert output_path.parent == tmp_path / "run-123"
    assert load_json_object(output_path) == {
        "relative_set_path": "day/set-1",
        "source": "s3://bucket/unsorted",
    }
    assert build_calls == [("day/set-1", "s3://bucket/unsorted")]
    assert context.log.messages == [
        f"Wrote unsorted intake partial for day/set-1 to {output_path}"
    ]


def test_parallel_job_adapters_delegate_per_set_mechanics() -> None:
    """Keep both public Dagster adapters off private mapping and persistence copies."""

    ingestion = Path(__file__).resolve().parents[3] / "ingestion/dagster"
    for filename in (
        "dagster_sorted_metadata_parallel.py",
        "dagster_unsorted_intake_parallel.py",
    ):
        source = (ingestion / filename).read_text(encoding="utf-8")
        assert ".emit_set_paths(" in source, filename
        assert ".extract_set(" in source, filename
        assert "DynamicOutput(" not in source, filename
        assert "_partial_report_artifact_path" not in source, filename
        assert "_write_json_report" not in source, filename

    assert set(dagster_parallel_report_sets.__all__) == {
        "ParallelReportWorkflow",
        "report_run_observed_at",
    }


def test_extract_report_set_publishes_after_persistence(tmp_path, monkeypatch):
    """A completed extraction publishes its own gallery entry before the full merge."""
    calls = []
    monkeypatch.setattr(
        dagster_parallel_report_sets,
        "_publish_report_gallery",
        lambda report, state, **kwargs: calls.append((report, state)),
    )
    report = {"sets": []}
    context = _Context({"source": "s3://bucket/prefix", "partial_output_root": str(tmp_path)})
    output = _workflow(
        build_report=lambda *args: report,
        partial_label="unsorted intake",
        gallery_state="unsorted",
    ).extract_set(context, "one")
    assert Path(output).is_file()
    assert calls == [(report, "unsorted")]


def test_gallery_generation_uses_run_creation_time(monkeypatch):
    """All steps in one metadata run use the same ordering watermark."""
    from datetime import datetime, timezone
    from types import SimpleNamespace

    monkeypatch.setenv("MAP_CAPTURE_GALLERY_URI", "s3://test/gallery")
    created = datetime(2026, 7, 8, tzinfo=timezone.utc)
    instance = SimpleNamespace(
        get_run_record_by_id=lambda _: SimpleNamespace(create_timestamp=created)
    )
    context = SimpleNamespace(instance=instance, run_id="same-run")
    assert dagster_parallel_report_sets.report_run_observed_at(context) == created.isoformat()
