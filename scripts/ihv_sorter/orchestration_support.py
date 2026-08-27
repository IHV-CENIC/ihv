"""Run-scoped progress and block-context helpers for the sorter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.postgis_reference import load_postgis_block_polygons
from scripts.ihv_sorter.block_polygon_lookup import build_block_bounds
from scripts.ihv_sorter.reporting_io import write_progress_update


@dataclass
class SorterProgressTracker:
    """Progress tracker passed through sorter orchestration steps."""

    progress_path: Path
    unsorted_root: Path
    run_date: str
    source: dict[str, Any]
    report_text_path: Path
    json_report_path: Path
    processed_sets: int = 0
    total_sets: int | None = None
    current_set: str | None = None
    current_file: str | None = None

    def write(self, *, status: str, phase: str, message: str | None = None) -> None:
        """Write the current progress heartbeat to disk."""
        write_progress_update(
            self.progress_path,
            status=status,
            phase=phase,
            unsorted_root=self.unsorted_root,
            run_date=self.run_date,
            processed_sets=self.processed_sets,
            total_sets=self.total_sets,
            source=self.source,
            report_text_path=self.report_text_path,
            json_report_path=self.json_report_path,
            current_set=self.current_set,
            current_file=self.current_file,
            message=message,
        )


def load_block_context() -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    """Load current vineyard-block polygons, bounds, and ordering from PostGIS.

    The fixed typed PostGIS query excludes UgCS mission envelopes before this block-only
    context is built.
    """
    block_polygons = load_postgis_block_polygons()
    if not block_polygons:
        raise SystemExit("No usable vineyard-block polygons found in PostGIS")
    return (
        block_polygons,
        build_block_bounds(block_polygons),
        {block_name: idx for idx, block_name in enumerate(block_polygons)},
    )
