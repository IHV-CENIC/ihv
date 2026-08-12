"""Run-scoped progress and block-context helpers for the sorter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.spatial_kml import parse_kml_polygons
from map.ingestion.spatial_route_boundaries import is_route_boundary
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


def load_block_context(
    boundary_source: Path,
) -> tuple[
    dict[str, list[list[tuple[float, float]]]],
    dict[str, list[tuple[float, float, float, float]]],
    dict[str, int],
]:
    """Load true vineyard-block polygons, bounds, and ordering for sorting.

    The defensive name filter prevents a manually supplied mixed boundary export from allowing
    a multi-block UgCS mission envelope to become a block assignment.
    """
    block_polygons = {
        name: polygons
        for name, polygons in parse_kml_polygons(boundary_source).items()
        if not is_route_boundary(name)
    }
    if not block_polygons:
        raise SystemExit(f"No usable vineyard-block polygons found in: {boundary_source}")
    return (
        block_polygons,
        build_block_bounds(block_polygons),
        {block_name: idx for idx, block_name in enumerate(block_polygons)},
    )
